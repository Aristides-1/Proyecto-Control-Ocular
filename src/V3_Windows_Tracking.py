"""V3 tracking entrypoint (now v4-native inline calibrate + track).

Uses :mod:`v4_runtime` which performs calibration and tracking in a single
process (EyeGestures_v4 has no model persistence) and enables Gaze Zones /
Sticky Targets with session recording and heatmap generation.
"""

import os
import sys

try:
    from .v4_runtime import run_tracking
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from v4_runtime import run_tracking


def main():
    print("[route] V3_Windows_Tracking -> v4_runtime.run_tracking()")
    return run_tracking(mode="tracking")


if __name__ == "__main__":
    main()
