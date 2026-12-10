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
