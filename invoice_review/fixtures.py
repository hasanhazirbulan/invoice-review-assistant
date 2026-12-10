"""Generate text-based synthetic PDF invoices for the demo."""
import argparse
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


def write_invoice(path: Path, layout: str, fields: dict[str, str]) -> None:
    canvas = Canvas(str(path), pagesize=A4, invariant=1)
    canvas.setFont("Helvetica-Bold", 17)
    canvas.drawString(54, 778, "SYNTHETIC INVOICE - " + layout)
    canvas.setFont("Helvetica", 11)
    canvas.drawString(54, 750, "Demo supplier. This document is for testing only.")
    for index, (label, value) in enumerate(fields.items()):
        canvas.drawString(54, 710 - index * 24, f"{label}: {value}")
    canvas.save()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    directory.mkdir(parents=True, exist_ok=True)
    for layout, fields in SAMPLE_LAYOUTS.items():
        write_invoice(directory / f"{layout}.pdf", layout, fields)


SAMPLE_LAYOUTS = {
    "standard": {
        "Invoice Number": "INV-001",
        "Invoice Date": "2026-12-01",
        "Currency": "TRY",
        "Subtotal": "1,000.00",
        "Tax": "200.00",
        "Total": "1,200.00",
    },
    "eu-service": {
        "Invoice ID": "INV-002",
        "Issue Date": "02.12.2026",
        "Currency Code": "EUR",
        "Net Amount": "1.250,00",
        "VAT": "250,00",
        "Amount Due": "1.500,00",
    },
    "tr-commercial": {
        "Fatura No": "INV-003",
        "Fatura Tarihi": "03.12.2026",
        "Para Birimi": "TRY",
        "Ara Toplam": "800,00",
        "KDV": "160,00",
        "Genel Toplam": "950,00",
    },
}


if __name__ == "__main__":
    main()
