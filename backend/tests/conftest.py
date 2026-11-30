"""Unit/API tests use an explicit scanner double, never a production bypass."""
import pytest

@pytest.fixture(autouse=True)
def isolated_customer_config(monkeypatch):
    # backend/.env is loaded into the test process; never let the operator's
    # private customer configuration reach disposable test databases.
    monkeypatch.setenv('QBO_CUSTOMER_CONFIG_FILE','off')
    monkeypatch.delenv('QBO_CUSTOMER_CREDENTIALS_FILE',raising=False)
    monkeypatch.delenv('QBO_PENDING_PASSIVE_ENABLED',raising=False)


@pytest.fixture(autouse=True)
def upload_scanner_double(monkeypatch):
    monkeypatch.setattr('backend.app.main.scan_uploaded_file',lambda path:{'status':'clean','scanner':'test double'})
