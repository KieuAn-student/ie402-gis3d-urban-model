# -*- coding: utf-8 -*-
import os
from dataclasses import dataclass
from typing import Optional


def _load_dotenv(env_path: str):
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class DBSettings:
    database_url: Optional[str]
    host: str
    port: int
    user: str
    password: str
    dbname: str
    sslmode: str


def get_db_settings() -> DBSettings:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _load_dotenv(os.path.join(root, ".env"))
    return DBSettings(
        database_url=os.getenv("DATABASE_URL") or None,
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", ""),
        dbname=os.getenv("PGDATABASE", "gis3d_db"),
        sslmode=os.getenv("PGSSLMODE", "prefer"),
    )
