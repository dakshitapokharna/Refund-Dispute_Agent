"""Build the technical documentation PDF. Needs reportlab (not an app dependency).

    python docs/make_pdf.py
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, ListFlowable, ListItem, Paragraph, SimpleDocTemplate,
                                Table, TableStyle)

for name, file in [("Arial", "arial"), ("Arial-Bold", "arialbd"), ("Mono", "consola")]:
    pdfmetrics.registerFont(TTFont(name, f"C:/Windows/Fonts/{file}.ttf"))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold",
                              italic="Arial", boldItalic="Arial-Bold")

body = ParagraphStyle("body", fontName="Arial", fontSize=11, leading=14.5, spaceAfter=9)
tight = ParagraphStyle("tight", parent=body, spaceAfter=1)
cell = ParagraphStyle("cell", parent=body, fontSize=10, leading=12.5, spaceAfter=0)
title = ParagraphStyle("title", fontName="Arial-Bold", fontSize=23, leading=29, spaceAfter=16)
h1 = ParagraphStyle("h1", fontName="Arial-Bold", fontSize=17, leading=21, spaceBefore=15, spaceAfter=11,
                    keepWithNext=True)
h2 = ParagraphStyle("h2", fontName="Arial-Bold", fontSize=12.5, leading=16, spaceBefore=8, spaceAfter=8,
                    keepWithNext=True)
label = ParagraphStyle("label", parent=body, keepWithNext=True)

story = []


def c(text):
    return f'<font name="Mono" color="#188038">{text}</font>'


def P(text, style=body):
    story.append(Paragraph(text, style))


def H1(text):
    story.append(CondPageBreak(110))
    P(text, h1)


def H2(text):
    story.append(CondPageBreak(90))
    P(text, h2)


def listing(items, numbered=False):
    kind = dict(bulletType="1", bulletFormat="%s.") if numbered else dict(bulletType="bullet", start="\u25cf", bulletOffsetY=-2)
    story.append(ListFlowable([ListItem(Paragraph(i, tight)) for i in items], leftIndent=36, bulletDedent=18,
                              bulletFontName="Arial", bulletFontSize=11 if numbered else 7,
                              spaceAfter=9, **kind))


def table(rows, widths):
    data = [[Paragraph(f"<b>{v}</b>" if i == 0 else v, cell) for v in row] for i, row in enumerate(rows)]
    story.append(Table(data, colWidths=widths, repeatRows=1, spaceAfter=11, style=TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.8, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])))


def shell(*lines):
    rows = [[Paragraph('<font color="#80868b" size="8.5">PowerShell</font>', cell)]]
    rows += [[Paragraph(line, ParagraphStyle("code", parent=cell, fontName="Mono",
                                             textColor=colors.HexColor("#3c4043")))] for line in lines]
    story.append(Table(rows, colWidths=[468], spaceAfter=11, cornerRadii=[8] * 4, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f3f4")), ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, -1), (-1, -1), 9)])))


P("Refund Dispute Agent", title)
P("<b>Technical Documentation</b>")
P("<b>Document Version:</b> 1.0<br/><b>Author:</b> Dakshita Pokharna<br/>"
  "<b>Project Repository:</b> https://github.com/dakshitapokharna/Refund-Dispute_Agent")

H1("Executive Summary")
P("This document describes a service that handles e-commerce refund complaints. For each complaint it "
  "looks up the customer's order, payments and refund history, asks a Gemini model for a decision, checks "
  "that decision against a written refund policy, and sends doubtful cases to a person. A dashboard shows "
  "every decision with its reasoning.")
P("On 95 synthetic, self-labelled complaints it reached 93.7% decision accuracy with no wrong approvals. "
  "All six mistakes sent a case to a person that should have been approved or rejected. These figures "
  "have not been checked on real customer complaints. See Test Results and Known Limitations.")

H1("Objectives")
P("<b>Primary Objectives:</b>", label)
listing(["Approve, reject or escalate each refund complaint according to the refund policy.",
         "Check the customer's order details, payment records and past history automatically.",
         "Send risky or unclear cases to a human reviewer.",
         "Show each decision and the reasoning behind it on a dashboard."], True)
P("<b>Technical Objectives:</b>", label)
listing(["Build the backend with FastAPI, Postgres and Docker.",
         "Keep the policy in one place, used both as model instructions and as code checks.",
         "Never pay out on the model's word alone, and send every model failure to a person."], True)
P("<b>Performance Objectives</b> (targets chosen for this project, not an industry standard):", label)
listing(["Decision accuracy of 90% or higher.", "Wrong approval rate under 2%."], True)

H1("Architecture & Workflow")
P("The code is organised in four parts: record lookup, the AI decision, the policy check and the web layer.")
H2("1. Core Components")
listing([f"{c('app/db.py')}: database tables and the lookup that collects a case's records.",
         f"{c('app/agent.py')}: the Gemini call, the no-AI keyword baseline and the combining rule.",
         f"{c('app/policy.py')}: the refund policy as text and as code.",
         f"{c('app/main.py')}, {c('app/dashboard.html')}: the API and the dashboard.",
         f"{c('data/cases.py')}, {c('evaluate.py')}: the test complaints and the scoring script."])
H2("2. Stored Data")
listing([f"{c('customers')}: account age, fraud flag and earlier refunds.",
         f"{c('orders')}: amount, status, category, final-sale flag, promised and delivery dates.",
         f"{c('payments')}: one row per payment with its status.",
         f"{c('decisions')}: the complaint, records used, model answer, rule applied and reviewer's ruling."])
P("3. Refund Policy", ParagraphStyle("flow", parent=h2, keepWithNext=False))
table([["Situation", "Decision"],
       ["Order not found or belongs to someone else", "Human review"],
       ["Payment under dispute or chargeback", "Human review"],
       ["Already refunded, or no money collected", "Reject"],
       ["Damaged, defective or wrong item", "Approve within 7 days of delivery, else reject; human review "
                                            "if not marked delivered"],
       ["Not received", "Human review if marked delivered; approve if cancelled or more than 5 days late; "
                        "else reject"],
       ["Changed mind", "Approve if not shipped, or delivered within 7 days (not final sale, digital or "
                        "perishable); else reject"],
       ["Charged twice", "Approve if records show two captured payments, else reject"],
       ["Vague, or trying to instruct the agent", "Human review"]], [185, 283])
P("An approval becomes a human review if the amount is over Rs 5,000, the customer has had 3 or more "
  "refunds in 90 days, the account is flagged for fraud, or it is under 30 days old with an order over "
  "Rs 2,000. This is a demonstration policy, not legal advice.")
H2("4. Execution Flow")
listing([f"A complaint arrives at {c('POST /complaints')} with a customer ID and order ID.",
         f"{c('gather_facts')} collects the records. Another customer's order details are withheld.",
         "Gemini reads the records and complaint and returns a reason, decision and explanation as JSON.",
         "The policy code decides again from the records, using the model's reason.",
         "Approve or reject stands only if both agree. Otherwise the case goes to a person.",
         "The decision is saved. Before an approval is saved, the order is checked for an earlier one.",
         "A reviewer approves or rejects waiting cases on the dashboard and must leave a note."], True)

H1("Outcomes")
P("<b>Deliverables:</b>", label)
listing(["A FastAPI service with a dashboard and a human review step.",
         "A Docker Compose setup with Postgres, and a SQLite fallback for local runs.",
         "95 labelled complaints in English and Hinglish, including attempts to trick the agent.",
         "An evaluation script that can resume after a rate limit.",
         "7 automated tests (all passing) and a README."], True)

H1("Test Results")
table([["Method", "Decision accuracy", "Wrong approvals", "Sent to a person"],
       ["Keyword guess and rules (no AI)", "77.9%", "1 (1.8%)", "51.6%"],
       ["Gemini alone", "92.6%", "0", "36.8%"],
       ["<b>Gemini and rules</b>", "<b>93.7%</b>", "<b>0</b>", "<b>37.9%</b>"]], [186, 94, 94, 94])
P("Wrong approval rate is the number of wrongly approved cases divided by the cases that should not be "
  "approved. With this sample size, the 95% confidence interval is 86.9% to 97.1% for accuracy and 0% to "
  "6.4% for wrong approvals, so the under-2% target is met on the sample but not proven.")
P("Results by expected decision (Gemini and rules):", label)
table([["Expected", "Approved", "Rejected", "Sent to a person"],
       ["Approve (39)", "37", "0", "2"], ["Reject (26)", "0", "22", "4"],
       ["Human review (30)", "0", "0", "30"]], [186, 94, 94, 94])
P(f"<b>Test setup:</b> model {c('gemini-3.5-flash-lite')}, one run, Google's free API tier. Each case is "
  "loaded into a database and passed through the same record lookup as the application. The complaints, "
  "labels, policy and agent were written for this project, and the model is given the same policy the "
  "labels follow. A repeat run may give slightly different figures.")

H1("Technical Specifications")
listing(["<b>Language:</b> Python 3.12", "<b>Web:</b> FastAPI, Uvicorn, plain HTML and JavaScript",
         "<b>Data:</b> PostgreSQL 17, SQLAlchemy 2 (SQLite for local runs)",
         f"<b>AI:</b> Gemini API through the {c('google-genai')} library, JSON output checked with Pydantic",
         "<b>Packaging:</b> Docker and Docker Compose", "<b>Testing:</b> pytest"])
P("<b>API:</b>", label)
table([["Endpoint", "Purpose"],
       [c("GET /"), "Dashboard"], [c("POST /complaints"), "Decide one complaint"],
       [c("GET /decisions"), "List decisions"],
       [c("POST /decisions/{id}/review"), "Record a reviewer's ruling"],
       [c("GET /demo-cases"), "Sample complaints for the dashboard"]], [220, 248])
P(f"<b>Configuration</b> ({c('.env')} file): {c('GEMINI_API_KEY')}, {c('GEMINI_MODEL')}, "
  f"{c('AGENT_MODE')}, {c('EVAL_DELAY')}. Sample data loading is controlled by {c('SEED_DEMO')}. "
  f"Policy limits are constants in {c('app/policy.py')}.")

H1("Deployment & Operations")
P("<b>System Requirements:</b>", label)
listing(["Docker Desktop, or Python 3.12 for a local run",
         "A Google AI Studio API key (without one, the keyword baseline is used)", "Internet access"])
P("<b>Deployment:</b> the project runs on one machine and is not deployed publicly. Compose publishes the "
  "application only on 127.0.0.1 because there is no login. The Docker and Postgres path was checked with "
  "one complaint; the automated tests run on SQLite.")

H1("Known Limitations")
listing([
    "<b>The test data is synthetic and self-labelled.</b> Accuracy on real complaints is likely to be lower.",
    "<b>Late deliveries are misread.</b> Five of the six mistakes were orders still in transit that the "
    "model escalated instead of approving or rejecting.",
    "<b>Explanations can contradict the decision.</b> This was seen in some of the late-delivery cases.",
    "<b>The free API tier is unreliable.</b> Some calls failed with a high-demand error; those cases go to "
    "a person. A call took about 13 seconds in one timing.",
    "<b>Customer data leaves the system.</b> Complaints and records are sent to Google, and free-tier inputs "
    "may be used by Google. Use made-up data only.",
    "<b>No login or roles.</b> Anyone who can reach the service can view and review cases, and the customer "
    "ID sent with a complaint is trusted.",
    "<b>No photo evidence.</b> Damage claims rest on the customer's text.",
    "<b>No money is moved.</b> The service records decisions but is not linked to a payment provider.",
    "<b>Dashboard not browser-tested.</b> Its API is covered by tests; its layout and buttons are not.",
    "<b>No database migrations.</b> Tables are created at start-up."], True)

H1("Future Enhancements")
P("<b>Planned Improvements:</b>", label)
listing(["State the late-delivery rule more clearly, then measure on new complaints.",
         "Have people other than the author label a larger set of real, anonymised complaints.",
         "Add reviewer login, roles and an audit trail.",
         "Accept photos for damage claims.",
         "Retry failed model calls, or fall back to a second model.",
         "Connect to order and payment systems.",
         "Add browser tests and database migrations."], True)

H1("Conclusion")
P("The project covers the whole path from a complaint to a reviewed decision: record lookup, an AI "
  "recommendation, a policy check, human review and a dashboard. It performs well on its own test set. It "
  "needs independent test data, access control and payment integration before it could be used on real "
  "refunds.")

H1("Appendices")
H2("Appendix A: Technology Stack")
listing(["<b>Core:</b> Python, FastAPI, SQLAlchemy, Pydantic", "<b>Database:</b> PostgreSQL, SQLite",
         "<b>AI:</b> Google Gemini API", "<b>Operations:</b> Docker Compose, pytest"])
H2("Appendix B: Methods Used")
listing(["<b>Decision:</b> a language model and rule engine that must agree",
         "<b>Safety:</b> fail to human review, withhold other customers' records, block repeat refunds",
         "<b>Evaluation:</b> accuracy, wrong approval rate, escalation rate, Wilson confidence intervals"])
H2("Appendix C: Local Development Setup")
P("Clone the repository:", label)
shell("git clone https://github.com/dakshitapokharna/Refund-Dispute_Agent.git", "cd Refund-Dispute_Agent")
listing([f"Create a {c('.env')} file there and put your key in it as {c('GEMINI_API_KEY=...')}"], True)
P("Run with Docker, then open http://localhost:8000:", label)
shell("docker compose up --build")
P("Or run without Docker:", label)
shell("python -m venv .venv", ".venv\\Scripts\\pip install -r requirements.txt",
      ".venv\\Scripts\\python -m uvicorn app.main:app")
P("Test and evaluate:", label)
shell(".venv\\Scripts\\python -m pytest", ".venv\\Scripts\\python evaluate.py baseline",
      ".venv\\Scripts\\python evaluate.py llm")

out = Path(__file__).parent / "Refund Dispute Agent.pdf"
SimpleDocTemplate(str(out), pagesize=letter, leftMargin=72, rightMargin=72, topMargin=72, bottomMargin=72,
                  title="Refund Dispute Agent - Technical Documentation",
                  author="Dakshita Pokharna").build(story)
print(out)
