import builtins
import importlib.util
from pathlib import Path
from sqlalchemy import create_engine,text

def launcher():
    path=Path(__file__).resolve().parents[2]/'setup.py'
    spec=importlib.util.spec_from_file_location('transfer_desk_setup',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def test_release_marker_accepts_short_and_full_versions(tmp_path,monkeypatch):
    setup=launcher();monkeypatch.setattr(setup,'ROOT',tmp_path)
    for marker,expected in [('1','1.0.0'),('1.2','1.2.0'),('1.2.3','1.2.3')]:
        (tmp_path/'VERSION').write_text(marker,encoding='utf-8')
        assert setup.release_version()==marker


def test_setup_preserves_existing_env_and_keys(tmp_path,monkeypatch):
    setup=launcher();monkeypatch.setattr(setup,'ROOT',tmp_path)
    folder=tmp_path/'backend';folder.mkdir();env=folder/'.env'
    content="MYSQL_USER='already-configured'\nMYSQL_PASSWORD='sensitive # literal'\nQBO_BANK_DATA_KEY='existing-key'\nQBO_OAUTH_DATA_KEY='other-key'\n"
    env.write_text(content,encoding='utf-8')
    monkeypatch.setenv('MYSQL_USER','already-configured');monkeypatch.setenv('QBO_FRONTEND_ORIGINS','https://existing.example.test')
    monkeypatch.setattr(builtins,'input',lambda _:(_ for _ in ()).throw(AssertionError('Unexpected setup prompt')))
    monkeypatch.setattr(setup,'lan_addresses',lambda:['192.168.1.42'])
    setup.configure_env(8012)
    result=env.read_text(encoding='utf-8');assert content in result
    assert 'http://127.0.0.1:8012' in result and 'https://existing.example.test' in result
    assert 'http://192.168.1.42:5185' in result
    assert 'http://192.168.1.42:8012' in result


def test_first_manager_setup_is_idempotent_and_never_seeds_transactions(tmp_path,monkeypatch):
    setup=launcher();monkeypatch.setattr(setup,'ROOT',tmp_path)
    from backend.app import settings
    url='sqlite+pysqlite:///'+str(tmp_path/'accounts.sqlite3')
    monkeypatch.setattr(settings,'database_url',lambda:url)
    answers=iter(['first-owner','First Owner']);monkeypatch.setattr(builtins,'input',lambda _:next(answers))
    monkeypatch.setattr(setup.getpass,'getpass',lambda _:'First-owner-private-password-123')
    setup.first_user()
    monkeypatch.setattr(builtins,'input',lambda _:(_ for _ in ()).throw(AssertionError('Existing user must be preserved')))
    setup.first_user()
    with create_engine(url).connect() as db:
        assert db.execute(text('SELECT COUNT(*) FROM users')).scalar_one()==1
        assert db.execute(text('SELECT COUNT(*) FROM imports')).scalar_one()==0
        assert db.execute(text('SELECT COUNT(*) FROM runs')).scalar_one()==0
    monkeypatch.setattr(setup.getpass,'getpass',lambda _:'Recovered-owner-private-password-123')
    setup.recover_password('first-owner')
    from backend.app.auth import verify_password
    with create_engine(url).connect() as db:
        row=db.execute(text('SELECT password_hash,role,status FROM users')).mappings().one()
        assert verify_password('Recovered-owner-private-password-123',row['password_hash'])
        assert row['role']=='manager' and row['status']=='active'
        assert db.execute(text("SELECT COUNT(*) FROM audit_events WHERE action='user.password_recovered'")).scalar_one()==1
