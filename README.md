# Refund Dispute Agent

Handles refund complaints: looks up the order, payments and refund history, asks Gemini for a
decision, checks it against a written refund policy, and sends doubtful cases to a person.

## How a decision is made

1. `app/db.py` collects the records. Another customer's order is never shown to the model.
2. Gemini reads the complaint and records and returns a reason, decision and explanation.
3. `app/policy.py` decides again in code, using the model's reason.
4. Approve or reject only if both agree. Otherwise, and on any AI error, a person decides.

It records decisions; it does not move money.

## Run it

1. Put your Google AI Studio key in `.env` (`GEMINI_API_KEY=...`). `.env` is git-ignored.
2. Start Docker Desktop, then `docker compose up --build`.
3. Open http://localhost:8000 and pick a sample complaint.

Without a key the app runs a keyword baseline instead of the AI, and labels each decision so.
Sample orders are loaded on start (`SEED_DEMO=0` turns this off).

## Test and evaluate (PowerShell)

    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\python -m pytest
    .venv\Scripts\python evaluate.py baseline
    .venv\Scripts\python evaluate.py llm      # resumes if a rate limit stops it

## Reading the results

- The test set is 95 **synthetic, self-labelled** complaints (`data/cases.py`). The same author
  wrote the policy, labels and agent, so real-world accuracy is likely to be lower.
- **Wrong approval rate** = approved cases / cases that should not have been approved.
- The model sees the same written policy the labels were made from. This measures how well it
  follows that policy, not whether the policy is good.
- Do not tune the prompt against these cases and then report the score on them as unbiased.

## Not included

Login and roles, real payment or order integrations, photo evidence, database migrations.
The dashboard is bound to this machine only for that reason. The policy is a demo, not legal advice.
