"""Fairy in the Windows startup apps, with a stand-in registry."""

import contextlib
import sys
import types

import pytest

d = pytest.importorskip("ultron.ultron_desktop")


@pytest.fixture
def reg(monkeypatch, tmp_path):
    keys: dict[str, dict] = {d.RUN_KEY: {}, d.APPROVED_KEY: {}}

    @contextlib.contextmanager
    def open_key(_hive, path):
        yield keys[path]

    def query(k, name):
        if name not in k:
            raise FileNotFoundError(name)
        return k[name], 1

    def delete(k, name):
        if name not in k:
            raise FileNotFoundError(name)
        del k[name]

    fake = types.SimpleNamespace(
        HKEY_CURRENT_USER=0, REG_SZ=1, REG_BINARY=3,
        CreateKey=open_key, OpenKey=open_key, QueryValueEx=query, DeleteValue=delete,
        SetValueEx=lambda k, name, _r, _t, v: k.__setitem__(name, v),
    )  # fmt: skip
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(d, "IS_WIN", True)
    monkeypatch.setattr(d, "SETTINGS", tmp_path / "desktop.json")
    return keys


def test_first_start_registers_it_even_if_disabled_before(reg):
    reg[d.RUN_KEY]["Ultron"] = "old"
    reg[d.APPROVED_KEY]["Fairy"] = b"\x03" + b"\x00" * 11
    d.ensure_autostart()
    assert list(reg[d.RUN_KEY]) == ["Fairy"]  # never twice
    assert reg[d.RUN_KEY]["Fairy"].endswith("-m ultron.ultron_desktop --login")
    assert d.autostart_on() and d.load_settings()["autostart"] is True


def test_turned_off_stays_off(reg):
    d.ensure_autostart()
    app = types.SimpleNamespace(s=d.load_settings())
    d.UltronApp._toggle_autostart(app)  # the tray menu
    d.ensure_autostart()
    assert not d.autostart_on() and not reg[d.RUN_KEY]
    d.UltronApp._toggle_autostart(app)
    assert d.autostart_on()
    reg[d.APPROVED_KEY]["Fairy"] = b"\x03" + b"\x00" * 11  # Task Manager
    d.ensure_autostart()
    assert not d.autostart_on()


def test_a_moved_folder_is_renewed(reg):
    d.ensure_autostart()
    reg[d.RUN_KEY]["Fairy"] = "C:/old/pythonw.exe"
    d.ensure_autostart()
    assert reg[d.RUN_KEY]["Fairy"] == d._startup_command()
