"""Transfer Desk local setup/launcher. Run: py setup.py --help. No data seeding."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT=Path(__file__).resolve().parent
ENV_PYTHON=ROOT/('.venv/Scripts/python.exe' if os.name=='nt' else '.venv/bin/python')
STATE=ROOT/'backend/data/setup'


def release_version():
    version=(ROOT/'VERSION').read_text(encoding='utf-8').strip()
    if not re.fullmatch(r'\d+(?:\.\d+){0,2}',version):raise RuntimeError('VERSION must use major.minor.patch format (major and major.minor are also accepted).')
    return version


def run(command,**kwargs):
    kwargs.setdefault('cwd',ROOT)
    subprocess.run([str(value) for value in command],check=True,**kwargs)


def prerequisites():
    if sys.version_info<(3,11):raise RuntimeError('Install Python 3.11 or later, then run setup again.')
    node=shutil.which('node');npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
    if not node or not npm:raise RuntimeError('Install Node.js 22.12+ (or a supported newer LTS), reopen CMD and try again.')
    version=subprocess.check_output([node,'--version'],text=True).strip().lstrip('v').split('.')
    if tuple(map(int,version[:2]))<(22,12):raise RuntimeError('Use Node.js 22.12 or later.')
    return npm


def environment():
    if not ENV_PYTHON.is_file():
        print('Creating the Python virtual environment...');run([sys.executable,'-m','venv',ROOT/'.venv'])
    if Path(sys.executable).resolve()!=ENV_PYTHON.resolve():
        result=subprocess.call([str(ENV_PYTHON),str(Path(__file__).resolve()),*sys.argv[1:]],cwd=ROOT)
        raise SystemExit(result)


def configure_env(port):
    from dotenv import load_dotenv,set_key
    path=ROOT/'backend/.env'
    if not path.exists():shutil.copyfile(ROOT/'backend/.env.example',path)
    load_dotenv(path,override=False)
    if not os.environ.get('MYSQL_USER','').strip() and not os.environ.get('QBO_DATABASE_URL','').strip():
        print('Enter access to your installed, running MySQL server. Password input is hidden.')
        for key,prompt,default in [('MYSQL_HOST','MySQL host','127.0.0.1'),('MYSQL_PORT','MySQL port','3306'),('MYSQL_DATABASE','Database to create/use','qbo_transfer_desk'),('MYSQL_USER','MySQL username','root')]:
            value=input(f'{prompt} [{default}]: ').strip() or default
            if key=='MYSQL_DATABASE' and not re.fullmatch('[A-Za-z0-9_]+',value):raise RuntimeError('Database name must contain only letters, numbers and underscores.')
            set_key(str(path),key,value,quote_mode='always');os.environ[key]=value
        password=getpass.getpass('MySQL password: ')
        set_key(str(path),'MYSQL_PASSWORD',password,quote_mode='always');os.environ['MYSQL_PASSWORD']=password
    # Preserve other explicitly configured origins, keys, SMTP and QBO settings.
    values=set(filter(None,os.environ.get('QBO_FRONTEND_ORIGINS','').split(',')))
    values.update(f'http://{host}:{web_port}' for host in ['127.0.0.1','localhost',*lan_addresses()] for web_port in [port,5185])
    value=','.join(sorted(values));set_key(str(path),'QBO_FRONTEND_ORIGINS',value);os.environ['QBO_FRONTEND_ORIGINS']=value
    return path


def prepare_database(env_file):
    from sqlalchemy import create_engine,text,inspect
    from sqlalchemy.engine import make_url
    from alembic import command
    from alembic.config import Config
    from dotenv import set_key
    from cryptography.fernet import Fernet
    from backend.app.settings import database_url
    url=make_url(database_url())
    if url.drivername!='mysql+pymysql' or not re.fullmatch('[A-Za-z0-9_]+',url.database or ''):raise RuntimeError('Configure a mysql+pymysql database with a safe database name.')
    server=create_engine(url._replace(database=None),connect_args={'connect_timeout':5})
    try:
        with server.begin() as db:db.execute(text(f'CREATE DATABASE IF NOT EXISTS `{url.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci'))
    finally:server.dispose()
    engine=create_engine(url)
    try:
        existing=set(inspect(engine).get_table_names())
        for key,table,column in [('QBO_BANK_DATA_KEY','bank_accounts','account_number_encrypted'),('QBO_OAUTH_DATA_KEY','qbo_connections','tokens_encrypted')]:
            if os.environ.get(key,'').strip():continue
            if table in existing:
                with engine.connect() as db:
                    if db.execute(text(f'SELECT COUNT(*) FROM {table} WHERE {column} IS NOT NULL')).scalar_one():
                        raise RuntimeError(f'Restore the original {key} from your secure backup; existing encrypted records were found. No replacement key was generated.')
            value=Fernet.generate_key().decode();set_key(str(env_file),key,value);os.environ[key]=value
        config=Config(str(ROOT/'backend/alembic.ini'));config.attributes['database_url']=url.render_as_string(hide_password=False)
        command.upgrade(config,'head')
    finally:engine.dispose()
    print('MySQL database and schema are ready. Existing records were preserved.')


def first_user():
    from backend.app.settings import database_url
    from backend.app.storage import Storage
    from backend.app.auth import create_user
    from sqlalchemy import text
    storage=Storage(ROOT/'backend/data/service',database_url());storage.initialize()
    try:
        with storage.connection() as db:count=db.sa.execute(text('SELECT COUNT(*) FROM users')).scalar_one()
        if count:print('Existing sign-ins preserved. No sample users or transactions were added.');return
        print('Create your first Manager account. This is your application login, not a MySQL account.')
        username=input('Username (letters, numbers, . _ @ -): ').strip()
        name=input('Your display name: ').strip()
        if not re.fullmatch('[A-Za-z0-9_.@-]{3,80}',username) or not name:raise RuntimeError('Enter a valid username and a display name.')
        password=getpass.getpass('Password (12â€“200 characters): ')
        if not 12<=len(password)<=200 or password!=getpass.getpass('Confirm password: '):raise RuntimeError('Passwords must match and contain 12â€“200 characters. Run setup again to retry.')
        create_user(storage,username,name,password,role='manager');print('Manager account created.')
    finally:storage.engine.dispose()


def build_frontend(npm):
    lock=ROOT/'frontend/package-lock.json';STATE.mkdir(parents=True,exist_ok=True)
    fingerprint=hashlib.sha256(lock.read_bytes()+(ROOT/'frontend/package.json').read_bytes()).hexdigest();marker=STATE/'frontend-lock.sha256'
    env={**os.environ,'npm_config_cache':str(ROOT/'.npm-cache'),'VITE_API_BASE_URL':''}
    if not (ROOT/'frontend/node_modules').is_dir() or not marker.exists() or marker.read_text()!=fingerprint:
        run([npm,'ci','--no-audit','--no-fund'],cwd=ROOT/'frontend',env=env)
        marker.write_text(fingerprint)
    subprocess.run([npm,'run','build'],cwd=ROOT/'frontend',env=env,check=True)


def health(port):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health',timeout=2) as response:return json.load(response)
    except Exception:return None


def check(port):
    from backend.app.settings import database_url
    from sqlalchemy import create_engine,text
    if not database_url():raise RuntimeError('No database is configured. Run py setup.py first.')
    engine=create_engine(database_url(),connect_args={'connect_timeout':5})
    try:
        with engine.connect() as db:
            db.execute(text('SELECT 1'));revision=db.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
    finally:engine.dispose()
    print('Application version:',release_version())
    print('Database reachable. Schema:',revision)
    print('Frontend build:', 'ready' if (ROOT/'frontend/dist/index.html').is_file() else 'missing; run setup')
    state=health(port);ready=state and state.get('application')=='transfer_desk' and state.get('frontend_origin_ready') and 'user_lifecycle_v1' in state.get('features',[])
    print('Application:', 'ready' if ready else 'not running or restart/configuration update required')


def lan_addresses():
    """Private IPv4 addresses of this machine, for printing LAN URLs."""
    import ipaddress
    found=set()
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:
            probe.connect(('10.255.255.255',1));found.add(probe.getsockname()[0])  # UDP connect sends no packet.
    except OSError:pass
    try:found.update(a[4][0] for a in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET))
    except OSError:pass
    return sorted(a for a in found if ipaddress.ip_address(a).is_private and not ipaddress.ip_address(a).is_loopback)


def start(port,no_browser,lan=True):
    npm=prerequisites()
    host='0.0.0.0' if lan else '127.0.0.1'
    addresses=lan_addresses() if lan else []
    # OAuth's localhost callback must return to the same browser session.
    # Other LAN users can still open the printed private-IP frontend URL.
    browser_host='localhost'
    url=f'http://{browser_host}:5185'
    state=health(port)
    backend_running=bool(state and state.get('application')=='transfer_desk')
    if backend_running and ('user_lifecycle_v1' not in state.get('features',[]) or not state.get('frontend_origin_ready')):
        raise RuntimeError('An existing backend needs restarting to load configuration changes. Stop it in its own terminal, then run py setup.py --start.')
    ports=[5185] if backend_running else [port,5185]
    for service_port in ports:
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1',service_port))==0:
                raise RuntimeError(f'Port {service_port} is occupied. Stop that service in its own terminal, then retry.')
    STATE.mkdir(parents=True,exist_ok=True)
    processes=[]
    flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    with (STATE/'backend.log').open('ab') as backend_log,(STATE/'frontend.log').open('ab') as frontend_log:
        try:
            if not backend_running:
                processes.append(subprocess.Popen([str(ENV_PYTHON),'-m','uvicorn','backend.app.main:app','--host',host,'--port',str(port),
                    '--proxy-headers','--forwarded-allow-ips','127.0.0.1'],cwd=ROOT,stdout=backend_log,stderr=backend_log,creationflags=flags))
            else:
                print('Using the existing backend. For LAN access it must listen on 0.0.0.0.')
            # Same-origin API proxy keeps LAN browsers independent of localhost URLs.
            env={**os.environ,'VITE_API_BASE_URL':'/','QBO_DEV_API_TARGET':f'http://127.0.0.1:{port}'}
            processes.append(subprocess.Popen([npm,'run','dev','--','--host',host,'--port','5185','--strictPort'],cwd=ROOT/'frontend',env=env,stdout=frontend_log,stderr=frontend_log,creationflags=flags))
            for _ in range(120):
                if any(process.poll() is not None for process in processes):
                    raise RuntimeError('A service could not start. Check backend/data/setup/backend.log and frontend.log.')
                frontend_ready=False
                try:
                    with urllib.request.urlopen('http://127.0.0.1:5185',timeout=1) as response:frontend_ready=response.status==200
                except Exception:pass
                if health(port) and frontend_ready:break
                time.sleep(.5)
            else:raise RuntimeError('Services did not become ready. Check backend/data/setup logs.')
            print('Frontend:',url)
            print(f'Backend: http://{browser_host}:{port}')
            if lan:
                for address in addresses:print(f'LAN frontend: http://{address}:5185 (backend: http://{address}:{port})')
                print(f'Allow inbound TCP ports 5185 and {port} in Windows Firewall on your Private network if needed.')
            print('Keep this terminal open. Press Ctrl+C to stop services started by this launcher.')
            if not no_browser:webbrowser.open(url)
            while all(process.poll() is None for process in processes):time.sleep(.5)
            raise RuntimeError('A service stopped. Check backend/data/setup logs.')
        except KeyboardInterrupt:print('\nStopping services...')
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    if os.name=='nt':
                        subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False,creationflags=flags)
                    else:process.terminate()
                    try:process.wait(timeout=15)
                    except subprocess.TimeoutExpired:process.kill();process.wait()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version',action='version',version='Transfer Desk '+release_version())
    parser.add_argument('--setup-only',action='store_true',help='Prepare everything without starting the application')
    parser.add_argument('--start',action='store_true',help='Start a previously prepared app without reinstalling/building')
    parser.add_argument('--check',action='store_true',help='Check existing configuration without creating users or importing data')
    parser.add_argument('--reset-password',metavar='USERNAME',help='Local console recovery: securely replace one user password and revoke their sessions')
    parser.add_argument('--port',type=int,default=8012)
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--lan',action='store_true',default=True,help='Listen on all network interfaces so LAN machines can connect over plain HTTP (trusted networks only)')
    parser.add_argument('--local',dest='lan',action='store_false',help='Accept connections only from this computer')
    args=parser.parse_args()
    if not 1024<=args.port<=65535:raise RuntimeError('Use a port between 1024 and 65535.')
    if args.check and not ENV_PYTHON.exists():raise RuntimeError('Virtual environment missing. Run py setup.py first.')
    if args.start and (not (ROOT/'backend/.env').exists() or not (ROOT/'frontend/node_modules').is_dir()):raise RuntimeError('Setup is incomplete. Run py setup.py first.')
    environment()
    if args.check:check(args.port);return
    if args.reset_password:recover_password(args.reset_password);return
    if args.start:
        configure_env(args.port)
        start(args.port,args.no_browser,args.lan);return
    npm=prerequisites();run([ENV_PYTHON,'-m','pip','install','-r',ROOT/'backend/requirements.txt'])
    env_file=configure_env(args.port);prepare_database(env_file);first_user();build_frontend(npm)
    if not args.setup_only:start(args.port,args.no_browser,args.lan)


def recover_password(username):
    from backend.app.storage import Storage,now
    from backend.app.settings import database_url
    from backend.app.auth import hash_password
    from backend.app.database import users,sessions
    from backend.app.audit import event
    from sqlalchemy import select
    if not database_url():raise RuntimeError('Configure the application database before recovering a password.')
    storage=Storage(ROOT/'backend/data/service',database_url());storage.initialize()
    try:
        password=getpass.getpass('New password (12â€“200 characters): ')
        if not 12<=len(password)<=200 or password!=getpass.getpass('Confirm new password: '):raise RuntimeError('Passwords must match and contain 12â€“200 characters.')
        with storage.connection(immediate=True) as db:
            storage.lock_admin(db)
            row=db.sa.execute(select(users).where(users.c.username==username.strip().casefold()).with_for_update()).mappings().first()
            if not row or row['status']=='archived':raise RuntimeError('Active/paused user not found; archived users must be restored by a Manager.')
            db.sa.execute(users.update().where(users.c.id==row['id']).values(password_hash=hash_password(password),must_change_password=False,version=row['version']+1,updated=now()))
            db.sa.execute(sessions.update().where(sessions.c.user_id==row['id']).values(revoked=True))
            event(db,'user.password_recovered','user',row['id'],details={'method':'local_setup_console','all_sessions_revoked':True})
        print('Password replaced and sessions revoked. Account status and role were preserved.')
    finally:storage.engine.dispose()


if __name__=='__main__':
    try:main()
    except ModuleNotFoundError:print('Setup dependencies are missing. Run py setup.py to install them first.',file=sys.stderr);sys.exit(1)
    except subprocess.CalledProcessError:print('A setup command failed. Correct the error above, then rerun setup. Existing database records were not reset.',file=sys.stderr);sys.exit(1)
    except Exception as error:
        # Database exceptions can contain connection details; do not echo them.
        message=str(error) if type(error) in (RuntimeError,ValueError) else f'{type(error).__name__}: setup could not finish. Check MySQL availability, credentials and schema permissions.'
        print(message,file=sys.stderr);sys.exit(1)



