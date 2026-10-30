"""Manage an isolated project MySQL instance; never changes the installed MySQL80 service."""
from pathlib import Path
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/'backend/data/local-mysql'
SERVER=Path(os.environ.get('QBO_MYSQL_SERVER',r'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe'))
PORT=3307


def connection(config,user='root',database=None):
    import pymysql
    return pymysql.connect(host='127.0.0.1',port=PORT,user=user,
        password=config['root_password'] if user=='root' else config['app_password'],database=database,connect_timeout=2)


def start():
    if not SERVER.is_file():raise RuntimeError('Set QBO_MYSQL_SERVER to your installed mysqld.exe path')
    FOLDER.mkdir(parents=True,exist_ok=True)
    settings=FOLDER/'credentials.json'
    if settings.exists():config=json.loads(settings.read_text())
    else:
        config={'root_password':secrets.token_hex(24),'app_password':secrets.token_hex(24)}
        settings.write_text(json.dumps(config),encoding='utf-8')
    try:
        with connection(config) as db:db.ping()
        print('Project MySQL is already running on port 3307.');return
    except Exception:pass
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',PORT))==0:raise RuntimeError('Port 3307 is occupied by a different service; nothing was changed')
    data=FOLDER/'data';data.mkdir(exist_ok=True)
    ini=FOLDER/'my.ini'
    ini.write_text('[mysqld]\n'+f'basedir={SERVER.parent.parent.as_posix()}\ndatadir={data.as_posix()}\nport={PORT}\nbind-address=127.0.0.1\nmysqlx=0\n'+
        f'log-error={(FOLDER/"server.log").as_posix()}\ncharacter-set-server=utf8mb4\ncollation-server=utf8mb4_unicode_ci\nmax_allowed_packet=128M\ninnodb_buffer_pool_size=128M\n',encoding='utf-8')
    flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    if not (data/'mysql').exists():
        with (FOLDER/'initialization.log').open('ab') as log:
            process=subprocess.run([str(SERVER),f'--defaults-file={ini}','--initialize-insecure'],stdout=log,stderr=log,creationflags=flags)
        if process.returncode:raise RuntimeError('Project MySQL initialization failed; inspect the local initialization log')
    bootstrap=FOLDER/'bootstrap.sql'
    bootstrap.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{config['root_password']}';\n"+
        "CREATE DATABASE IF NOT EXISTS qbo_transfer_desk CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"+
        "CREATE DATABASE IF NOT EXISTS qbo_transfer_desk_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"+
        f"CREATE USER IF NOT EXISTS 'qbo_app'@'127.0.0.1' IDENTIFIED BY '{config['app_password']}';\n"+
        "GRANT ALL PRIVILEGES ON qbo_transfer_desk.* TO 'qbo_app'@'127.0.0.1';\n"+
        "GRANT ALL PRIVILEGES ON qbo_transfer_desk_test.* TO 'qbo_app'@'127.0.0.1';\n",encoding='utf-8')
    with (FOLDER/'startup.log').open('ab') as log:
        process=subprocess.Popen([str(SERVER),f'--defaults-file={ini}',f'--init-file={bootstrap}'],stdout=log,stderr=log,creationflags=flags)
    (FOLDER/'process.pid').write_text(str(process.pid))
    for _ in range(120):
        if process.poll() is not None:raise RuntimeError('Project MySQL stopped during startup; inspect its local server log')
        try:
            with connection(config) as db:db.ping()
            break
        except Exception:time.sleep(.5)
    else:raise RuntimeError('Project MySQL did not become ready within 60 seconds')
    bootstrap.unlink(missing_ok=True)
    env=ROOT/'backend/.env'
    if not env.exists():env.write_text(f"QBO_DATABASE_URL=mysql+pymysql://qbo_app:{quote(config['app_password'])}@127.0.0.1:{PORT}/qbo_transfer_desk?charset=utf8mb4\n",encoding='utf-8')
    print('Project MySQL is ready on 127.0.0.1:3307. Existing MySQL80 was not changed.')


def stop():
    config=json.loads((FOLDER/'credentials.json').read_text())
    db=connection(config)
    try:
        with db.cursor() as cursor:cursor.execute('SHUTDOWN')
    finally:db.close()
    print('Project MySQL stopped. Existing MySQL80 was not changed.')


if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ('start','stop'):raise SystemExit('Use: python -m backend.local_mysql start|stop')
    (start if sys.argv[1]=='start' else stop)()
