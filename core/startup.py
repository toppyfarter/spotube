from __future__ import annotations

import os
import sys
from pathlib import Path

from core.config import APP_NAME

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_startup_command() -> str:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        return f'"{exe}" --minimized'

    script = (Path(__file__).resolve().parent.parent / "app.py").resolve()
    py_exe = Path(sys.executable).resolve()
    if os.name == "nt":
        pyw = py_exe.with_name("pythonw.exe")
        if pyw.is_file():
            py_exe = pyw
    return f'"{py_exe}" "{script}" --minimized'


def is_startup_supported() -> bool:
    return sys.platform == "win32"


def is_startup_enabled(app_name: str = APP_NAME) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, app_name)
            return bool(str(val or "").strip())
    except OSError:
        return False


def set_startup_enabled(enabled: bool, app_name: str = APP_NAME) -> tuple[bool, str]:
    if sys.platform != "win32":
        return (
            True,
            "Startup preference saved",
        )
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY_PATH,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_READ,
        ) as key:
            if enabled:
                cmd = get_startup_command()
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, cmd)
                return True, f"Startup enabled: {cmd}"
            try:
                winreg.DeleteValue(key, app_name)
            except FileNotFoundError:
                pass
            return True, "Startup disabled."
    except OSError as exc:
        return False, f"Could not update startup setting: {exc}"
