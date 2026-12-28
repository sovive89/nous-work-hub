"""Each transaction sets the authenticated user locally; RLS is enforced in PostgreSQL."""
import os
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from fastapi import HTTPException

@contextmanager
def transaction(user):
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise HTTPException(503, "Database not configured")
    try:
        with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.transaction(), conn.cursor() as cur:
                cur.execute("SET LOCAL ROLE nous_app")
                cur.execute("SELECT set_config('nous.user_id', %s, true)", (str(user),))
                yield cur
    except psycopg.Error:
        raise HTTPException(503, "Database operation failed") from None

def query(user, sql, params=()):
    with transaction(user) as cur:
        cur.execute(sql, params)
        return cur.fetchall()
