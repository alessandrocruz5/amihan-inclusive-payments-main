"""Re-run the calling script under this prototype's .venv when started with another Python.

`python ruri-bot/prototype/check_process.py` then works from any folder, even when `python` is
the system interpreter (which lacks pydantic/pillow). Call ensure() before third-party imports.
"""
import os
import subprocess
import sys
from pathlib import Path

VENV = Path(__file__).resolve().parent / ".venv"


def ensure():
    if Path(sys.prefix).resolve() == VENV.resolve() or os.environ.get("RURIBOT_VENV_REEXEC"):
        return
    exe = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.is_file():
        return  # no venv: let the normal ImportError explain what is missing
    env = {**os.environ, "RURIBOT_VENV_REEXEC": "1"}
    sys.exit(subprocess.call([str(exe), *sys.argv], env=env))
