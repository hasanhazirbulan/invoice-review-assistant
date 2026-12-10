"""Browser interface for the local SQLite review queue."""
from email import policy
from email.parser import BytesParser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit

from . import store
from .extraction import MAX_PDF_BYTES, ExtractionUnavailable, extract_pdf

MAX_UPLOAD_BYTES = MAX_PDF_BYTES + 16 * 1024

STYLE = """
:root {
  color-scheme: light;
  --ink: #1a2436;
  --muted: #52637b;
  --line: #dce4ed;
  --paper: #ffffff;
  --surface: #f4f7fa;
  --nav: #14243b;
  --accent: #175e54;
}
* { box-sizing: border-box }
body {
  margin: 0;
  color: var(--ink);
  background: var(--surface);
  font: 1rem/1.5 system-ui, -apple-system, sans-serif;
}
a { color: inherit }
h1, h2, h3, p { margin: 0; overflow-wrap: anywhere }
h1 { font-size: clamp(2rem, 4vw, 3.5rem); line-height: 1.08; letter-spacing: -.055em }
h2 { font-size: 1.25rem; letter-spacing: -.025em }
h3 { font-size: 1rem }
.shell { min-height: 100vh; display: grid; grid-template-columns: 15rem minmax(0, 1fr) }
.sidebar {
  position: sticky; top: 0; align-self: start; height: 100vh;
  display: flex; flex-direction: column; gap: 2.5rem; padding: 1.75rem 1rem;
  color: #eff6fd; background: var(--nav);
}
.brand { display: flex; align-items: center; gap: .75rem; padding: .25rem .45rem; font-weight: 750 }
.brand-icon {
  display: grid; place-items: center; flex: 0 0 2.25rem; width: 2.25rem;
  height: 2.25rem; border-radius: .65rem; background: #a9ead8; color: #144638;
}
.sidebar nav { display: grid; gap: .35rem }
.sidebar nav a { padding: .62rem .75rem; border-radius: .55rem; text-decoration: none; color: #d8e6f5 }
.sidebar nav a:hover, .sidebar nav a:focus-visible { background: #263c58; color: white }
.reviewer { margin-top: auto; border-top: 1px solid #465873; padding: 1rem .45rem 0; color: #c3d5e9 }
.reviewer strong { display: block; color: #fff }
main { width: 100%; max-width: 90rem; margin: 0 auto; padding: clamp(1rem, 4vw, 3.25rem) }
.hero { margin: .25rem 0 1.5rem }
.hero p { color: var(--muted); margin-top: .4rem }
.stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .8rem; margin-bottom: 1.25rem }
.stats a {
  position: relative; display: grid; gap: .18rem; padding: .95rem 1rem;
  border: 1px solid var(--line); border-radius: .8rem; background: var(--paper);
  text-decoration: none; color: var(--muted); font-size: .875rem; font-weight: 650;
}
.stats a:hover { border-color: #7c91a9 }
.stats strong { font-size: 1.8rem; line-height: 1.15; color: var(--ink); font-variant-numeric: tabular-nums }
.stats .pending-stat strong { color: #885113 }
.stats .validated-stat strong { color: var(--accent) }
.dashboard { display: grid; grid-template-columns: minmax(0, 2fr) minmax(15rem, 1fr); gap: 1rem; align-items: start }
.upload, article, .notice {
  border: 1px solid var(--line); border-radius: .9rem; background: var(--paper);
  padding: 1rem; box-shadow: 0 1px 2px #172b4110;
}
article, .notice { margin: .7rem 0 }
.notice { color: var(--muted) }
.feedback { border-color: #a7d3c7; background: #e6f5ef; color: #174e40; margin: 0 0 1rem }
.feedback.error { border-color: #edbfbd; background: #fdf0ef; color: #822b30 }
.group + .group { margin-top: 1.65rem }
section[id] { scroll-margin-top: 1rem }
.card-meta { color: var(--muted); font-size: .875rem }
dl {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(8rem, 1fr));
  gap: .65rem; margin: .9rem 0;
}
dl div { background: var(--surface); border-radius: .45rem; padding: .46rem .6rem }
dt { color: var(--muted); font-size: .875rem }
dd { margin: 0; font-weight: 650; font-variant-numeric: tabular-nums; overflow-wrap: anywhere }
.history p { white-space: pre-wrap }
.badge {
  display: inline-block; margin-bottom: .35rem; padding: .15rem .55rem;
  border-radius: 2rem; background: #dcefe6; color: #135544; font-size: .875rem; font-weight: 700;
}
.badge.rejected { background: #f8e3e3; color: #8c2022 }
.issues { background: #fff3d9; color: #68420d; border-radius: .5rem; padding: .55rem .75rem }
ul { margin: .15rem 0; padding-left: 1.1rem; overflow-wrap: anywhere }
label { display: block; font-weight: 650; margin: .8rem 0 .28rem }
textarea {
  display: block; width: 100%; padding: .65rem; font: inherit; color: inherit;
  background: #fbfcfd; border: 1px solid #9aacbf; border-radius: .5rem; resize: vertical;
}
.actions { display: flex; flex-wrap: wrap; gap: .6rem; margin-top: .7rem }
button, ::file-selector-button { font: inherit; font-weight: 700; border-radius: .5rem; cursor: pointer }
button { padding: .5rem .85rem; border: 1px solid #d59498; color: #8c2022; background: white }
button:hover { background: #fdf0ef }
button[value="approved"], .upload button { background: var(--accent); border-color: var(--accent); color: white }
button[value="approved"]:hover, .upload button:hover { background: #10493f }
.upload { grid-column: 2; grid-row: 1; position: sticky; top: 1rem }
.records { grid-column: 1; grid-row: 1; min-width: 0 }
.upload input { display: block; width: 100%; font: inherit; font-size: .875rem; color: var(--muted) }
::file-selector-button {
  margin-right: .5rem; padding: .42rem .5rem; color: var(--ink);
  background: #edf2f7; border: 1px solid var(--line);
}
.upload button { margin-top: 1rem; width: 100% }
:focus-visible { outline: 3px solid #257dcc; outline-offset: 3px }
@media (max-width: 70rem) {
  .dashboard { grid-template-columns: minmax(0, 1fr) }
  .upload, .records { position: static; grid-column: auto; grid-row: auto }
  .upload button { width: auto }
}
@media (max-width: 50rem) {
  .shell { display: block }
  .sidebar { position: static; height: auto; gap: .5rem; padding: .75rem 1rem }
  .sidebar nav { display: flex; flex-wrap: wrap; gap: 0 }
  .sidebar nav a { padding: .35rem .5rem; font-size: .875rem }
  .reviewer { padding: .45rem .45rem 0; font-size: .875rem }
  .reviewer strong { display: inline }
}
@media (max-width: 25rem) {
  .stats { gap: .4rem }
  .stats a { padding: .6rem .45rem }
  .stats strong { font-size: 1.5rem }
}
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


def invoice_facts(fields):
    details = (
        ("Invoice number", "invoice_id"), ("Issue date", "issue_date"),
        ("Currency", "currency"), ("Subtotal", "subtotal"),
        ("Tax", "tax"), ("Total", "total"),
    )
    return "".join(
        f"<div><dt>{label}</dt><dd>{escape(fields.get(key) or 'Unknown')}</dd></div>"
        for label, key in details
    )


def invoice_card(invoice, token):
    queue_id = invoice["id"]
    fields = invoice["payload"]
    issues = "".join(f"<li>{escape(issue)}</li>" for issue in fields["issues"])
    return f"""
    <article aria-labelledby="invoice-{queue_id}">
      <h3 id="invoice-{queue_id}">{escape(invoice['filename'])}</h3>
      <p class="card-meta">Queue ID {queue_id}</p>
      <dl>{invoice_facts(fields)}</dl>
      <div class="issues"><strong>Validation issues</strong><ul>{issues}</ul></div>
      <form method="post" action="/decide">
        <input type="hidden" name="token" value="{token}">
        <input type="hidden" name="invoice_id" value="{queue_id}">
        <label for="reason-{queue_id}">Reason</label>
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


def serve(db, reviewer, port):
    if not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535.")
    reviewer = reviewer.strip()
    if not reviewer:
        raise ValueError("A reviewer is required.")
    token = token_urlsafe(32)

    class ReviewHandler(BaseHTTPRequestHandler):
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
  <div class="shell">
    <aside class="sidebar">
      <div class="brand"><span class="brand-icon" aria-hidden="true">▤</span> Invoice Review</div>
      <nav aria-label="Dashboard sections">
        <a href="#upload">Upload invoice</a>
        <a href="#pending">Pending review</a>
        <a href="#validated">Validated invoices</a>
        <a href="#history">Decision history</a>
      </nav>
      <p class="reviewer">Reviewer <strong>{escape(reviewer)}</strong></p>
    </aside>
    <main>
      <header class="hero">
        <h1>Invoice dashboard</h1>
        <p>Upload synthetic invoices, check validation results, and record review decisions.</p>
      </header>
      <nav class="stats" aria-label="Invoice counts">
        <a class="pending-stat" href="#pending"><strong>{len(invoices)}</strong>Pending review</a>
        <a class="validated-stat" href="#validated"><strong>{len(validated)}</strong>Validated</a>
        <a href="#history"><strong>{len(reviews)}</strong>Decisions</a>
      </nav>
      {feedback}
      <div class="dashboard">
        <section class="upload" id="upload" aria-labelledby="upload-title">
          <h2 id="upload-title">Upload invoice</h2>
          <form method="post" action="/upload" enctype="multipart/form-data">
            <input type="hidden" name="token" value="{token}">
            <label for="pdf">PDF invoice (up to 8 MiB)</label>
            <input type="file" id="pdf" name="pdf" accept=".pdf,application/pdf" required>
            <button type="submit">Upload and validate</button>
          </form>
        </section>
        <div class="records">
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
        </div>
      </div>
    </main>
  </div>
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

    with ThreadingHTTPServer(("127.0.0.1", port), ReviewHandler) as server:
        print(f"Review queue: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
