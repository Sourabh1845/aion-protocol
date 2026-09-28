"""A broken local store must fail closed with a fix-it message, never a traceback.

Regression cover for the first-run breakage where a corrupt/unreadable aion.db
crashed every command at import time - including `aion doctor`, the one command
that exists to explain the problem.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from aion import cli
from aion.store_guard import StoreUnavailable, open_store


def _corrupt_store(tmp_path, monkeypatch):
    """Point AION_DB_PATH at a file that is not a sqlite database."""
    path = tmp_path / "aion.db"
    path.write_text("this is not a sqlite database", encoding="utf-8")
    monkeypatch.setenv("AION_DB_PATH", str(path))
    return path


def _env(tmp_path, name="store.db"):
    env = dict(os.environ)
    env["AION_HOME"] = str(tmp_path / "home")
    env["AION_DB_PATH"] = str(tmp_path / name)
    env["PYTHONIOENCODING"] = "utf-8"
    Path(env["AION_DB_PATH"]).write_text("garbage, not sqlite", encoding="utf-8")
    return env


def test_open_store_rejects_non_database(tmp_path, monkeypatch):
    path = _corrupt_store(tmp_path, monkeypatch)

    with pytest.raises(StoreUnavailable) as err:
        open_store(path, ("CREATE TABLE IF NOT EXISTS t (a TEXT)",))

    message = str(err.value)
    assert str(path) in message
    assert "move or delete" in message
    assert "aion doctor" in message


def test_authority_reads_fail_closed(tmp_path, monkeypatch):
    _corrupt_store(tmp_path, monkeypatch)
    from aion.storage import get_authority

    with pytest.raises(StoreUnavailable):
        get_authority("any-jti")


def test_payment_flow_fails_closed(tmp_path, monkeypatch):
    _corrupt_store(tmp_path, monkeypatch)
    from aion.payment_storage import get_mandate
    from aion.payments import authorize_payment, create_intent_mandate

    with pytest.raises(StoreUnavailable):
        create_intent_mandate("human:principal", "agent:shopbot", 100, 500)
    with pytest.raises(StoreUnavailable):
        get_mandate("any-mandate")
    with pytest.raises(StoreUnavailable):
        authorize_payment("any-mandate", "agent:shopbot", 10, "api:weather")


def test_store_self_heals_after_the_operator_follows_the_message(tmp_path, monkeypatch):
    path = _corrupt_store(tmp_path, monkeypatch)
    from aion.storage import get_authority

    with pytest.raises(StoreUnavailable):
        get_authority("jti")

    path.unlink()  # the fix the message asks for - no restart, no reinstall
    assert get_authority("jti") is None


def test_import_never_crashes_on_a_corrupt_store(tmp_path):
    env = _env(tmp_path)
    proc = subprocess.run(
        [sys.executable, "-c",
         "import aion.storage, aion.payment_storage, aion.lock, aion.audit, aion.cli;"
         "print('IMPORT-OK')"],
        capture_output=True, text=True, env=env,
    )
    assert proc.returncode == 0, proc.stderr
    assert "IMPORT-OK" in proc.stdout
    assert "Traceback" not in proc.stderr


def test_doctor_reports_corrupt_store_without_raising(tmp_path, monkeypatch, capsys):
    path = _corrupt_store(tmp_path, monkeypatch)
    from aion.doctor import run_doctor

    report = run_doctor()
    out = capsys.readouterr().out
    assert report["ok"] is False
    assert "local store readable" in out
    assert str(path) in out
    assert "Traceback" not in out


def test_cli_prints_one_actionable_line_and_exits_1(tmp_path, monkeypatch, capsys):
    _corrupt_store(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "argv", ["aion", "demo"])

    with pytest.raises(SystemExit) as exit_info:
        cli.main()

    assert exit_info.value.code == 1
    out = capsys.readouterr().out
    assert "AION: local store unreadable" in out
    assert "aion doctor" in out
    assert "Traceback" not in out


# ---- async path (aion.async_storage) ----

def test_async_read_fails_closed(tmp_path, monkeypatch):
    _corrupt_store(tmp_path, monkeypatch)
    import asyncio

    from aion.async_storage import async_get_authority

    with pytest.raises(StoreUnavailable):
        asyncio.run(async_get_authority("any-jti"))


def test_async_write_fails_closed(tmp_path, monkeypatch):
    _corrupt_store(tmp_path, monkeypatch)
    import asyncio

    from aion.async_storage import async_insert_authority

    with pytest.raises(StoreUnavailable):
        asyncio.run(async_insert_authority({"jti": "x"}))


def test_async_import_never_crashes_on_a_corrupt_store(tmp_path):
    env = _env(tmp_path)
    proc = subprocess.run(
        [sys.executable, "-c",
         "import aion.async_storage; print('ASYNC-IMPORT-OK')"],
        capture_output=True, text=True, env=env,
    )
    assert proc.returncode == 0, proc.stderr
    assert "ASYNC-IMPORT-OK" in proc.stdout
    assert "Traceback" not in proc.stderr


def test_no_store_module_reconnects_outside_the_guard():
    """Every store module must reach sqlite through store_guard.

    Catches two regressions at once: a direct `sqlite3.connect`/
    `aiosqlite.connect` that bypasses open_store/_store, and a re-added
    duplicate definition - a second copy of a function silently shadows the
    guarded one, which is how the async path regressed once already.

    aion.audit is deliberately absent: its log() is best-effort and prints the
    fix-it line instead of raising, by design.
    """
    import ast
    from aion import async_storage, lock, payment_storage, storage

    # aiosqlite.connect legitimately lives inside async_storage._store();
    # aiosqlite has no guarded factory, so that one function owns it.
    allowed = {"aion.async_storage": {"_store"}}

    for module in (storage, payment_storage, lock, async_storage):
        source = Path(module.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)

        names = [
            n.name for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        dupes = {n for n in names if names.count(n) > 1}
        assert not dupes, f"{module.__name__} redefines {sorted(dupes)}"

        for func in [
            n for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]:
            if func.name in allowed.get(module.__name__, set()):
                continue
            for node in ast.walk(func):
                if not isinstance(node, ast.Attribute):
                    continue
                base = node.value
                if not isinstance(base, ast.Name):
                    continue
                if base.id in {"sqlite3", "aiosqlite"} and node.attr == "connect":
                    raise AssertionError(
                        f"{module.__name__}.{func.name}() bypasses store_guard "
                        f"with {base.id}.connect() at line {node.lineno}"
                    )

