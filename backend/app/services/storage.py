import hashlib
import re
import shutil
import subprocess
import unicodedata
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import Settings

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"}
MAGIC = {
    ".pdf": (b"%PDF-",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".tif": (b"II*\x00", b"MM\x00*"),
    ".tiff": (b"II*\x00", b"MM\x00*"),
    ".xlsx": (b"PK\x03\x04",),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
}


class UploadRejected(ValueError):
    pass


def secure_filename(filename: str) -> str:
    normalized = unicodedata.normalize("NFKC", filename or "upload.bin")
    name = Path(normalized.replace("\\", "/")).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")[:180]
    if not name or name in {".", ".."}:
        raise UploadRejected("filename is empty after security normalization")
    return name


def validate_magic(extension: str, initial: bytes) -> None:
    if extension in {".csv"}:
        if b"\x00" in initial:
            raise UploadRejected("CSV contains binary data")
        return
    if extension in MAGIC and not any(initial.startswith(signature) for signature in MAGIC[extension]):
        raise UploadRejected(f"content signature does not match {extension}")


class MalwareScanner:
    def __init__(self, settings: Settings):
        self.mode = settings.malware_scanner

    def scan(self, path: Path) -> None:
        if self.mode == "disabled":
            return
        scanner = shutil.which("clamdscan") or shutil.which("clamscan")
        if not scanner:
            raise UploadRejected("malware scanner is configured but no ClamAV binary is available")
        result = subprocess.run([scanner, "--no-summary", str(path)], capture_output=True, timeout=120, check=False)
        if result.returncode != 0:
            raise UploadRejected("upload rejected by malware scanner")


class LocalObjectStorage:
    def __init__(self, settings: Settings):
        self.root = Path(settings.storage_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_size = settings.max_upload_bytes
        self.scanner = MalwareScanner(settings)

    def save(self, upload: UploadFile) -> tuple[str, str, int, str]:
        original = secure_filename(upload.filename or "upload.bin")
        extension = Path(original).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise UploadRejected(f"unsupported file type: {extension or 'none'}")
        object_name = f"{uuid.uuid4().hex}{extension}"
        destination = self.root / object_name
        digest = hashlib.sha256()
        size = 0
        first = b""
        try:
            with destination.open("wb") as output:
                while chunk := upload.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > self.max_size:
                        raise UploadRejected(f"file exceeds {self.max_size} byte upload limit")
                    if not first:
                        first = chunk[:32]
                    digest.update(chunk)
                    output.write(chunk)
            validate_magic(extension, first)
            self.scanner.scan(destination)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return original, object_name, size, digest.hexdigest()

    def path(self, object_name: str) -> Path:
        candidate = (self.root / object_name).resolve()
        if self.root not in candidate.parents:
            raise UploadRejected("invalid object path")
        return candidate
