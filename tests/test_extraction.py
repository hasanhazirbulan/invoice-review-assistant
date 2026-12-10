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



class AlignedInvoiceTests(unittest.TestCase):
    def test_column_headers_do_not_count_as_invoice_totals(self):
        invoice = parse_text(
            "Example Studio    Invoice Number: DEMO-1\n"
            "Example Street    Invoice Date: 26/10/2026\n"
            "Item    Description    Qty    VAT    Unit Price    Total\n"
            "Subtotal:    2799.00 EUR\n"
            "VAT (20%):    559.80 EUR\n"
            "Total Amount:    3358.80 EUR\n"
        )
        self.assertEqual(str(invoice.issue_date), "2026-10-26")
        self.assertEqual(invoice.currency, "EUR")
        self.assertEqual(str(invoice.tax), "559.80")
        self.assertEqual(invoice.issues, ())

    def test_ambiguous_date_and_conflicting_currency_require_review(self):
        invoice = parse_text(
            "Invoice Number    DEMO-2\n"
            "Invoice Date    01/02/2026\n"
            "Subtotal    100.00 EUR\n"
            "VAT, 20%    20.00 EUR\n"
            "Total Due    120.00 USD\n"
        )
        self.assertEqual(invoice.issues, ("invalid_issue_date", "duplicate_currency"))
