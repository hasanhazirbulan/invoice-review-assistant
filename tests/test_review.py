import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from invoice_review.extraction import Invoice
from invoice_review.fixtures import SAMPLE_LAYOUTS, write_invoice
from invoice_review.store import database, decide, history, pending, submit


class ReviewTests(unittest.TestCase):
    def test_cli_persists_submission_decision_and_audit_history(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / "review.sqlite3"
            invoice = root / "mismatch.pdf"
            write_invoice(invoice, "tr-commercial", SAMPLE_LAYOUTS["tr-commercial"])

            def run_cli(*args):
                result = subprocess.run(
                    [sys.executable, "-m", "invoice_review", "--db", str(db), *args],
                    capture_output=True, text=True, check=True, timeout=10,
                )
                return json.loads(result.stdout)

            submitted = run_cli("submit", str(invoice))
            self.assertEqual(submitted["payload"]["issues"], ["total_mismatch"])
            self.assertEqual(run_cli("queue"), [submitted])
            invoice_id = str(submitted["id"])
            decision = run_cli(
                "decide", invoice_id, "rejected", "--reviewer", "demo",
                "--reason", "Total does not match the subtotal and tax",
            )
            self.assertEqual(decision["decision"], "rejected")
            self.assertEqual(run_cli("history", invoice_id), [decision])
            self.assertEqual(run_cli("queue"), [])
            self.assertEqual(run_cli("submit", str(invoice))["status"], "rejected")

    def test_decision_is_one_time_and_only_available_for_pending_items(self):
        with database(Path(":memory:")) as db:
            clean = submit(db, "clean.pdf", b"clean", Invoice())
            flagged = submit(db, "flagged.pdf", b"flagged", Invoice(issues=("total_mismatch",)))
            self.assertEqual(clean["status"], "validated")
            self.assertEqual([row["id"] for row in pending(db)], [flagged["id"]])
            with self.assertRaises(ValueError):
                decide(db, clean["id"], "approved", "demo", "looks good")
            with self.assertRaises(ValueError):
                decide(db, flagged["id"], "approved", "demo", " ")
            decide(db, flagged["id"], "approved", "demo", "corrected externally")
            with self.assertRaises(ValueError):
                decide(db, flagged["id"], "rejected", "demo", "changed my mind")
            self.assertEqual(len(history(db, flagged["id"])), 1)
