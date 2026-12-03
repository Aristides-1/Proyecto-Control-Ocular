"""Project-level package shim.

The real application lives in :mod:`src`. This module used to contain a
duplicate Windows-only implementation (``ctypes.windll`` at import time and
the ``py`` launcher). It now simply re-exports the cross-platform
implementation from :mod:`src` so there is only one source of truth.
"""

try:
    from .src import *  # noqa: F401,F403
    from .src import EyeControlApp_TK, run_subprocess  # noqa: F401
except ImportError:  # pragma: no cover - executed when imported as top-level
    from src import *  # noqa: F401,F403
    from src import EyeControlApp_TK, run_subprocess  # noqa: F401
