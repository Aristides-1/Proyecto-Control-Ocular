"""V3 calibration entrypoint (now v4-native inline calibration).

EyeGestures_v4 calibrates internally, so this runs a calibration session and
stores the resulting calibration map + zones for reuse by later sessions.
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


def _parse_new_calibration(args):
    if len(args) < 2:
        return True
    value = str(args[1]).strip().lower()
    return value not in {"false", "0", "no", "off"}


def main():
    args = sys.argv[1:]
    max_points = _parse_max_points(args)
    new_calibration = _parse_new_calibration(args)
    print(
        "[route] V3_Windows_Calibrate -> v4_runtime.run_calibration() "
        f"(nueva={new_calibration})"
    )
    return run_calibration(
        mode="calibration",
        max_points=max_points,
        reuse_calibration=not new_calibration,
    )


if __name__ == "__main__":
    main()
