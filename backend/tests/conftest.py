"""Unit/API tests use an explicit scanner double, never a production bypass."""
import pytest

@pytest.fixture(autouse=True)
def upload_scanner_double(monkeypatch):
    monkeypatch.setattr('backend.app.main.scan_uploaded_file',lambda path:{'status':'clean','scanner':'test double'})
