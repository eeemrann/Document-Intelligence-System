import os
from pathlib import Path

TEST_ROOT = Path("/tmp/document-intelligence-production-tests")
TEST_ROOT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("APP_PROFILE", "local")
os.environ.setdefault("TASKS_MODE", "inline")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_ROOT / 'test.db'}")
os.environ.setdefault("STORAGE_DIR", str(TEST_ROOT / "uploads"))
os.environ.setdefault("AUTH_MODE", "local")
