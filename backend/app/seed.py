import csv
import hashlib
from pathlib import Path

from sqlalchemy import text

from app.db import engine

DATA = Path(__file__).resolve().parents[1] / "data"


def seed():
    results = []
    with engine.begin() as conn:
        for name, key in [("modalidades", "codigo"), ("municipios", "codigo_ibge")]:
            path = DATA / f"{name}.csv"
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            previous = conn.execute(
                text("SELECT checksum FROM seed_metadata WHERE nome=:nome"),
                {"nome": name},
            ).scalar()
            results.append(
                {
                    "nome": name,
                    "checksum": digest,
                    "alterado": previous != digest,
                    "anterior": previous,
                }
            )
            table = "municipios_ibge" if name == "municipios" else name
            for row in csv.DictReader(path.open()):
                row[key] = int(row[key])
                columns = list(row)
                conn.execute(
                    text(
                        f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join(':' + c for c in columns)}) ON CONFLICT ({key}) DO UPDATE SET "
                        + ",".join(f"{c}=EXCLUDED.{c}" for c in columns if c != key)
                    ),
                    row,
                )
            conn.execute(
                text(
                    "INSERT INTO seed_metadata(nome,versao,checksum) VALUES (:nome,:versao,:checksum) ON CONFLICT(nome) DO UPDATE SET versao=EXCLUDED.versao,checksum=EXCLUDED.checksum,aplicado_em=now()"
                ),
                {"nome": name, "versao": "2026-12-03", "checksum": digest},
            )
    return results


if __name__ == "__main__":
    import json

    print(json.dumps(seed()))
