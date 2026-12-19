"""The admin password written before Airflow starts."""

import json
import os
import stat

import start_airflow


def read(home):
    """Return the password file of a home directory as a mapping."""
    path = home / start_airflow.PASSWORD_FILE
    return json.loads(path.read_text())


def test_first_start_writes_a_private_random_password(tmp_path, capsys):
    assert start_airflow.ensure_admin_password(str(tmp_path)) is True
    path = tmp_path / start_airflow.PASSWORD_FILE
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    passwords = read(tmp_path)
    assert list(passwords) == ["admin"]
    assert len(passwords["admin"]) >= 32
    assert capsys.readouterr() == ("", "")


def test_each_home_gets_its_own_password(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    start_airflow.ensure_admin_password(str(first))
    start_airflow.ensure_admin_password(str(second))
    assert read(first) != read(second)


def test_later_start_keeps_the_password(tmp_path):
    start_airflow.ensure_admin_password(str(tmp_path))
    before = read(tmp_path)
    assert start_airflow.ensure_admin_password(str(tmp_path)) is False
    assert read(tmp_path) == before


def test_main_replaces_itself_with_standalone(tmp_path, monkeypatch, capsys):
    calls = []
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path))
    monkeypatch.setattr(os, "execvp", lambda *args: calls.append(args))
    start_airflow.main()
    assert calls == [("airflow", ["airflow", "standalone"])]
    assert list(read(tmp_path)) == ["admin"]
    assert capsys.readouterr() == ("", "")
