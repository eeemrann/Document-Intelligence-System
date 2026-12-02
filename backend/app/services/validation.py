from datetime import date, datetime
from typing import Any, Callable, Literal

from app.schemas.documents import Finding, InvoiceExtraction, ValidationSummary


def _finding(code: str, field: str | None, message: str, severity: Literal["info", "warning", "error", "critical"] = "error", evidence: dict[str, Any] | None = None) -> Finding:
    return Finding(code=code, field=field, message=message, severity=severity, evidence=evidence)


def validate_invoice(invoice: InvoiceExtraction, duplicate_lookup: Callable[[str, str | None], bool] | None = None) -> ValidationSummary:
    findings: list[Finding] = []
    for field, label in (("invoice_number", "invoice number"), ("invoice_date", "invoice date"), ("supplier_name", "supplier"), ("total", "total")):
        if getattr(invoice, field) in (None, ""):
            findings.append(_finding("missing_required", field, f"Missing {label}; manual review required", "error"))
    if invoice.invoice_date:
        normalized = invoice.invoice_date.replace("/", "-")
        try:
            date.fromisoformat(normalized)
        except ValueError:
            try:
                datetime.strptime(invoice.invoice_date, "%d-%m-%Y")
            except ValueError:
                findings.append(_finding("invalid_date", "invoice_date", "Invoice date is not a supported ISO or day-first date", "error"))
    if invoice.currency and len(invoice.currency) != 3:
        findings.append(_finding("invalid_currency", "currency", "Currency must be a three-letter ISO-like code", "error"))
    for field in ("subtotal", "tax", "total"):
        value = getattr(invoice, field)
        if value is not None and value < 0:
            findings.append(_finding("negative_numeric", field, f"{field} cannot be negative", "error"))
    if invoice.subtotal is not None and invoice.tax is not None and invoice.total is not None and abs(invoice.subtotal + invoice.tax - invoice.total) > 0.02:
        findings.append(_finding("amount_inconsistency", "total", "Subtotal plus tax does not equal total", "error", {"subtotal": invoice.subtotal, "tax": invoice.tax, "total": invoice.total}))
    line_total = 0.0
    for index, line in enumerate(invoice.line_items, 1):
        if line.amount is not None:
            line_total += line.amount
        if line.quantity is not None and line.unit_price is not None and line.amount is not None and abs(line.quantity * line.unit_price - line.amount) > 0.02:
            findings.append(_finding("line_item_inconsistency", f"line_items[{index}]", "Quantity × unit price does not equal amount", "error"))
        if line.currency and invoice.currency and line.currency != invoice.currency:
            findings.append(_finding("currency_mismatch", f"line_items[{index}].currency", "Line-item currency differs from invoice currency", "error"))
    if invoice.subtotal is not None and invoice.line_items and abs(line_total - invoice.subtotal) > 0.02:
        findings.append(_finding("line_item_total_mismatch", "subtotal", "Line-item amounts do not equal subtotal", "error", {"line_total": line_total, "subtotal": invoice.subtotal}))
    if invoice.invoice_number and duplicate_lookup and duplicate_lookup(invoice.invoice_number, invoice.supplier_name):
        findings.append(_finding("duplicate_invoice", "invoice_number", "Invoice number already exists for this tenant and supplier", "warning"))
    for uncertainty in invoice.uncertainty:
        findings.append(_finding("extraction_uncertainty", None, uncertainty, "warning"))
    has_error = any(item.severity in {"error", "critical"} for item in findings)
    return ValidationSummary(valid=not has_error, manual_review=bool(findings), findings=findings)
