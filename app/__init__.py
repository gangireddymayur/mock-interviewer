"""Mock Interviewer.

Settings come from environment variables (see README). They can also live in a `.env` file in the project
folder, one KEY=value per line; the installer writes the chosen model there. Real environment variables win.
"""
import os
from pathlib import Path

_env = Path(__file__).resolve().parents[1] / ".env"
if _env.exists():
    for _line in _env.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
