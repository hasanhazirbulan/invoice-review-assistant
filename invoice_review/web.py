"""Browser interface for the local SQLite review queue."""
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit

from . import store

STYLE = """
* { box-sizing: border-box }
body { margin: 0; background: #f0f4f8; color: #172b41;
       font: 1rem/1.55 system-ui, sans-serif }
main { max-width: 56rem; margin: 3rem auto; padding: 0 1.25rem }
h1 { font-size: clamp(1.75rem, 5vw, 2.75rem); margin: 0; letter-spacing: -.035em }
h2, p { margin: 0 0 .5rem; overflow-wrap: anywhere }
header { border-bottom: 2px solid #bacbdb; margin-bottom: 1.5rem; padding-bottom: 1rem }
header p { color: #42586f }
article, .notice { background: white; border: 1px solid #bacbdb; border-radius: .75rem;
                    padding: 1.25rem; margin: 1rem 0 }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(8rem, 1fr));
     gap: .75rem; margin: 1rem 0 }
dt { color: #42586f; font-size: .875rem }
dd { margin: 0; font-variant-numeric: tabular-nums; overflow-wrap: anywhere }

.history { margin-top: 2.5rem }
.history h3 { margin: 0; overflow-wrap: anywhere }
.history p { white-space: pre-wrap }
.badge { display: inline-block; padding: .15rem .5rem; border-radius: .35rem;
         background: #dcefe6; color: #135544; font-weight: 650 }
.badge.rejected { background: #f8e3e3; color: #8c2022 }
.issues { background: #fff3d9; border-radius: .35rem; padding: .6rem .75rem }
ul { margin: .25rem 0; padding-left: 1.25rem; overflow-wrap: anywhere }
label { display: block; font-weight: 650; margin-top: 1rem }
textarea { display: block; width: 100%; padding: .65rem; font: inherit;
           border: 1px solid #637b93; border-radius: .35rem; resize: vertical }
.actions { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: .85rem }
button { font: inherit; font-weight: 650; padding: .5rem 1rem;
         border: 1px solid #9b292b; border-radius: .35rem;
         color: #8c2022; background: white; cursor: pointer }
button[value="approved"] { background: #135544; border-color: #135544; color: white }
:focus-visible { outline: 3px solid #145eab; outline-offset: 3px }
"""


def invoice_card(invoice, token):
    queue_id = invoice["id"]
    fields = invoice["payload"]
    details = (
        ("Invoice number", "invoice_id"), ("Issue date", "issue_date"),
        ("Currency", "currency"), ("Subtotal", "subtotal"),
        ("Tax", "tax"), ("Total", "total"),
    )
    facts = "".join(
        f"<div><dt>{label}</dt><dd>{escape(fields.get(key) or 'Unknown')}</dd></div>"
        for label, key in details
    )
    issues = "".join(f"<li>{escape(issue)}</li>" for issue in fields["issues"])
    return f"""
    <article aria-labelledby="invoice-{queue_id}">
      <h2 id="invoice-{queue_id}">{escape(invoice['filename'])}</h2>
      <p>Queue ID {queue_id}</p>
      <dl>{facts}</dl>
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
                reviews = store.completed_reviews(connection)
            cards = "".join(invoice_card(invoice, token) for invoice in invoices)
            decisions = "".join(decision_card(review) for review in reviews)
            feedback = f'<p class="notice" role="status">{escape(notice)}</p>' if notice else ""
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
    <header><h1>Invoice review queue</h1>
      <p>{len(invoices)} pending · Reviewer {escape(reviewer)}</p>
    </header>
    {feedback}
    {cards or '<p class="notice">No invoices pending review.</p>'}
    <section class="history" aria-labelledby="history-title">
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
            if url.path != "/":
                self.send_error(404)
                return
            result = parse_qs(url.query).get("result", [""])[0]
            notice = {"approved": "Invoice approved.", "rejected": "Invoice rejected."}
            self.queue_page(notice.get(result, ""))

        def do_POST(self):
            if not self.valid_host():
                self.send_error(400)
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

            self.send_response(303)
            self.send_header("Location", f"/?result={decision}")
            self.send_header("Content-Length", "0")
            self.end_headers()

    with ThreadingHTTPServer(("127.0.0.1", port), ReviewHandler) as server:
        print(f"Review queue: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
