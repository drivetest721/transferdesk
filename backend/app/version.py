"""Application release version; independent of database migration revisions."""
from pathlib import Path

_marker=(Path(__file__).resolve().parents[2]/'VERSION').read_text(encoding='utf-8').strip()
APP_VERSION=_marker
