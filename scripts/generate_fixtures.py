#!/usr/bin/env python3
"""Generate deterministic PDF, image, and XLSX fixtures without third-party Python modules."""
import html
from pathlib import Path
import shutil
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[1] / "fixtures"


def make_pdf(path: Path) -> None:
    stream = b"BT /F1 18 Tf 72 720 Td (Invoice Number: INV-PDF-1) Tj 0 -30 Td (Invoice Date: 2026-01-15) Tj 0 -30 Td (Supplier: Acme Ltd) Tj 0 -30 Td (Total: USD 120.00) Tj ET"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output)); output.extend(f"{index} 0 obj\n".encode()); output.extend(obj); output.extend(b"\nendobj\n")
    xref = len(output); output.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]: output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(output)


def make_ppm(path: Path) -> None:
    width, height = 900, 180
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            dark = (50 < y < 72 and 80 < x < 820) or (105 < y < 127 and 80 < x < 740)
            pixels.extend((20, 20, 20) if dark else (255, 255, 255))
    path.write_bytes(f"P6\n{width} {height}\n255\n".encode() + pixels)


def make_xlsx(path: Path) -> None:
    workbook = b'''<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Invoices" sheetId="1" r:id="rId1"/><sheet name="Notes" sheetId="2" r:id="rId2"/></sheets></workbook>'''
    rels = b'''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>'''

    def sheet_xml(rows: list[list[str]]) -> bytes:
        cells = []
        for row_number, row in enumerate(rows, 1):
            cells.append(f'<row r="{row_number}">' + "".join(
                f'<c r="{chr(65 + column)}{row_number}" t="inlineStr"><is><t>{html.escape(str(value))}</t></is></c>'
                for column, value in enumerate(row)) + "</row>")
        return ("<?xml version=\"1.0\"?><worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"><sheetData>" + "".join(cells) + "</sheetData></worksheet>").encode()

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml([
            ["Invoice Number", "Invoice Date", "Supplier", "Customer", "Currency", "Description", "Quantity", "Unit Price", "Amount", "Subtotal", "Tax", "Total"],
            ["INV-XL-1", "2026-01-15", "Acme Office Supplies", "Northwind Labs", "USD", "Consulting", "1", "100", "100", "100", "20", "120"],
        ]))
        archive.writestr("xl/worksheets/sheet2.xml", sheet_xml([["Note"], ["Second sheet proves multi-sheet parsing"]]))


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    make_pdf(ROOT / "sample_invoice.pdf")
    make_xlsx(ROOT / "sample_invoice.xlsx")
    (ROOT / "corrupt.xlsx").write_bytes(b"not a valid XLSX archive")
    ppm = ROOT / "sample_invoice.ppm"
    make_ppm(ppm)
    if shutil.which("convert"):
        subprocess.run(["convert", "-size", "1200x220", "xc:white", "-font", "Adwaita-Mono", "-fill", "black", "-pointsize", "28",
                        "-draw", "text 40,70 'Invoice Number: INV-IMG-1' text 40,130 'Total: USD 120.00'",
                        str(ROOT / "sample_invoice.png")], check=False)
        print("generated sample_invoice.pdf, sample_invoice.png, sample_invoice.xlsx, and corrupt.xlsx")
    else:
        print("generated sample_invoice.pdf, sample_invoice.ppm, sample_invoice.xlsx, and corrupt.xlsx")
