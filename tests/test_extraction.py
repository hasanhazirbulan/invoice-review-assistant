import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from invoice_review.extraction import extract_pdf, parse_text
from invoice_review.fixtures import SAMPLE_LAYOUTS, write_invoice


class ExtractionTests(unittest.TestCase):
    def test_extracts_three_pdf_layouts(self):
        expected = (
            ("standard", "INV-001", "TRY", "1200.00", ()),
            ("eu-service", "INV-002", "EUR", "1500.00", ()),
            ("tr-commercial", "INV-003", "TRY", "950.00", ("total_mismatch",)),
        )
        with TemporaryDirectory() as directory:
            for day, (layout, invoice_id, currency, total, issues) in enumerate(expected, 1):
                with self.subTest(layout=layout):
                    path = Path(directory) / "invoice.pdf"
                    write_invoice(path, layout, SAMPLE_LAYOUTS[layout])
                    invoice = extract_pdf(path.read_bytes())
                    self.assertEqual(invoice.invoice_id, invoice_id)
                    self.assertEqual(invoice.issue_date, date(2026, 12, day))
                    self.assertEqual(invoice.currency, currency)
                    self.assertEqual(invoice.total, Decimal(total))
                    self.assertEqual(invoice.issues, issues)

    def test_duplicate_field_is_not_silently_overwritten(self):
        invoice = parse_text("Invoice Number: INV-001\nFatura No: INV-002")
        self.assertIsNone(invoice.invoice_id)
        self.assertIn("duplicate_invoice_id", invoice.issues)

    def test_blank_and_corrupted_inputs(self):
        self.assertEqual(parse_text(" ").issues, ("no_extractable_text",))
        self.assertEqual(extract_pdf(b"not a real pdf").issues, ("unreadable_pdf",))

    def test_invalid_values_are_flagged(self):
        invoice = parse_text("Invoice Date: 2026-02-30\nSubtotal: 1,23.00\nCurrency: GBP")
        for issue in ("invalid_issue_date", "invalid_subtotal", "invalid_currency"):
            self.assertIn(issue, invoice.issues)
