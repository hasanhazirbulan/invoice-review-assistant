"""Compare Gemini and Poppler on the three generated demo invoices."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from .evaluation import EXPECTED, FIELDS
from .extraction import Invoice, extract_pdf
from .fixtures import SAMPLE_LAYOUTS, write_invoice
from .gemini import DEFAULT_MODEL, GeminiError, extract_synthetic_pdf


def count_fields(invoice: Invoice, expected: tuple[str, ...]) -> int:
    return sum(str(getattr(invoice, field)) == value
               for field, value in zip(FIELDS, expected, strict=True))


def compare(model: str) -> str:
    rows = [
        "# Gemini extraction comparison", "",
        f"Model: `{model}`. One live request per generated synthetic invoice.",
        "Both extraction paths use the same local validation rules.", "",
        "| Layout | Poppler fields | Gemini fields | Expected issues | Poppler issues | Gemini issues |",
        "| --- | ---: | ---: | --- | --- | --- |",
    ]
    with TemporaryDirectory() as directory:
        for layout, values in SAMPLE_LAYOUTS.items():
            pdf = Path(directory) / "sample.pdf"
            write_invoice(pdf, layout, values)
            data = pdf.read_bytes()
            local = extract_pdf(data)
            gemini = extract_synthetic_pdf(data, model)
            expected = EXPECTED[layout]
            issues = ()
            if layout == "tr-commercial":
                expected = (*expected[:-1], "950.00")
                issues = ("total_mismatch",)
            rows.append(
                f"| {layout} | {count_fields(local, expected)}/6 | {count_fields(gemini, expected)}/6 | "
                f"{', '.join(issues) or 'None'} | {', '.join(local.issues) or 'None'} | "
                f"{', '.join(gemini.issues) or 'None'} |"
            )
    rows.extend([
        "", "This smoke comparison covers three text-based templates. It does not",
        "measure scanned invoices, unseen layouts, or model consistency across repeated runs.",
    ])
    return "\n".join(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    try:
        summary = compare(args.model)
    except GeminiError as error:
        parser.exit(1, f"{error}\n")
    print(summary)


if __name__ == "__main__":
    main()
