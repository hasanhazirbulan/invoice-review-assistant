# Invoice Review Assistant

A local Python prototype that extracts fields from synthetic invoice PDFs and
routes inconsistent or unreadable invoices to a human review queue. It uses
synthetic data only and runs without an API key.

## Setup

Use Python 3.12, an installed Poppler `pdftotext` executable, and a virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m invoice_review.fixtures demo-invoices
```

The fixture generator writes three layouts with valid and deliberately
inconsistent totals. The sample invoices use fictional identifiers and suppliers.

## Try the workflow

Use a fresh demo database. Submitting the two examples below assigns the flagged
invoice ID 2. For an existing database, use the ID returned by `submit`.

```sh
.venv/bin/python -m invoice_review --db demo.sqlite3 submit demo-invoices/standard.pdf
.venv/bin/python -m invoice_review --db demo.sqlite3 submit demo-invoices/tr-commercial.pdf
.venv/bin/python -m invoice_review --db demo.sqlite3 queue
.venv/bin/python -m invoice_review --db demo.sqlite3 decide 2 rejected --reviewer demo --reason "Total does not match subtotal plus tax"
.venv/bin/python -m invoice_review --db demo.sqlite3 history 2
```

```mermaid
flowchart LR
    PDF["Synthetic text PDF"] --> Fields["Extract ID, date, currency and amounts"]
    Fields --> Rules{"Validate fields and totals"}
    Rules -->|Pass| Validated["Validated"]
    Rules -->|Issues| Pending["Pending review"]
    Pending --> Decision["Record decision, reviewer and reason"]
```

SQLite stores the extracted fields, validation findings, and review history.
Identical PDF submissions reuse the stored record. A manual decision is accepted
only while an invoice is pending. Currency amounts use Python's `Decimal` type
and are serialized as strings.

### Interactive review

After submitting invoices, open the pending queue:

```sh
.venv/bin/python -m invoice_review --db demo.sqlite3 review --reviewer demo
```

The queue shows each item's ID, extracted amounts, and validation issues.
Select a queue ID, enter `a` to approve or `r` to reject, then enter a reason.
The command refreshes the queue after each decision. Press Enter at the queue
ID prompt to exit. Use `history ID` to see the saved decision, reviewer, reason,
and timestamp. The `queue` and `decide` commands also support scripted use.

A synthetic smoke check verified approval, rejection, blank-reason validation,
queue refresh, and persisted decision history.

### Browser review

Start the local web interface against the same database used for submissions:

```sh
.venv/bin/python -m invoice_review --db demo.sqlite3 web --reviewer demo
```

Open [the invoice dashboard](http://127.0.0.1:8765). The section links show counts for
pending reviews, validated invoices, and past decisions.
Under **Upload invoice**,
choose a synthetic PDF of up to 8 MiB and select **Upload and validate**.
The same local extraction and validation used by `submit` adds invoices
with issues to the queue. Invoices that pass are recorded as validated.
Uploading the same PDF again reuses its existing record. **Validated invoices**
shows the invoice number, currency, subtotal, tax, and total for each invoice
that passed automatic validation.

Each pending invoice shows
its extracted fields and validation issues. Enter a reason and select
**Approve** or **Reject**. The page confirms the decision and refreshes the queue.
The **Decision history** section shows approved and rejected invoices with
their reasons, reviewers, and decision times, including decisions recorded
in the terminal. The server listens on this computer only. Use Ctrl+C to stop it.

A local HTTP check with synthetic PDFs verified pending-only display, approval,
rejection, required reasons, and the display of both saved reasons in the
web history.

A local HTTP check verified uploads of valid, mismatched, and unreadable
synthetic PDFs, duplicate handling, and rejection of non-PDF or oversized files.

A local HTTP check verified that existing and newly uploaded validated
invoices appear with their extracted amounts in the validated section.

The dashboard was checked locally with synthetic PDFs from upload through
validation, approval or rejection, and saved decision history.

## Scope and verification

The MVP supports three known, text-based layouts. An unreadable PDF enters the
review queue. Scanned-image OCR, reviewer authentication, and PostgreSQL
deployment are outside the local demo scope.

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m invoice_review.evaluation
```

The [evaluation report](evaluation.md) records field-level results, missed
reviews, and unnecessary reviews across 12 synthetic cases.

## Optional Gemini comparison

The review workflow runs locally by default. The separate comparison command
generates three synthetic PDFs and sends only those generated files to Gemini.
It compares Gemini's structured output with Poppler and applies the same local
invoice validation to both. This command requires network access and makes
three API requests when all cases complete.

Set `GEMINI_API_KEY` in the local environment. If you keep it in a private
shell environment file outside the repository, load it before running:

```sh
source "$HOME/.config/invoice-review/gemini.env"
.venv/bin/python -m invoice_review.compare_gemini
```

On macOS, if your Python installation cannot find its CA bundle, run the command
with `SSL_CERT_FILE=/etc/ssl/cert.pem` to use the system CA certificates.

In the [recorded live run](gemini-evaluation.md), Gemini and Poppler each
extracted 18 of 18 fields correctly. Both identified the deliberate total
mismatch. The sample covers the three known text-based layouts.
