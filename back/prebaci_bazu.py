# Jednokratno prebacivanje podataka: Render PostgreSQL → Loopia MariaDB.
#
# Pokretanje (iz foldera back/):
#   python prebaci_bazu.py
#
# Pita (skriveno, ništa se ne ispisuje na ekran):
#   1. External Database URL sa Rendera (bgmaraton-db → Connect → External)
#   2. lozinku korisnika render@b81563 na Loopii
# Pravi tabele na Loopii, kopira sve redove sa istim ID-jevima i proverava da se brojevi slažu.
# Ciljna baza mora biti prazna; sa --obrisi prvo isprazni tabele na Loopii.
import os
import sys
from getpass import getpass
from urllib.parse import quote

from sqlalchemy import create_engine, func, select, text

os.environ.setdefault("DATABASE_URL", "mysql://niko@localhost/niko")  # database.py traži adresu; ovde se ne koristi
import models  # samo definicije tabela

LOOPIA_HOST = "mysql525.loopia.se"
LOOPIA_BAZA = "bgmaratonforum_online"
LOOPIA_KORISNIK = "render@b81563"


def loopia_url(lozinka):
    # @ u korisničkom imenu i specijalni znakovi u lozinki moraju biti kodirani u URL-u
    return f"mysql+pymysql://{quote(LOOPIA_KORISNIK, safe='')}:{quote(lozinka, safe='')}@{LOOPIA_HOST}:3306/{LOOPIA_BAZA}"


def main():
    obrisi = "--obrisi" in sys.argv
    izvor_url = getpass("Render External Database URL (skriveno): ").strip()
    for staro in ("postgres://", "postgresql://"):
        if izvor_url.startswith(staro):
            izvor_url = "postgresql+psycopg://" + izvor_url[len(staro):]
    lozinka = getpass(f"Lozinka za {LOOPIA_KORISNIK} (skriveno): ")

    izvor = create_engine(izvor_url, connect_args={"options": "-c timezone=UTC"})
    cilj = create_engine(loopia_url(lozinka), connect_args={"charset": "utf8mb4", "init_command": "SET time_zone = '+00:00'"})

    with izvor.connect() as c:
        print("✓ Render baza:", c.execute(text("select version()")).scalar().split(",")[0])
    with cilj.connect() as c:
        print("✓ Loopia baza:", c.execute(text("select version()")).scalar())

    models.Base.metadata.create_all(cilj)
    tabele = models.Base.metadata.sorted_tables  # roditelji pre dece (users pre posts…)

    with izvor.connect() as src, cilj.begin() as dst:
        dst.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        if obrisi:
            for t in reversed(tabele):
                dst.execute(t.delete())
        for t in tabele:
            if dst.execute(select(func.count()).select_from(t)).scalar():
                sys.exit(f"✗ Tabela {t.name} na Loopii nije prazna. Pokreni ponovo sa --obrisi.")
            redovi = [dict(r._mapping) for r in src.execute(select(t).order_by(*t.primary_key.columns))]
            if redovi:
                dst.execute(t.insert(), redovi)
            print(f"  {t.name}: {len(redovi)}")
        dst.execute(text("SET FOREIGN_KEY_CHECKS = 1"))

    # provera: isti broj redova u svakoj tabeli
    with izvor.connect() as src, cilj.connect() as dst:
        lose = [t.name for t in tabele
                if src.execute(select(func.count()).select_from(t)).scalar()
                != dst.execute(select(func.count()).select_from(t)).scalar()]
    if lose:
        sys.exit(f"✗ Broj redova se ne slaže: {', '.join(lose)}")
    print("✓ Sve tabele prebačene, brojevi se slažu.")
    print("\nNa Renderu (servis bgmaraton-api → Environment) postavi DATABASE_URL na ovo.")
    print("Sadrži lozinku: kopiraj ga direktno, NE šalji screenshot i ne lepi ga u chat.\n")
    print(loopia_url(lozinka).replace("mysql+pymysql://", "mysql://", 1))


if __name__ == "__main__":
    from sqlalchemy.exc import OperationalError
    try:
        main()
    except OperationalError as e:
        poruka = str(e.orig) if e.orig else str(e).splitlines()[0]
        if "1045" in poruka:
            poruka += "\n  → Loopia odbija lozinku: proveri lozinku i da korisnik ima Host %."
        sys.exit(f"✗ Ne mogu da se povežem: {poruka}")
