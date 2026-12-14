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


def _parse_max_points(args):
    if not args:
        return None
    try:
        value = int(args[0])
        print(f"[route] requested max_points={value}")
        return value
    except (TypeError, ValueError):
        print(f"[route] invalid max_points={args[0]!r}, using engine default")
        return None


def main():
    max_points = _parse_max_points(sys.argv[1:])
    print("[route] run_calibration_v2_pygame -> v4_runtime.run_calibration()")
    return run_calibration(mode="calibration", max_points=max_points)


if __name__ == "__main__":
    main()
