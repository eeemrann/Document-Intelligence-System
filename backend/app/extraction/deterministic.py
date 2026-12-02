import re
from typing import Any

from app.core.config import Settings
from app.schemas.documents import InvoiceExtraction, LineItem, SourceSpan

from .base import ProcessingArtifact

MONEY = r"(?:[$€£]|[A-Z]{3}\s*)?\(?-?\d[\d,]*(?:\.\d{1,4})?\)?"


def number(value: object) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    raw = re.sub(r"[^0-9.\-()]", "", str(value).replace(",", ""))
    if raw.startswith("(") and raw.endswith(")"):
        raw = "-" + raw[1:-1]
    try:
        return float(raw)
    except ValueError:
        return None


def match(text: str, patterns: list[str]) -> tuple[str | None, str | None]:
    for pattern in patterns:
        found = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if found:
            return found.group(1).strip(), found.group(0).strip()
    return None, None


class DeterministicProvider:
    name = "deterministic-local"
    version = "1.1"

    def __init__(self, settings: Settings):
        self.settings = settings

    def extract(self, artifact: ProcessingArtifact) -> InvoiceExtraction:
        text = artifact.text
        source: dict[str, list[SourceSpan]] = {}
        confidence: dict[str, float] = {}
        uncertainty = list(artifact.warnings)

        def field(name: str, value: Any, snippet: str | None, score: float = 0.95) -> Any:
            confidence[name] = score if value not in (None, "") else 0.0
            if snippet:
                start = text.find(snippet)
                source[name] = [SourceSpan(start=max(start, 0), end=max(start, 0) + len(snippet), text=snippet)]
            return value or None

        invoice_number, snippet = self._structured_or_text(artifact, ("invoice_number", "invoice_no", "invoice_id"), [r"(?:invoice\s*(?:number|no|#|id)|inv\.?\s*#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9_./-]*)"])
        invoice_date, date_snippet = self._structured_or_text(artifact, ("invoice_date", "date"), [r"(?:invoice\s*)?date\s*[:#-]?\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})"])
        supplier, supplier_snippet = self._structured_or_text(artifact, ("supplier", "supplier_name", "vendor", "vendor_name"), [r"(?:supplier|vendor|from)\s*[:#-]\s*([^\n|]+)"])
        customer, customer_snippet = self._structured_or_text(artifact, ("customer", "customer_name", "buyer", "bill_to"), [r"(?:customer|buyer|bill\s*to|billed\s*to)\s*[:#-]\s*([^\n|]+)"])
        currency, currency_snippet = match(text, [r"\b(USD|EUR|GBP|BDT|INR|CAD|AUD|JPY|CNY)\b"])
        if not currency:
            currency, currency_snippet = self._row_value(artifact, ("currency", "currency_code"))
        currency = currency.upper() if currency else None

        def amount(labels: tuple[str, ...]) -> tuple[float | None, str | None]:
            value, row_source = self._row_value(artifact, labels)
            if value is None:
                label_pattern = "|".join(re.escape(label).replace("\\ ", r"\s*") for label in labels)
                value, row_source = match(text, [rf"(?<![A-Za-z])(?:{label_pattern})(?![A-Za-z])\s*[:=]?\s*({MONEY})"])
            return number(value), row_source

        subtotal, subtotal_snippet = amount(("subtotal", "sub_total", "net_amount"))
        tax, tax_snippet = amount(("tax", "vat", "sales_tax"))
        total, total_snippet = amount(("total", "grand_total", "amount_due", "balance_due"))
        line_items = self.line_items(artifact)
        if not line_items:
            uncertainty.append("no line items identified")
        for name, value, snippet_value in (("invoice_number", invoice_number, snippet), ("invoice_date", invoice_date, date_snippet), ("supplier_name", supplier, supplier_snippet), ("customer_name", customer, customer_snippet), ("currency", currency, currency_snippet), ("subtotal", subtotal, subtotal_snippet), ("tax", tax, tax_snippet), ("total", total, total_snippet)):
            field(name, value, snippet_value)
        confidence["line_items"] = 0.9 if line_items else 0.0
        return InvoiceExtraction(invoice_number=invoice_number, invoice_date=invoice_date, supplier_name=supplier, customer_name=customer, subtotal=subtotal, tax=tax, total=total, currency=currency, line_items=line_items, confidence=confidence, provenance=source, uncertainty=uncertainty, provider=self.name, provider_version=self.version, prompt_version=self.settings.prompt_version)

    def _row_value(self, artifact: ProcessingArtifact, keys: tuple[str, ...]) -> tuple[str | None, str | None]:
        for row in artifact.rows:
            for key in keys:
                if row.get(key) not in (None, ""):
                    return str(row[key]).strip(), f"{key}: {row[key]}"
        return None, None

    def _structured_or_text(self, artifact: ProcessingArtifact, keys: tuple[str, ...], patterns: list[str]) -> tuple[str | None, str | None]:
        value, snippet = self._row_value(artifact, keys)
        if value:
            return value, snippet
        value, snippet = match(artifact.text, patterns)
        return (re.split(r"\s{2,}|\s*\|\s*", value)[0].strip(" :") if value else None), snippet

    def line_items(self, artifact: ProcessingArtifact) -> list[LineItem]:
        items: list[LineItem] = []
        for row in artifact.rows:
            description = row.get("description") or row.get("item") or row.get("product") or row.get("details")
            amount_value = row.get("amount") or row.get("line_total")
            quantity = row.get("quantity") or row.get("qty")
            unit_price = row.get("unit_price") or row.get("price") or row.get("rate")
            if description and (amount_value or unit_price):
                items.append(LineItem(description=str(description), quantity=number(quantity) or 1, unit_price=number(unit_price), amount=number(amount_value)))
        if not items:
            for line in artifact.text.splitlines():
                found = re.match(r"^\s*(.+?)\s+(\d+(?:\.\d+)?)\s+(?:x\s+)?([\d,]+\.\d{1,4})\s+([\d,]+\.\d{1,4})\s*$", line, re.IGNORECASE)
                if found:
                    items.append(LineItem(description=found.group(1).strip(), quantity=number(found.group(2)), unit_price=number(found.group(3)), amount=number(found.group(4))))
        return items
