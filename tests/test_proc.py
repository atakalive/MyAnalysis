"""Unit tests for common.proc.no_window_kwargs() and the pip command helpers.

Verifies the cross-platform contract: {} off Windows, a creationflags entry on
Windows. Uses getattr on both sides so the win32 case is safe on POSIX CI where
subprocess.CREATE_NO_WINDOW does not exist (the helper monkeypatches sys.platform
globally, mirroring how test_pi_backend simulates Windows).
"""
from __future__ import annotations

import shlex
import subprocess
import sys

from common.proc import console_python, no_window_kwargs, pip_command


def test_posix_returns_empty(monkeypatch):
    monkeypatch.setattr("sys.platform", "linux")
    assert no_window_kwargs() == {}


def test_win32_sets_creationflags(monkeypatch):
    monkeypatch.setattr("sys.platform", "win32")
    kw = no_window_kwargs()
    assert set(kw) == {"creationflags"}
    # On real Windows this is CREATE_NO_WINDOW; on POSIX CI both sides are 0.
    assert kw["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test_console_python_prefers_python_next_to_pythonw(tmp_path, monkeypatch):
    (tmp_path / "pythonw.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "pythonw.exe"))
    assert console_python() == str(tmp_path / "pythonw.exe")   # 隣に無ければそのまま
    (tmp_path / "python.exe").write_bytes(b"")
    assert console_python() == str(tmp_path / "python.exe")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python3"))
    assert console_python() == str(tmp_path / "python3")


def test_pip_command_names_the_running_python_and_quotes_spaces(tmp_path, monkeypatch):
    exe = tmp_path / "My App" / "python.exe"
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr("sys.platform", "win32")
    assert pip_command("install", "boto3") == f'"{exe}" -m pip install boto3'
    monkeypatch.setattr("sys.platform", "linux")
    assert pip_command("install", "boto3") == f"{shlex.quote(str(exe))} -m pip install boto3"
