# Evaluation methodology and report

The repository evaluation is intentionally transparent rather than a production accuracy claim.

## Dataset

`fixtures/` contains deterministic hand-authored examples: one labeled CSV with two line items, one digital PDF, one OCR PNG, one multi-sheet XLSX, and one intentionally corrupt XLSX. Legacy XLS is supported by the processor and the production image includes LibreOffice; teams should add representative binary XLS files to the labeled set before launch. The fixture set is a smoke/evaluation set, not representative of thousands of invoices or global tax/currency formats.

## Method

Each available fixture is processed through the same provider/validation pipeline used by the local API. Exact-match field accuracy is measured for fields with labels in each fixture. Terminal success, failure, and manual-review rates are counted across the available fixtures. Runtime is wall-clock processing time in the evaluation container and is not a throughput or SLA benchmark.

## Reporting

Run:

```bash
python3 scripts/evaluate_production.py
```

The command prints JSON with environment, files, expected/observed fields, exact-match accuracy, terminal counts, manual-review count, and processing duration. Update this report with a larger labeled, stratified dataset before making any accuracy or capacity claim.
