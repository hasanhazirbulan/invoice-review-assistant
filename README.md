# Invoice Review Assistant

A Python application that extracts key fields from PDF invoices, checks the
totals, and sends invoices with issues to a human review queue. Reviewers can
approve or reject an invoice and see who made each decision, when, and why.

The core workflow runs locally without an API key. It uses Poppler for PDF
text extraction, Python's `Decimal` for amount checks, and SQLite for records
and decision history.

## Project retrospective

**Problem.** Invoice entry errors and duplicate uploads are hard to audit.

**Engineering decision & trade-off.** Use local Poppler extraction, exact Decimal arithmetic and a persistent human review queue instead of automatic approval.

**What changed / evidence.** Documented evaluation: 12/12 synthetic cases; two fictional text PDFs matched all six fields; the scan went to review. No production savings measured.

**What I would do differently today.** Evaluate more layouts and scans independently, then measure false approvals and reviewer time before real integration.


## Quick demo

![12-second demo of the app validating standard.pdf and saving the rejection reason for tr-commercial.pdf](docs/invoice-demo.gif)

1. Upload `standard.pdf` (`INV-001`). The subtotal of **1,000.00 TRY** plus
   **200.00 TRY** tax matches the **1,200.00 TRY** total. The invoice appears
   under **Validated invoices**.
2. Upload `tr-commercial.pdf` (`INV-003`). The app flags a mismatch and
   sends the invoice to **Pending review**. The reviewer selects **Reject**,
   and **Decision history** records the reason.

   > Amount mismatch: subtotal plus tax is 960.00 TRY, but the invoice shows 950.00 TRY.

## How I built it

| Step | What I built | How I checked it |
| --- | --- | --- |
| 1. Extract invoice fields | Used Poppler to get text from three fictional invoice layouts. Parsed the invoice number, date, currency, subtotal, tax, and total. | Compared extracted fields with known values in generated PDFs. |
| 2. Validate the invoice | Checked required fields and verified that subtotal plus tax equals the total using decimal arithmetic. | Tested valid invoices, mismatched totals, missing tax, and invalid dates. |
| 3. Add human review | Stored invoice results and review decisions in SQLite. Used a PDF hash to reuse existing records on repeat uploads. | Verified that only pending invoices can receive a decision and that each decision requires a reason. |
| 4. Build the web interface | Added PDF upload, a review queue, a list of validated invoices, and decision history. The browser and CLI use the same database. | Ran the workflow from upload to saved approval or rejection. |
| 5. Test unfamiliar PDFs | Added support for aligned text columns, more date formats, and explicit currency information. | Checked two public fictional text invoices against their source fields and verified that an image-only scan went to review. |
| 6. Package for deployment | Created a Docker Compose setup with a non-root application user, a health check, and a persistent SQLite volume. | Built the image, uploaded two synthetic invoices, and checked their records after restarting the container. |

I also compared the local parser with Gemini on three synthetic invoices. Both
matched 18 of 18 checked fields and detected the deliberate amount mismatch.
The comparison is an optional experiment. [Gemini evaluation](gemini-evaluation.md)

## How an invoice moves through the app

```mermaid
flowchart LR
    PDF["Upload PDF"] --> Extract["Extract fields with Poppler"]
    Extract --> Validate{"Check fields and totals"}
    Validate -->|Pass| Validated["Validated invoices"]
    Validate -->|Issues| Pending["Pending review"]
    Pending --> Decision["Approve or reject with a reason"]
    Decision --> History["Decision history"]
```

## Try it locally

1. From the checkout, start the app with Docker and Compose.

   ```sh
   docker compose up --build --wait
   ```

2. Generate fictional PDFs using Python 3.12.

   ```sh
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   .venv/bin/python -m invoice_review.fixtures demo-invoices
   ```

3. Open [Invoice Review](http://127.0.0.1:8765/) and upload
   `demo-invoices/standard.pdf`. Check **Validated invoices** for
   `INV-001` and its total of **1,200.00 TRY**.
4. Upload `demo-invoices/tr-commercial.pdf`. Under **Pending review**,
   check the amount mismatch. The subtotal plus tax is **960.00 TRY** and the
   invoice shows **950.00 TRY**. Enter a reason and select **Reject**.
5. Open **Decision history** to see the rejection. Run
   `docker compose restart`, then refresh the page to confirm the decision
   and its reason are still there.

### Run without Docker

Install Poppler so that `pdftotext` is on your PATH, then use the Python
environment from step 2.

```sh
.venv/bin/python -m invoice_review --db demo.sqlite3 web --reviewer demo
```

Run `.venv/bin/python -m invoice_review --help` for the upload, queue, review,
and history commands.

## Verification

| Check | Result |
| --- | --- |
| Automated tests | 12 passed |
| Built-in synthetic evaluation | 12 of 12 cases matched the expected fields and review outcomes |
| Public fictional PDF evaluation | Two text invoices matched all six fields each. The two-page scan went to manual review. |
| Docker restart | The validated invoice and the rejected invoice's saved reason both persisted on Linux ARM64. |

See the [synthetic evaluation](evaluation.md) and the
[public PDF evaluation](public-pdf-evaluation.md) for the source files, expected
values, and results. Run the local checks with Poppler installed:

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m invoice_review.evaluation
```

## Deployment notes

- Compose listens on localhost and stores SQLite data in the named `reviews`
  volume. That volume survives restarts and ordinary `docker compose down`.
- `GET /health` returns HTTP 204 when SQLite is readable and Poppler is available.
- The app is designed for private, single-user deployment. For a remote host,
  keep the port on loopback and connect through an SSH tunnel such as
  `ssh -N -L 8765:127.0.0.1:8765 user@server`.
- The parser handles supported text layouts and sends documents with missing
  or ambiguous fields to review. Image-only scans require manual review.

<details>
<summary>Back up the Docker database</summary>

```sh
docker compose exec -T invoice-review python -c "import sqlite3; source=sqlite3.connect('/data/reviews.sqlite3'); backup=sqlite3.connect('/tmp/reviews-backup.sqlite3'); source.backup(backup); backup.close(); source.close()"
docker compose cp invoice-review:/tmp/reviews-backup.sqlite3 ./reviews-backup.sqlite3
```

</details>

<details>
<summary>Run the optional Gemini comparison</summary>

Set `GEMINI_API_KEY` in your local environment, outside the repository. The
comparison sends only three generated synthetic PDFs to Gemini.

```sh
.venv/bin/python -m invoice_review.compare_gemini
```

</details>
