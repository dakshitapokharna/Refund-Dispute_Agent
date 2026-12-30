"""HTTP API and dashboard."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from data.cases import CASES

from . import agent
from .db import Base, Decision, Order, already_approved, engine, gather_facts, now, seed_case
from .policy import APPROVE, REVIEW


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    if (os.getenv("SEED_DEMO") or "1") == "1":
        with Session(engine) as s, s.begin():
            for case in CASES:
                seed_case(s, case)
    yield


app = FastAPI(title="Refund Dispute Agent", lifespan=lifespan)


class Complaint(BaseModel):
    customer_id: str = Field(min_length=1, max_length=64)
    order_id: str = Field(min_length=1, max_length=64)
    complaint: str = Field(min_length=1, max_length=4000)


class Review(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = Field(min_length=1, max_length=1000)


def as_dict(d: Decision) -> dict:
    return {
        "id": d.id, "created_at": d.created_at.isoformat(), "customer_id": d.customer_id,
        "order_id": d.order_id, "complaint": d.complaint, "decision": d.decision,
        "result": d.result, "facts": d.facts,
        "reviewer_decision": d.reviewer_decision, "reviewer_note": d.reviewer_note,
    }


def lock_order(s: Session, order_id: str) -> None:
    """Serialise concurrent approvals of one order (Postgres row lock; no-op on SQLite)."""
    s.execute(select(Order.id).where(Order.id == order_id).with_for_update())


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).parent / "dashboard.html")


@app.get("/demo-cases")
def demo_cases():
    return [{"customer_id": f"CUST-{c['id']}", "order_id": f"ORD-{c['id']}",
             "complaint": c["complaint"]} for c in CASES]


@app.post("/complaints", status_code=201)
def submit(body: Complaint):
    with Session(engine) as s:
        facts = gather_facts(s, body.customer_id, body.order_id)
    result = agent.decide(body.complaint, facts)  # slow call, made outside any transaction
    with Session(engine) as s, s.begin():
        if result["decision"] == APPROVE:
            lock_order(s, body.order_id)
            if already_approved(s, body.order_id):
                result.update(decision=REVIEW, rule="Another refund for this order was just approved")
        row = Decision(**body.model_dump(), decision=result["decision"], result=result,
                       facts=facts, created_at=now())
        s.add(row)
        s.flush()
        return as_dict(row)


@app.get("/decisions")
def decisions(limit: int = 200):
    with Session(engine) as s:
        rows = s.scalars(select(Decision).order_by(Decision.id.desc()).limit(min(max(limit, 1), 500)))
        return [as_dict(r) for r in rows]


@app.post("/decisions/{decision_id}/review")
def review(decision_id: int, body: Review):
    with Session(engine) as s, s.begin():
        row = s.get(Decision, decision_id, with_for_update=True)
        if row is None:
            raise HTTPException(404, "No such decision")
        if row.decision != REVIEW or row.reviewer_decision:
            raise HTTPException(409, "This case is not waiting for review")
        if body.decision == APPROVE:
            lock_order(s, row.order_id)
            if already_approved(s, row.order_id):
                raise HTTPException(409, "This order already has an approved refund")
        row.reviewer_decision, row.reviewer_note = body.decision, body.note
        s.flush()
        return as_dict(row)
