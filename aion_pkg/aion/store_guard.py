"""Fail-closed handling for an unreadable local store.

A broken store file (zero bytes after an interrupted write, a file that is not a
sqlite database, no write permission) used to crash every command at *import*
time with a raw sqlite3 traceback - even `aion doctor`, whose whole job is to
explain exactly this, could not start. AION never silently continues without its
store: opening it raises StoreUnavailable with one actionable fix-it message, so
authority checks and payments fail closed instead of degrading quietly.
"""

import sqlite3


class StoreUnavailable(RuntimeError):
    """The local store cannot be opened, read, or written."""


def describe(path, exc):
    """One-line, actionable remediation for any store failure."""
    return (
        f"local store unreadable at {path} ({exc}); fix: move or delete that "
        f"file so AION can recreate it (or point AION_DB_PATH somewhere "
        f"writable), then run: aion doctor"
    )


def open_store(path, ddl=(), timeout=30):
    """Open the store and ensure its schema, or raise StoreUnavailable.

    ``ddl`` is a sequence of CREATE TABLE IF NOT EXISTS statements applied on
    every open, which is what makes a fresh install self-healing.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - re-raised as a clear, fail-closed error
        raise StoreUnavailable(describe(path, exc)) from exc

    try:
        for statement in ddl:
            conn.execute(statement)
        conn.commit()
    except Exception as exc:  # noqa: BLE001 - corrupt/read-only store, fail closed
        conn.close()
        raise StoreUnavailable(describe(path, exc)) from exc
    return conn
