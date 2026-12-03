"""V2 calibration entrypoint (v4-native).

Kept for the UI route. Delegates to the shared v4 runtime so it uses the
EyeGestures_v4 inline calibration API instead of the removed v3 calls
(uploadCalibrationMap / addContext / saveModel).
"""

import os
import sys

try:
    from .v4_runtime import run_calibration
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from v4_runtime import run_calibration


def main():
    print("[route] run_calibration_v2_pygame -> v4_runtime.run_calibration()")
    return run_calibration(mode="calibration")


if __name__ == "__main__":
    main()
