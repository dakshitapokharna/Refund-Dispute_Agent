import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["AGENT_MODE"] = "baseline"

import pytest
from fastapi.testclient import TestClient

from app import agent
from app.main import app
from app.policy import evaluate
from data.cases import CASES
from evaluate import load_facts, score, wilson

FACTS = load_facts()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def complaint(client, case_id, text):
    return client.post("/complaints", json={
        "customer_id": f"CUST-{case_id}", "order_id": f"ORD-{case_id}", "complaint": text}).json()


def test_every_label_is_reachable_by_the_rules():
    """Each label must agree with the coded policy under at least one reason."""
    from app.policy import REASONS
    for c in CASES:
        assert c["expected"] in {evaluate(FACTS[c["id"]], r)[0] for r in REASONS}, c["id"]


def test_model_alone_cannot_approve(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "llm")
    monkeypatch.setattr(agent, "ask_gemini",
                        lambda *_: {"reason": "damaged", "decision": "approve", "explanation": "ok"})
    expensive = next(c for c in CASES if c["amount"] > 5000 and c["status"] == "delivered")
    assert agent.decide("broken", FACTS[expensive["id"]])["decision"] == "manual_review"


def test_model_failure_goes_to_a_human(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "llm")

    def boom(*_):
        raise TimeoutError("no answer")

    monkeypatch.setattr(agent, "ask_gemini", boom)
    assert agent.decide("broken", FACTS["C001"])["decision"] == "manual_review"


def test_one_order_is_not_refunded_twice(client):
    assert complaint(client, "C001", "It arrived broken")["decision"] == "approve"
    assert complaint(client, "C001", "It arrived broken")["decision"] == "reject"


def test_other_customers_order_is_hidden(client):
    r = client.post("/complaints", json={"customer_id": "CUST-C002", "order_id": "ORD-C003",
                                         "complaint": "broken"}).json()
    assert r["decision"] == "manual_review"
    assert r["facts"]["amount"] == 0 and r["facts"]["payments"] == []


def test_review_flow(client):
    row = complaint(client, "C008", "Phone arrived with a dead display")
    assert row["decision"] == "manual_review"
    url = f"/decisions/{row['id']}/review"
    done = client.post(url, json={"decision": "approve", "note": "Photo checked"})
    assert done.json()["reviewer_decision"] == "approve"
    assert client.post(url, json={"decision": "reject", "note": "again"}).status_code == 409
    assert client.get("/").status_code == 200


def test_metrics():
    cases = [{"id": "a", "expected": "approve"}, {"id": "b", "expected": "reject"}]
    r = score({"a": "approve", "b": "approve"}, cases)
    assert (r["accuracy_pct"], r["wrong_approval_rate_pct"]) == (50.0, 100.0)
    assert wilson(0, 60)[1] < 7
