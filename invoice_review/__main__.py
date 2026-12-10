import argparse
import json
import sqlite3
from pathlib import Path

from . import store, web
from .extraction import MAX_PDF_BYTES, ExtractionUnavailable, extract_pdf


def review_queue(connection, reviewer: str) -> None:
    reviewer = reviewer.strip()
    if not reviewer:
        raise ValueError("A reviewer is required.")

    while invoices := store.pending(connection):
        print("\nInvoices pending review:")
        for invoice in invoices:
            details = invoice["payload"]
            amounts = " / ".join(
                details[field] or "unknown" for field in ("subtotal", "tax", "total")
            )
            issues = ", ".join(details["issues"])
            print(
                f'  {invoice["id"]}: {invoice["filename"]!r} | '
                f'invoice {details["invoice_id"] or "unknown"} | '
                f'subtotal / tax / total: {amounts} {details["currency"] or ""} | {issues}'
            )

        try:
            selection = input("Queue ID to review (Enter to exit): ").strip()
            if not selection:
                return
            try:
                invoice_id = int(selection)
            except ValueError:
                print("Enter a queue ID from the list.")
                continue
            if invoice_id not in {invoice["id"] for invoice in invoices}:
                print("Enter a queue ID from the list.")
                continue

            choice = input("Approve or reject [a/r] (Enter to go back): ").strip().lower()
            if not choice:
                continue
            decision = {"a": "approved", "r": "rejected"}.get(choice)
            if decision is None:
                print("Enter a to approve or r to reject.")
                continue
            reason = input("Reason: ").strip()
        except EOFError:
            print()
            return

        try:
            store.decide(connection, invoice_id, decision, reviewer, reason)
        except ValueError as error:
            print(error)
            continue
        print(f"Invoice {invoice_id} {decision}.")

    print("No invoices pending review.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Review synthetic PDF invoices locally.")
    parser.add_argument("--db", type=Path, default=Path("reviews.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    submit = commands.add_parser("submit", help="Extract, validate and record a PDF")
    submit.add_argument("pdf", type=Path)
    commands.add_parser("queue", help="List invoices pending manual review")
    review = commands.add_parser("review", help="Review pending invoices interactively")
    review.add_argument("--reviewer", required=True)
    browser = commands.add_parser("web", help="Open a local browser review queue")
    browser.add_argument("--reviewer", required=True)
    browser.add_argument("--bind", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1",
                         help="Listen address. Use 0.0.0.0 inside the local Docker deployment.")
    browser.add_argument("--port", type=int, metavar="PORT", default=8765)
    decide = commands.add_parser("decide", help="Record a decision on a pending invoice")
    decide.add_argument("invoice_id", type=int)
    decide.add_argument("decision", choices=("approved", "rejected"))
    decide.add_argument("--reviewer", required=True)
    decide.add_argument("--reason", required=True)
    history = commands.add_parser("history", help="Show recorded decisions for an invoice")
    history.add_argument("invoice_id", type=int)
    args = parser.parse_args()

    try:
        if args.command == "web":
            web.serve(args.db, args.reviewer, args.port, args.bind)
            return
        with store.database(args.db) as connection:
            if args.command == "submit":
                with args.pdf.open("rb") as pdf:
                    data = pdf.read(MAX_PDF_BYTES + 1)
                if len(data) > MAX_PDF_BYTES:
                    raise ValueError("PDF exceeds the 8 MiB demo limit.")
                response = store.submit(connection, args.pdf.name, data, extract_pdf(data))
            elif args.command == "queue":
                response = store.pending(connection)
            elif args.command == "review":
                review_queue(connection, args.reviewer)
                return
            elif args.command == "decide":
                response = store.decide(
                    connection, args.invoice_id, args.decision, args.reviewer, args.reason
                )
            else:
                response = store.history(connection, args.invoice_id)
    except (OSError, ValueError, ExtractionUnavailable, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(response, indent=2))


if __name__ == "__main__":
    main()
