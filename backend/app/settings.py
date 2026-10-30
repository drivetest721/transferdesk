from pathlib import Path
import os
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parents[2]
load_dotenv(ROOT/'backend/.env',override=False)


def database_url():
    user=os.environ.get('MYSQL_USER','').strip()
    if user:
        from sqlalchemy.engine import URL
        return URL.create('mysql+pymysql',username=user,password=os.environ.get('MYSQL_PASSWORD',''),
                          host=os.environ.get('MYSQL_HOST','127.0.0.1'),port=int(os.environ.get('MYSQL_PORT','3306')),
                          database=os.environ.get('MYSQL_DATABASE','qbo_transfer_desk'),
                          query={'charset':'utf8mb4'}).render_as_string(hide_password=False)
    return os.environ.get('QBO_DATABASE_URL')
