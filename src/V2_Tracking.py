"""V2 tracking entrypoint (now v4-native).

Kept for the UI route. Delegates to the shared v4 runtime so the "Play V2
(Tracking)" button launches a working tracker instead of a missing script.
"""

import os
import sys

try:
    from .v4_runtime import run_tracking
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from v4_runtime import run_tracking


def main():
    print("[route] V2_Tracking -> v4_runtime.run_tracking()")
    return run_tracking(mode="tracking")


if __name__ == "__main__":
    main()
