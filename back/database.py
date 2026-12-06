import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

load_dotenv()

URL = os.getenv("DATABASE_URL")
if not URL:
    raise RuntimeError("DATABASE_URL nije postavljen (proveri .env fajl)")

# Radi i sa PostgreSQL-om (lokalno) i sa MariaDB/MySQL-om (Loopia).
for staro, novo in (("postgres://", "postgresql+psycopg://"), ("postgresql://", "postgresql+psycopg://"),
                    ("mysql://", "mysql+pymysql://"), ("mariadb://", "mysql+pymysql://")):
    if URL.startswith(staro):
        URL = novo + URL[len(staro):]
        break

# Baza radi u UTC-u, pa su sva vremena ista bez obzira na server;
# API ih vraća sa oznakom +00:00, a browser ih sam prevodi u lokalno vreme.
if URL.startswith("mysql"):
    # pool_recycle: Loopia gasi neaktivne konekcije, pa ih obnavljamo pre toga
    engine = create_engine(URL, pool_pre_ping=True, pool_recycle=280,
                           connect_args={"charset": "utf8mb4", "init_command": "SET time_zone = '+00:00'"})
else:
    engine = create_engine(URL, pool_pre_ping=True, connect_args={"options": "-c timezone=UTC"})
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()