from sqlalchemy.engine import make_url
from backend.app.settings import database_url


def test_separate_mysql_credentials_preserve_special_characters(monkeypatch):
    monkeypatch.setenv('MYSQL_USER','test_user')
    monkeypatch.setenv('MYSQL_PASSWORD','test@password:# /%')
    monkeypatch.setenv('MYSQL_HOST','127.0.0.1')
    monkeypatch.setenv('MYSQL_PORT','3306')
    monkeypatch.setenv('MYSQL_DATABASE','qbo_transfer_desk')
    parsed=make_url(database_url())
    assert parsed.username=='test_user' and parsed.password=='test@password:# /%'
    assert parsed.port==3306 and parsed.database=='qbo_transfer_desk'


def test_blank_username_keeps_existing_connection(monkeypatch):
    monkeypatch.setenv('MYSQL_USER','')
    monkeypatch.setenv('QBO_DATABASE_URL','mysql+pymysql://existing@127.0.0.1:3307/existing_db')
    assert make_url(database_url()).database=='existing_db'
