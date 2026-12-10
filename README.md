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
