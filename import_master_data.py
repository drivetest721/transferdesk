
import json
from pathlib import Path
from sqlalchemy import (
    create_engine, MetaData, Table,
    select, func, text
)
from backend.app.settings import database_url
from cryptography.fernet import Fernet

TABLES = ["customers", "companies", "bank_accounts"]

EXPECTED = {
    "customers": 2,
    "companies": 5,
    "bank_accounts": 47
}

folder = Path.home() / "transferdesk-migration"

data = json.loads(
    (folder / "master_data.json").read_text(encoding="utf-8")
)

bank_key = (
    folder / "master_bank_key.txt"
).read_text().strip()

cipher = Fernet(bank_key.encode())

for name in TABLES:
    if len(data[name]) != EXPECTED[name]:
        raise RuntimeError(f"Unexpected record count: {name}")

for row in data["bank_accounts"]:
    encrypted = row.get("account_number_encrypted")
    if encrypted:
        cipher.decrypt(encrypted.encode())

print("Bank encryption verified")

engine = create_engine(database_url())

if engine.url.database != "qbo_transfer_desk":
    raise RuntimeError("Incorrect destination database")

metadata = MetaData()

tables = {
    name: Table(name, metadata, autoload_with=engine)
    for name in TABLES
}

with engine.begin() as conn:

    storage = dict(conn.execute(text(
        "SELECT TABLE_NAME, ENGINE "
        "FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE()"
    )).all())

    for name in TABLES:
        if storage.get(name, "").lower() != "innodb":
            raise RuntimeError(f"Non-transactional table: {name}")

        table = tables[name]

        count = conn.execute(
            select(func.count()).select_from(table)
        ).scalar_one()

        if count != 0:
            raise RuntimeError(
                f"Import cancelled: {name} already has records"
            )

        columns = set(table.columns.keys())

        for row in data[name]:
            if set(row.keys()) != columns:
                raise RuntimeError(f"Column mismatch: {name}")

    print("Destination validation passed")

    for name in TABLES:
        conn.execute(tables[name].insert(), data[name])
        print(f"Inserted {len(data[name])} records: {name}")

    for name in TABLES:
        count = conn.execute(
            select(func.count()).select_from(tables[name])
        ).scalar_one()

        if count != EXPECTED[name]:
            raise RuntimeError(f"Validation failed: {name}")

print("SUCCESS: All 54 master records imported")
