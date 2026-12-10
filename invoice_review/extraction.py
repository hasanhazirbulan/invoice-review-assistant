"""Extract fields from supported text-based invoice layouts."""
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from subprocess import PIPE, TimeoutExpired, run

FIELD_LABELS = {
    "invoice_id": ("Invoice Number", "Invoice ID", "Fatura No"),
    "issue_date": ("Invoice Date", "Issue Date", "Fatura Tarihi"),
    "currency": ("Currency", "Currency Code", "Para Birimi"),
    "subtotal": ("Subtotal", "Net Amount", "Ara Toplam"),
    "tax": ("Tax", "VAT", "KDV"),
    "total": ("Total", "Amount Due", "Total Amount", "Total Due", "Genel Toplam"),
}
LABEL_TO_FIELD = {
    label.casefold(): field for field, labels in FIELD_LABELS.items() for label in labels
}
MONEY_PATTERNS = (
    (re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}"), ",", "."),
    (re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+),[0-9]{2}"), ".", ","),
)
CURRENCY_CODES = {"TRY", "EUR", "USD"}
AMOUNT_FIELDS = {"subtotal", "tax", "total"}
MAX_PDF_BYTES = 8 * 1024 * 1024


class ExtractionUnavailable(RuntimeError):
    """The local PDF extractor is unavailable."""


@dataclass(frozen=True)
class Invoice:
    invoice_id: str | None = None
    issue_date: date | None = None
    currency: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal | None = None
    issues: tuple[str, ...] = ()

    @property
    def needs_review(self) -> bool:
        return bool(self.issues)


def parse_amount(value: str) -> Decimal:
    for pattern, grouping, decimal_separator in MONEY_PATTERNS:
        if pattern.fullmatch(value):
            normalized = value.replace(grouping, "").replace(decimal_separator, ".")
            if len(normalized.split(".")[0]) <= 12:
                return Decimal(normalized)
    raise ValueError("Expected a nonnegative amount with two decimal places")


def parse_date(value: str) -> date:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return date.fromisoformat(value)
    if re.fullmatch(r"[0-9]{1,2} [A-Za-z]+ [0-9]{4}", value):
        return datetime.strptime(value, "%d %B %Y").date()
    if re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", value):
        first, second, _ = map(int, value.split("/"))
        if first > 12:
            return datetime.strptime(value, "%d/%m/%Y").date()
        if second > 12:
            return datetime.strptime(value, "%m/%d/%Y").date()
        raise ValueError("Ambiguous numeric date")
    return datetime.strptime(value, "%d.%m.%Y").date()


def parse_text(text: str) -> Invoice:
    if not text.strip():
        return Invoice(issues=("no_extractable_text",))

    values: dict[str, list[str]] = {field: [] for field in FIELD_LABELS}
    currencies = set()
    for line in text.splitlines():
        # Poppler separates table columns with runs of two or more spaces.
        columns = re.split(r" {2,}", line.strip())
        if {"description", "unit price"} <= {column.casefold() for column in columns}:
            continue
        for index, column in enumerate(columns):
            label, separator, value = column.partition(":")
            normalized = re.sub(r"^VAT(?: \([0-9.]+%\)|, [0-9.]+%)$", "VAT", label.strip(), flags=re.I)
            field = LABEL_TO_FIELD.get(normalized.casefold())
            if field is None:
                continue
            if not value.strip() and index + 1 < len(columns):
                value = columns[index + 1]
            if not value.strip() and not separator:
                continue
            value = value.strip()
            if field in AMOUNT_FIELDS:
                amount, _, suffix = value.rpartition(" ")
                if amount and suffix.upper() in CURRENCY_CODES:
                    currencies.add(suffix.upper())
                    value = amount
            values[field].append(value)
        if re.search(r"\bamounts are in US dollars\.", line, re.I):
            currencies.add("USD")

    explicit = values["currency"]
    if not explicit:
        explicit.extend(sorted(currencies))
    elif len(explicit) == 1 and explicit[0].upper() in CURRENCY_CODES:
        explicit.extend(sorted(currencies - {explicit[0].upper()}))
    return validate_fields(values)


def validate_fields(values: dict[str, list[str]]) -> Invoice:
    issues = []
    fields = {}
    for field, entries in values.items():
        if len(entries) > 1:
            issues.append(f"duplicate_{field}")
            continue
        if not entries or not entries[0]:
            issues.append(f"missing_{field}")
            continue
        value = entries[0]
        try:
            if field == "invoice_id":
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,39}", value):
                    raise ValueError("Invalid invoice identifier")
                fields[field] = value
            elif field == "issue_date":
                fields[field] = parse_date(value)
            elif field == "currency":
                if value.upper() not in CURRENCY_CODES:
                    raise ValueError("Unsupported currency")
                fields[field] = value.upper()
            else:
                fields[field] = parse_amount(value)
        except ValueError:
            issues.append(f"invalid_{field}")

    if {"subtotal", "tax", "total"} <= fields.keys():
        if fields["subtotal"] + fields["tax"] != fields["total"]:
            issues.append("total_mismatch")
    return Invoice(**fields, issues=tuple(issues))


def extract_pdf(data: bytes) -> Invoice:
    if len(data) > MAX_PDF_BYTES:
        return Invoice(issues=("pdf_too_large",))
    try:
        result = run(
            ["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
            input=data,
            stdout=PIPE,
            stderr=PIPE,
            timeout=10,
        )
    except FileNotFoundError as error:
        raise ExtractionUnavailable("Install Poppler and add pdftotext to PATH.") from error
    except TimeoutExpired:
        return Invoice(issues=("pdf_extraction_timeout",))
    if result.returncode:
        return Invoice(issues=("unreadable_pdf",))
    return parse_text(result.stdout.decode("utf-8", errors="replace"))
