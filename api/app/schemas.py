"""Re-export the frozen contract models from contracts/schemas.py.

contracts/ lives at the repo root (shared with the UI), so it is loaded by
path rather than installed. Import models from here: `from app.schemas import Doc`.
"""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "contracts" / "schemas.py"
_NAME = "helios_contracts"

if _NAME not in sys.modules:
    _spec = importlib.util.spec_from_file_location(_NAME, _PATH)
    assert _spec and _spec.loader, f"cannot load {_PATH}"
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules[_NAME] = _mod
    _spec.loader.exec_module(_mod)

from helios_contracts import *  # noqa: E402,F401,F403
