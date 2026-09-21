from __future__ import annotations

import os
import sys
from pathlib import Path


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def ui_dir() -> Path:
    env = os.environ.get("NEWCOMEX_UI")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / "ui"
    return project_root() / "ui"


def default_data_dir() -> Path:
    env = os.environ.get("NEWCOMEX_DATA")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    return project_root() / "data"
