import csv
import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from app.core.config import Settings

from .base import DocumentProcessingError, ProcessingArtifact


def command(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, capture_output=True, check=False, timeout=timeout)
    except FileNotFoundError as exc:
        raise DocumentProcessingError(f"required processing tool is unavailable: {args[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise DocumentProcessingError(f"processing timed out: {args[0]}", retryable=True) from exc


class DocumentProcessor:
    def __init__(self, settings: Settings):
        self.settings = settings

    def process(self, path: Path, extension: str) -> ProcessingArtifact:
        if extension == ".pdf":
            return self.pdf(path)
        if extension in {".jpg", ".jpeg", ".png", ".tif", ".tiff"}:
            return self.image(path)
        if extension == ".csv":
            return self.csv(path)
        if extension == ".xlsx":
            return self.xlsx(path)
        if extension == ".xls":
            return self.xls(path)
        raise DocumentProcessingError(f"unsupported extension: {extension}")

    def pdf(self, path: Path) -> ProcessingArtifact:
        result = command(["pdftotext", "-layout", str(path), "-"], self.settings.max_request_seconds)
        text = result.stdout.decode("utf-8", "replace").strip()
        if result.returncode == 0 and text:
            pages = self.pdf_pages(path)
            return ProcessingArtifact(text=text, pages=pages)
        pages = self.pdf_pages(path)
        if pages > self.settings.max_pdf_pages:
            raise DocumentProcessingError(f"PDF contains {pages} pages; limit is {self.settings.max_pdf_pages}")
        if not shutil.which("pdftoppm") or not shutil.which("tesseract"):
            raise DocumentProcessingError("PDF has no digital text and OCR tools are unavailable")
        parts: list[str] = []
        warnings = ["OCR used for scanned PDF"]
        with tempfile.TemporaryDirectory(prefix="dis-pdf-") as temp:
            for page in range(1, pages + 1):
                prefix = str(Path(temp) / f"page-{page:05d}")
                raster = command(["pdftoppm", "-f", str(page), "-l", str(page), "-singlefile", "-r", "180", "-png", str(path), prefix], 180)
                image = Path(prefix + ".png")
                if raster.returncode != 0 or not image.exists():
                    warnings.append(f"could not rasterize page {page}")
                    continue
                ocr = command(["tesseract", str(image), "stdout", "--psm", "6"], 180)
                page_text = ocr.stdout.decode("utf-8", "replace").strip()
                if page_text:
                    parts.append(f"[Page {page}]\n{page_text}")
                else:
                    warnings.append(f"OCR returned no text for page {page}")
        return ProcessingArtifact(text="\n\n".join(parts), warnings=warnings, pages=pages)

    def pdf_pages(self, path: Path) -> int:
        if not shutil.which("pdfinfo"):
            return 1
        result = command(["pdfinfo", str(path)], 60)
        match = re.search(r"^Pages:\s*(\d+)", result.stdout.decode("utf-8", "replace"), re.M)
        if result.returncode != 0 or not match:
            raise DocumentProcessingError("corrupt or unreadable PDF")
        pages = int(match.group(1))
        if pages > self.settings.max_pdf_pages:
            raise DocumentProcessingError(f"PDF contains {pages} pages; limit is {self.settings.max_pdf_pages}")
        return pages

    def image(self, path: Path) -> ProcessingArtifact:
        if not shutil.which("tesseract"):
            raise DocumentProcessingError("Tesseract is required for image OCR")
        result = command(["tesseract", str(path), "stdout", "--psm", "6"], 300)
        if result.returncode != 0:
            raise DocumentProcessingError("image OCR failed: " + result.stderr.decode("utf-8", "replace")[-300:])
        return ProcessingArtifact(result.stdout.decode("utf-8", "replace").strip(), warnings=["OCR used for image"])

    def csv(self, path: Path) -> ProcessingArtifact:
        try:
            raw = path.read_text(encoding="utf-8-sig", errors="replace")
            try:
                dialect = csv.Sniffer().sniff(raw[:4096])
            except csv.Error:
                dialect = csv.excel
            records = list(csv.DictReader(io.StringIO(raw), dialect=dialect))
        except OSError as exc:
            raise DocumentProcessingError(f"CSV read failed: {exc}") from exc
        rows = [{str(key).strip().lower().replace(" ", "_"): value.strip() if isinstance(value, str) else value for key, value in row.items() if key} for row in records]
        text = "\n".join(" | ".join(f"{key}: {value}" for key, value in row.items() if value not in (None, "")) for row in rows)
        return ProcessingArtifact(text=text, rows=rows, warnings=["CSV contains no data rows"] if not rows else [])

    def xlsx(self, path: Path) -> ProcessingArtifact:
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
        try:
            with zipfile.ZipFile(path) as archive:
                shared: list[str] = []

                def text_nodes(node: ET.Element) -> str:
                    return "".join(child.text or "" for child in node.iter() if child.tag == "t" or child.tag.endswith("}t"))

                if "xl/sharedStrings.xml" in archive.namelist():
                    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                    shared = [text_nodes(item) for item in root.findall("m:si", ns)]
                workbook: Any = ET.fromstring(archive.read("xl/workbook.xml"))
                rels: Any = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
                targets: dict[str, str] = {item.attrib["Id"]: item.attrib["Target"] for item in rels}
                rows: list[dict[str, object]] = []
                sheet_count = 0
                for sheet in workbook.findall("m:sheets/m:sheet", ns):
                    sheet_count += 1
                    if sheet_count > self.settings.max_sheets:
                        raise DocumentProcessingError(f"workbook contains more than {self.settings.max_sheets} sheets")
                    relationship_id = sheet.attrib.get(f"{{{ns['r']}}}id")
                    target = targets.get(relationship_id, "") if relationship_id else ""
                    target = target.lstrip("/")
                    target = target if target.startswith("xl/") else "xl/" + target
                    sheet_root: Any = ET.fromstring(archive.read(target))
                    grid: list[list[str]] = []
                    for row in sheet_root.findall("m:sheetData/m:row", ns):
                        values: list[str] = []
                        for cell in row.findall("m:c", ns):
                            value_node = cell.find("m:v", ns)
                            value = value_node.text or "" if value_node is not None else ""
                            if cell.attrib.get("t") == "s" and value.isdigit() and int(value) < len(shared):
                                value = shared[int(value)]
                            if cell.attrib.get("t") == "inlineStr":
                                value = text_nodes(cell)
                            match = re.match(r"([A-Z]+)", cell.attrib.get("r", ""))
                            index = 0
                            if match:
                                for letter in match.group(1):
                                    index = index * 26 + ord(letter) - 64
                                index -= 1
                            while len(values) <= index:
                                values.append("")
                            values[index] = value
                        grid.append(values)
                    if grid:
                        headers = [re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_") or f"column_{i + 1}" for i, value in enumerate(grid[0])]
                        for values in grid[1:]:
                            row_data: dict[str, object] = {headers[i]: values[i] if i < len(values) else "" for i in range(len(headers))}
                            row_data["sheet"] = sheet.attrib.get("name", "Sheet")
                            rows.append(row_data)
        except (OSError, KeyError, ET.ParseError, zipfile.BadZipFile) as exc:
            raise DocumentProcessingError(f"corrupt or unreadable XLSX: {exc}") from exc
        text = "\n".join(" | ".join(f"{key}: {value}" for key, value in row.items() if value not in (None, "")) for row in rows)
        return ProcessingArtifact(text=text, rows=rows, sheets=sheet_count, warnings=["workbook contains no data rows"] if not rows else [])

    def xls(self, path: Path) -> ProcessingArtifact:
        binary = shutil.which("libreoffice") or shutil.which("soffice")
        if not binary:
            raise DocumentProcessingError("legacy XLS requires LibreOffice")
        with tempfile.TemporaryDirectory(prefix="dis-xls-") as temp:
            output = Path(temp)
            result = command([binary, "-env:UserInstallation=file://" + str(output / "profile"), "--headless", "--convert-to", "xlsx", "--outdir", str(output), str(path)], 300)
            converted = output / (path.stem + ".xlsx")
            if result.returncode != 0 or not converted.exists():
                raise DocumentProcessingError("legacy XLS conversion failed", retryable=True)
            return self.xlsx(converted)
