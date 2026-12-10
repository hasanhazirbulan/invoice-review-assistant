"""Browser interface for the local SQLite review queue."""
import sqlite3
from email import policy
from email.parser import BytesParser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import token_urlsafe
from shutil import which
from urllib.parse import parse_qs, urlsplit

from . import store
from .extraction import MAX_PDF_BYTES, ExtractionUnavailable, extract_pdf

MAX_UPLOAD_BYTES = MAX_PDF_BYTES + 16 * 1024

STYLE = """
:root {
  color-scheme: light;
  --ink: #172b26;
  --muted: #52645c;
  --line: #dce5df;
  --green: #205846;
}
* { box-sizing: border-box }
body {
  margin: 0; background: #f6f8f5; color: var(--ink);
  font: 1rem/1.5 system-ui, -apple-system, sans-serif;
}
a { color: var(--green) }
h1, h2, h3, p { margin: 0; overflow-wrap: anywhere }
h1 { font-size: clamp(2rem, 6vw, 3.4rem); line-height: 1.1; letter-spacing: -.06em }
h2 { font-size: 1.3rem; letter-spacing: -.025em }
h3 { font-size: 1rem }
main { max-width: 54rem; margin: auto; padding: clamp(1rem, 5vw, 3.5rem) }
.hero { margin-bottom: 1.25rem }
.hero p, .card-meta { color: var(--muted); font-size: .875rem }
.hero p { margin-top: .35rem }
.upload, article {
  padding: clamp(1rem, 3vw, 1.4rem); border: 1px solid var(--line);
  border-radius: .85rem; background: #fff;
}
.upload { background: #e9f3ec; border-color: #cbded2 }
.upload form { margin-top: .75rem }
.upload label { margin-top: 0 }
.upload-controls { display: flex; gap: .7rem; flex-wrap: wrap; align-items: center }
.upload input { min-width: 0; max-width: 100%; font: inherit; color: var(--muted); font-size: .875rem }
nav { display: flex; flex-wrap: wrap; gap: .65rem 1.15rem; margin: 1.25rem 0 }
nav a { font-size: .875rem; font-weight: 650; text-underline-offset: .22em }
nav a:hover { color: #103e30 }
section[id] { scroll-margin-top: 1rem }
.group { border-top: 1px solid var(--line); padding-top: 1.05rem; margin-bottom: 1.4rem }
article { margin-top: .65rem }
.notice { color: var(--muted); margin: .45rem 0 }
.feedback { padding: .7rem .85rem; margin-bottom: .85rem; border-radius: .55rem; background: #e9f3ec; color: #174e40 }
.feedback.error { background: #fdf0ef; color: #822b30 }
dl {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(7.5rem, 1fr));
  gap: .55rem .8rem; margin: .85rem 0;
}
dt { color: var(--muted); font-size: .875rem }
dd { margin: 0; font-weight: 650; font-variant-numeric: tabular-nums; overflow-wrap: anywhere }
.validated dl { margin-bottom: 0 }
.history article p { white-space: pre-wrap }
.badge {
  display: inline-block; margin-bottom: .45rem; padding: .15rem .55rem;
  border-radius: 1rem; background: #e5f3eb; color: #17533c; font-size: .875rem; font-weight: 700;
}
.badge.rejected { background: #f9e8e7; color: #83262a }
.issues { background: #fff4df; color: #68420d; border-radius: .5rem; padding: .65rem .8rem }
ul { margin: .16rem 0 0; padding-left: 1.15rem; overflow-wrap: anywhere }
label { display: block; font-weight: 650; margin: .8rem 0 .28rem }
textarea {
  display: block; width: 100%; padding: .6rem; font: inherit; color: inherit;
  background: #fcfdfc; border: 1px solid #91a39a; border-radius: .5rem; resize: vertical;
}
.actions { display: flex; flex-wrap: wrap; gap: .6rem; margin-top: .65rem }
button, ::file-selector-button { font: inherit; font-weight: 650; border-radius: .5rem; cursor: pointer }
button { padding: .5rem .8rem; border: 1px solid #b87c7f; color: #83262a; background: #fff }
button:hover { background: #fdf0ef }
button[value="approved"], .upload button { background: var(--green); border-color: var(--green); color: #fff }
button[value="approved"]:hover, .upload button:hover { background: #174332 }
::file-selector-button { margin-right: .45rem; padding: .45rem .55rem; background: #fff; border: 1px solid #aabcaf; color: var(--ink) }
:focus-visible { outline: 3px solid #257dcc; outline-offset: 3px }
"""


def parse_upload(content_type: str, body: bytes) -> tuple[bytes, str, bytes]:
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body
    )
    if not message.is_multipart() or message.defects:
        raise ValueError("Invalid PDF upload form.")

    fields = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if (
            name not in {"token", "pdf"}
            or name in fields
            or part.get_content_disposition() != "form-data"
            or part.is_multipart()
            or part.defects
        ):
            raise ValueError("Invalid PDF upload form.")
        fields[name] = part

    if "pdf" not in fields or "token" not in fields:
        raise ValueError("Select a PDF invoice to upload.")
    pdf = fields["pdf"]
    filename = (pdf.get_filename() or "").replace("\\", "/").rsplit("/", 1)[-1]
    data = pdf.get_payload(decode=True)
    if len(data) > MAX_PDF_BYTES:
        raise ValueError("PDF exceeds the 8 MiB demo limit.")
    if not filename.lower().endswith(".pdf") or b"%PDF-" not in data[:1024]:
        raise ValueError("Select a PDF invoice to upload.")
    return fields["token"].get_payload(decode=True), filename, data


INVOICE_FIELDS = {
    "invoice_id": "Invoice number",
    "issue_date": "Issue date",
    "currency": "Currency",
    "subtotal": "Subtotal",
    "tax": "Tax",
    "total": "Total",
}

ISSUE_MESSAGES = {
    "total_mismatch": "The subtotal plus tax does not match the invoice total.",
    "no_extractable_text": "No readable text was found in this PDF.",
    "unreadable_pdf": "This PDF could not be opened for validation.",
    "pdf_too_large": "This PDF exceeds the 8 MiB size limit.",
    "pdf_extraction_timeout": "The PDF took too long to read.",
}


def describe_issue(issue):
    kind, _, field = issue.partition("_")
    label = INVOICE_FIELDS.get(field)
    if label and kind in {"missing", "invalid", "duplicate"}:
        return f"{kind.capitalize()} field: {label}."
    return ISSUE_MESSAGES.get(issue, issue.replace("_", " ").capitalize())


def invoice_facts(fields):
    return "".join(
        f"<div><dt>{label}</dt><dd>{escape(fields.get(key) or 'Unknown')}</dd></div>"
        for key, label in INVOICE_FIELDS.items()
    )


def invoice_card(invoice, token):
    queue_id = invoice["id"]
    fields = invoice["payload"]
    issues = "".join(f"<li>{escape(describe_issue(issue))}</li>" for issue in fields["issues"])
    return f"""
    <article aria-labelledby="invoice-{queue_id}">
      <h3 id="invoice-{queue_id}">{escape(invoice['filename'])}</h3>
      <p class="card-meta">Queue ID {queue_id}</p>
      <dl>{invoice_facts(fields)}</dl>
      <div class="issues"><strong>Why this needs review</strong><ul>{issues}</ul></div>
      <form method="post" action="/decide">
        <input type="hidden" name="token" value="{token}">
        <input type="hidden" name="invoice_id" value="{queue_id}">
        <label for="reason-{queue_id}">Reason for decision</label>
        <textarea name="reason" id="reason-{queue_id}" rows="2" maxlength="1000"
                  required></textarea>
        <div class="actions">
          <button name="decision" value="approved">Approve</button>
          <button name="decision" value="rejected">Reject</button>
        </div>
      </form>
    </article>"""


def validated_card(invoice):
    invoice_id = invoice["id"]
    return f"""
    <article aria-labelledby="validated-{invoice_id}">
      <h3 id="validated-{invoice_id}">{escape(invoice['filename'])}</h3>
      <dl>{invoice_facts(invoice['payload'])}</dl>
    </article>"""


def decision_card(review):
    invoice_id = review["invoice_id"]
    invoice_number = review["payload"].get("invoice_id") or "Unknown"
    decision = review["decision"]
    return f"""
    <article aria-labelledby="decision-{invoice_id}">
      <span class="badge {escape(decision)}">{escape(decision.title())}</span>
      <h3 id="decision-{invoice_id}">{escape(review['filename'])}</h3>
      <dl>
        <div><dt>Queue ID</dt><dd>{invoice_id}</dd></div>
        <div><dt>Invoice number</dt><dd>{escape(invoice_number)}</dd></div>
        <div><dt>Reviewer</dt><dd>{escape(review['reviewer'])}</dd></div>
        <div><dt>Decision time (UTC)</dt><dd>{escape(review['decided_at'])}</dd></div>
      </dl>
      <strong>Reason</strong>
      <p>{escape(review['reason'])}</p>
    </article>"""


def serve(db, reviewer, port, bind="127.0.0.1"):
    if not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535.")
    reviewer = reviewer.strip()
    if not reviewer:
        raise ValueError("A reviewer is required.")
    token = token_urlsafe(32)

    class ReviewHandler(BaseHTTPRequestHandler):
        timeout = 20

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def queue_page(self, notice="", status=200):
            with store.database(db) as connection:
                connection.execute("BEGIN")
                invoices = store.pending(connection)
                validated = store.validated(connection)
                reviews = store.completed_reviews(connection)
            cards = "".join(invoice_card(invoice, token) for invoice in invoices)
            validated_cards = "".join(validated_card(invoice) for invoice in validated)
            decisions = "".join(decision_card(review) for review in reviews)
            alert_class = " error" if status >= 400 else ""
            feedback = (
                f'<p class="notice feedback{alert_class}" role="status">{escape(notice)}</p>'
                if notice else ""
            )
            content = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Invoice Review Assistant</title>
  <style>{STYLE}</style>
</head>
<body>
  <main>
    <header class="hero">
      <h1>Invoice Review</h1>
      <p>Reviewer: {escape(reviewer)}</p>
    </header>
    {feedback}
    <section class="upload" id="upload" aria-labelledby="upload-title">
      <h2 id="upload-title">Upload invoice</h2>
      <form method="post" action="/upload" enctype="multipart/form-data">
        <input type="hidden" name="token" value="{token}">
        <label for="pdf">Synthetic PDF (up to 8 MiB)</label>
        <div class="upload-controls">
          <input type="file" id="pdf" name="pdf" accept=".pdf,application/pdf" required>
          <button type="submit">Upload and validate</button>
        </div>
      </form>
    </section>
    <nav aria-label="Invoice sections">
      <a href="#pending">Pending review ({len(invoices)})</a>
      <a href="#validated">Validated invoices ({len(validated)})</a>
      <a href="#history">Decision history ({len(reviews)})</a>
    </nav>
    <section class="group" id="pending" aria-labelledby="pending-title">
      <h2 id="pending-title">Pending review</h2>
      {cards or '<p class="notice">No invoices pending review.</p>'}
    </section>
    <section class="group validated" id="validated" aria-labelledby="validated-title">
      <h2 id="validated-title">Validated invoices</h2>
      {validated_cards or '<p class="notice">No validated invoices yet.</p>'}
    </section>
    <section class="group history" id="history" aria-labelledby="history-title">
      <h2 id="history-title">Decision history</h2>
      {decisions or '<p class="notice">No decisions recorded yet.</p>'}
    </section>
  </main>
</body>
</html>""".encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            if not self.valid_host():
                self.send_error(400)
                return
            url = urlsplit(self.path)
            if url.path == "/health":
                try:
                    with store.database(db) as connection:
                        connection.execute("SELECT id FROM invoices LIMIT 1").fetchone()
                except (OSError, sqlite3.Error):
                    self.send_error(503)
                    return
                if which("pdftotext") is None:
                    self.send_error(503)
                    return
                self.send_response(204)
                self.end_headers()
                return
            if url.path != "/":
                self.send_error(404)
                return
            result = parse_qs(url.query).get("result", [""])[0]
            notice = {
                "approved": "Invoice approved.",
                "rejected": "Invoice rejected.",
                "upload-validated": "Invoice validated. No review needed.",
                "upload-pending": "Invoice is in the review queue.",
                "upload-approved": "This invoice was already approved. See decision history.",
                "upload-rejected": "This invoice was already rejected. See decision history.",
            }
            self.queue_page(notice.get(result, ""))

        def redirect_to_queue(self, result):
            self.send_response(303)
            self.send_header("Location", f"/?result={result}")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def upload(self):
            if self.headers.get_content_type() != "multipart/form-data":
                self.queue_page("Select a PDF invoice to upload.", 400)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > MAX_UPLOAD_BYTES:
                    self.queue_page("PDF exceeds the 8 MiB demo limit.", 413)
                    return
                if length <= 0:
                    raise ValueError("Select a PDF invoice to upload.")
                body = self.rfile.read(length)
                if len(body) != length:
                    raise ValueError("Incomplete upload. Select the PDF and try again.")
                submitted_token, filename, data = parse_upload(self.headers["Content-Type"], body)
            except ValueError as error:
                self.queue_page(str(error), 400)
                return

            if submitted_token != token.encode("ascii"):
                self.send_error(403)
                return
            try:
                invoice = extract_pdf(data)
            except ExtractionUnavailable as error:
                self.queue_page(str(error), 503)
                return
            with store.database(db) as connection:
                record = store.submit(connection, filename, data, invoice)
            self.redirect_to_queue(f"upload-{record['status']}")

        def do_POST(self):
            if not self.valid_host():
                self.send_error(400)
                return
            if self.path == "/upload":
                self.upload()
                return
            if self.path != "/decide":
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 16384:
                    raise ValueError
                form = parse_qs(self.rfile.read(length).decode("utf-8"), max_num_fields=4)
                if form.get("token") != [token]:
                    self.send_error(403)
                    return
                invoice_id, = form["invoice_id"]
                decision, = form["decision"]
                reason, = form.get("reason", [""])
                invoice_id = int(invoice_id)
                if len(reason) > 1000:
                    self.queue_page("Enter a reason of at most 1,000 characters.", 400)
                    return
            except (KeyError, ValueError):
                self.queue_page("Invalid decision form.", 400)
                return

            try:
                with store.database(db) as connection:
                    store.decide(connection, invoice_id, decision, reviewer, reason)
            except ValueError as error:
                self.queue_page(str(error), 400)
                return

            self.redirect_to_queue(decision)

    with ThreadingHTTPServer((bind, port), ReviewHandler) as server:
        print(f"Review queue: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
