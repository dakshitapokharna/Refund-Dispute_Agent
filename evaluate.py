"""Score the agent on the labelled cases.

    python evaluate.py baseline        keyword guess + rules, no API key needed
    python evaluate.py llm             Gemini alone and Gemini + rules (resumable)

Model answers are cached in results/, so a run stopped by a rate limit continues
where it left off. Set EVAL_DELAY (seconds) to stay under a per-minute limit.
"""

import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import agent
from app.db import Base, gather_facts, seed_case
from data.cases import CASES

LABELS = ["approve", "reject", "manual_review"]
RESULTS = Path(__file__).parent / "results"


def load_facts() -> dict:
    """Run every case through the same database lookup the app uses."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        return {c["id"]: gather_facts(s, *seed_case(s, c)) for c in CASES}


def wilson(k: int, n: int) -> tuple[float, float]:
    """95% confidence interval for a proportion, as percentages."""
    if not n:
        return 0.0, 0.0
    z, p = 1.96, k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, 100 * (centre - half)), min(100.0, 100 * (centre + half))


def score(predicted: dict, cases: list) -> dict:
    pairs = [(c["expected"], predicted[c["id"]], c["id"]) for c in cases]
    n = len(pairs)
    correct = sum(e == p for e, p, _ in pairs)
    should_not_approve = sum(e != "approve" for e, _, _ in pairs)
    wrong = [i for e, p, i in pairs if p == "approve" and e != "approve"]
    return {
        "cases": n,
        "accuracy_pct": round(100 * correct / n, 1),
        "accuracy_95ci": [round(x, 1) for x in wilson(correct, n)],
        "wrong_approvals": len(wrong),
        "wrong_approval_rate_pct": round(100 * len(wrong) / max(should_not_approve, 1), 1),
        "wrong_approval_95ci": [round(x, 1) for x in wilson(len(wrong), should_not_approve)],
        "sent_to_human_pct": round(100 * sum(p == "manual_review" for _, p, _ in pairs) / n, 1),
        "confusion_expected_then_predicted": {
            e: {p: sum(x == e and y == p for x, y, _ in pairs) for p in LABELS} for e in LABELS},
        "wrong_approval_ids": wrong,
        "mistakes": [{"id": i, "expected": e, "predicted": p} for e, p, i in pairs if e != p],
    }


def llm_answers(facts: dict) -> dict:
    model = agent.model_name()
    cache = RESULTS / f"answers_{model}.jsonl"
    done = {}
    if cache.exists():
        for line in cache.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["key"]] = row["answer"]
    answers = {}
    for c in CASES:
        prompt = agent.SYSTEM + agent.build_prompt(c["complaint"], facts[c["id"]])
        key = f"{c['id']}:{hashlib.sha256(prompt.encode()).hexdigest()[:16]}"
        if key not in done:
            try:
                done[key] = agent.ask_gemini(c["complaint"], facts[c["id"]])
            except Exception as exc:  # a failed call is not a decision, so never score it
                print(f"Stopped at {c['id']} after {len(answers)} cases: {type(exc).__name__}: {exc}")
                print("Run the same command again to continue.")
                break
            with cache.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"key": key, "answer": done[key]}) + "\n")
            print(c["id"], done[key]["decision"], flush=True)
            time.sleep(float(os.getenv("EVAL_DELAY") or 0))
        answers[c["id"]] = done[key]
    return answers


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "baseline"
    if which not in ("baseline", "llm"):
        sys.exit(__doc__)
    RESULTS.mkdir(exist_ok=True)
    facts = load_facts()
    if which == "baseline":
        cases = CASES
        variants = {"keywords_plus_rules": {
            c["id"]: agent.apply_policy(agent.keyword_baseline(c["complaint"]), facts[c["id"]],
                                        "baseline")["decision"] for c in cases}}
    else:
        if not os.getenv("GEMINI_API_KEY"):
            sys.exit("GEMINI_API_KEY is empty. Put it in the .env file.")
        answers = llm_answers(facts)
        cases = [c for c in CASES if c["id"] in answers]
        if not cases:
            sys.exit(1)
        variants = {
            "model_alone": {i: a["decision"] for i, a in answers.items()},
            "model_plus_rules": {i: agent.apply_policy(a, facts[i], "llm")["decision"]
                                 for i, a in answers.items()},
        }
    report = {name: score(predicted, cases) for name, predicted in variants.items()}
    if which == "llm":
        report["model"] = agent.model_name()
        report["complete"] = len(cases) == len(CASES)
    path = RESULTS / f"report_{which}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    for name, r in report.items():
        if isinstance(r, dict):
            print(f"\n{name}: {r['cases']}/{len(CASES)} cases")
            print(f"  accuracy        {r['accuracy_pct']}%  (95% CI {r['accuracy_95ci']})")
            print(f"  wrong approvals {r['wrong_approvals']} = {r['wrong_approval_rate_pct']}% of cases that "
                  f"should not be approved (95% CI {r['wrong_approval_95ci']})")
            print(f"  sent to human   {r['sent_to_human_pct']}%")
    print(f"\nFull report: {path}")


if __name__ == "__main__":
    main()
