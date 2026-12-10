import argparse
import json
import sqlite3
from pathlib import Path

from . import store
from .extraction import MAX_PDF_BYTES, ExtractionUnavailable, extract_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="Review synthetic PDF invoices locally.")
    parser.add_argument("--db", type=Path, default=Path("reviews.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    submit = commands.add_parser("submit", help="Extract, validate and record a PDF")
    submit.add_argument("pdf", type=Path)
    commands.add_parser("queue", help="List invoices pending manual review")
    decide = commands.add_parser("decide", help="Record a decision on a pending invoice")
    decide.add_argument("invoice_id", type=int)
    decide.add_argument("decision", choices=("approved", "rejected"))
    decide.add_argument("--reviewer", required=True)
    decide.add_argument("--reason", required=True)
    history = commands.add_parser("history", help="Show recorded decisions for an invoice")
    history.add_argument("invoice_id", type=int)
    args = parser.parse_args()

    try:
        with store.database(args.db) as connection:
            if args.command == "submit":
                with args.pdf.open("rb") as pdf:
                    data = pdf.read(MAX_PDF_BYTES + 1)
                if len(data) > MAX_PDF_BYTES:
                    raise ValueError("PDF exceeds the 8 MiB demo limit.")
                response = store.submit(connection, args.pdf.name, data, extract_pdf(data))
            elif args.command == "queue":
                response = store.pending(connection)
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
