"""Measure field extraction and review routing on 12 synthetic PDFs."""
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .extraction import extract_pdf
from .fixtures import SAMPLE_LAYOUTS, write_invoice

# Human-labeled normalized values, independent of the parser.
EXPECTED = {
    "standard": ("INV-001", "2026-12-01", "TRY", "1000.00", "200.00", "1200.00"),
    "eu-service": ("INV-002", "2026-12-02", "EUR", "1250.00", "250.00", "1500.00"),
    "tr-commercial": ("INV-003", "2026-12-03", "TRY", "800.00", "160.00", "960.00"),
}
FIELDS = ("invoice_id", "issue_date", "currency", "subtotal", "tax", "total")


def evaluate() -> str:
    rows = []
    field_hits = dict.fromkeys(FIELDS, 0)
    missed_reviews = unnecessary_reviews = 0
    with TemporaryDirectory() as directory:
        pdf = Path(directory) / "case.pdf"
        for layout, original in SAMPLE_LAYOUTS.items():
            expected = EXPECTED[layout]
            _, date_label, _, _, tax_label, total_label = original.keys()
            good_total = expected[-1]
            if layout != "standard":
                good_total = good_total.replace(".", ",")
            clean = original | {total_label: good_total}
            cases = (
                ("clean", clean, expected, ()),
                ("wrong total", clean | {total_label: "1.00"},
                 (*expected[:-1], "1.00"), ("total_mismatch",)),
                ("missing tax", {k: v for k, v in clean.items() if k != tax_label},
                 (*expected[:4], None, expected[-1]), ("missing_tax",)),
                ("invalid date", clean | {date_label: "31.02.2026"},
                 (expected[0], None, *expected[2:]), ("invalid_issue_date",)),
            )
            for name, values, expected_fields, expected_issues in cases:
                write_invoice(pdf, layout, values)
                invoice = extract_pdf(pdf.read_bytes())
                actual = asdict(invoice)
                matches = 0
                for field, value in zip(FIELDS, expected_fields, strict=True):
                    normalized = None if actual[field] is None else str(actual[field])
                    correct = normalized == value
                    field_hits[field] += correct
                    matches += correct
                should_review = bool(expected_issues)
                missed_reviews += should_review and not invoice.needs_review
                unnecessary_reviews += not should_review and invoice.needs_review
                rows.append((layout, name, matches, expected_issues, invoice.issues))

    total = len(rows)
    output = [
        "# Synthetic invoice evaluation", "",
        "Twelve generated PDFs across three layouts. Each layout includes a clean",
        "invoice, a total mismatch, a missing tax field, and an invalid date.",
        "Expected values and validation issues are declared before extraction.", "",
        "| Metric | Result |", "| --- | ---: |",
    ]
    output.extend(f"| {field} | {count}/{total} |" for field, count in field_hits.items())
    output.extend([
        f"| All fields and exact issues | {sum(count == len(FIELDS) and expected == actual for _, _, count, expected, actual in rows)}/{total} |",
        f"| Missed reviews | {missed_reviews}/9 flagged cases |",
        f"| Unnecessary reviews | {unnecessary_reviews}/3 clean cases |",
        "",
        "| Layout | Scenario | Fields correct | Expected issues | Actual issues |",
        "| --- | --- | ---: | --- | --- |",
    ])
    for layout, name, matches, expected, actual in rows:
        output.append(
            f"| {layout} | {name} | {matches}/{len(FIELDS)} | "
            f"{', '.join(expected) or 'None'} | {', '.join(actual) or 'None'} |"
        )
    output.extend([
        "", "These results cover the supported synthetic layouts. Scanned documents,",
        "unseen vendor templates and production accuracy are outside this evaluation.",
    ])
    return "\n".join(output)


if __name__ == "__main__":
    print(evaluate())
