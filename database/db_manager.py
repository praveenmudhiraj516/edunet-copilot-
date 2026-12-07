import sqlite3
from contextlib import contextmanager
from typing import Any, Iterable, Optional
import config


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_transaction():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with open(config.SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    with db_transaction() as conn:
        conn.executescript(schema_sql)


def fetch_all(query: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    with db_transaction() as conn:
        rows = conn.execute(query, tuple(params)).fetchall()
        return [dict(r) for r in rows]


def fetch_one(query: str, params: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
    with db_transaction() as conn:
        row = conn.execute(query, tuple(params)).fetchone()
        return dict(row) if row else None


def execute_write(query: str, params: Iterable[Any] = ()) -> int:
    with db_transaction() as conn:
        cur = conn.execute(query, tuple(params))
        return cur.lastrowid
