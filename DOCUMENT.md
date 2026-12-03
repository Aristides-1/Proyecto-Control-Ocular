# DOCUMENT — Cross-platform hardening & route/path fixes

This document records **what** changed, **why**, and **how it was verified**
(point 5 of the plan). Target platforms: **Windows, Linux and macOS**.

---

## 1. Summary of changes

| File | Change |
|---|---|
| `src/platform_utils.py` | **New.** Centralizes all OS-specific code: interpreter selection, process launching, screen size, absolute mouse movement, file-manager opening. |
| `src/__init__.py` | Uses `platform_utils`; removed `ctypes.windll` at import time, `py -3.11` launcher and unconditional `CREATE_NEW_CONSOLE`; every callback now guards missing files and prints `[route]` debug messages; `download_data` now uses a real cross-platform opener. |
| `__init__.py` (root) | Was dead/duplicate Windows-only code; reduced to a re-export shim of `src`. |
| `src/V3_Windows_Tracking.py` | Removed `ctypes.windll` + `py` launcher + `mouse` dependency; uses `get_screen_size()`, `popen_script()`, `move_mouse()`; package-safe `check` import; unreachable `pygame.quit()` removed. |
| `src/V3_Windows_Calibrate.py` | Removed `ctypes.windll` + `mouse`; uses `get_screen_size()`/`move_mouse()`; robust `sys.argv` parsing (no `IndexError`, correct bool parsing). |
| `src/check.py` | Safe Haar cascade path when `cv2.data.haarcascades` is `None`. |
| `scripts/heatmap_maker.py`, `example_v4.py` | Replaced hardcoded `/` separators with `os.path.join`. |

---

## 2. Interpreter selection (requested behavior)

`src/platform_utils.py::get_python_command()` chooses the interpreter used to
spawn child processes:

- **Linux / macOS:** `python3`, fallback `python`.
- **Windows:** `py -3` (latest Python 3 via the launcher), fallback `python`.
- **Virtual environment:** if `VIRTUAL_ENV` is set and contains an interpreter,
  that interpreter is used instead, so dependencies installed in the venv
  (e.g. `eyeGestures`, `pygame`, `opencv`) remain importable.

Why: the previous code hardcoded `["py", "-3.11", ...]`. The `py` launcher does
not exist on Linux/macOS, and the `3.11` pin broke when another version was
installed. OS-specific launchers keep the "latest Python 3" request while staying
portable.

`popen_script()` adds `creationflags=subprocess.CREATE_NEW_CONSOLE` **only on
Windows**; on POSIX it uses `start_new_session=True`.

---

## 3. Route paths + missing-script guards (with debug output)

`src/__init__.py::_launch_if_exists()` is the single guard used by every UI
button. It:

1. Prints `[route] checking <label>: <path> -> exists=<True/False>`.
2. If the file is missing, prints `[route] MISSING -> <path>` and shows a
   `tkinter.messagebox.showwarning` instead of crashing.
3. If it exists, prints `[route] launching <label>: <path>` and spawns it.

Guarded targets:

| Button | Target | Status in repo |
|---|---|---|
| Play V2 | `src/V2_Tracking.py` | missing → warning shown |
| Play V3 | `src/V3_Windows_Tracking.py` | present |
| Calibrate V2 | `src/V2_Windows_Calibrate.py` | missing → warning shown |
| Calibrate V3 | `src/V3_Windows_Calibrate.py` | present |
| Stats | `src/Stats/learn_All_Stats.py` | missing → warning shown |
| Mis Datos | `src/Stats/` | missing → warning shown |
| Face check | `src/face_check.py` | missing → warning shown |

`download_data()` previously called `run_subprocess("explorer", path)`, which
actually executed `py -3.11 explorer <path>`. It now calls
`open_path()` (`explorer` on Windows, `open` on macOS, `xdg-open` on Linux) and
warns if the folder does not exist.

---

## 4. Mouse movement abstraction

`move_mouse(x, y)` in `src/platform_utils.py`:

- **Windows:** `ctypes.windll.user32.SetCursorPos`.
- **macOS:** `ApplicationServices.CGWarpMouseCursorPosition` (CoreGraphics).
- **Linux (X11):** `libX11` `XOpenDisplay`/`XWarpPointer`/`XFlush` (display cached).
- **Linux (Wayland):** logs that absolute warping is unsupported.

Why: the `mouse` package was not installed and `mouse.move(..., absolute=True)`
is unreliable/nonexistent on Linux/macOS. This removes the external dependency
and uses native OS APIs already available via `ctypes`.

---

## 5. Verification (why these checks prove the changes)

All commands were run from the project root on Linux (X11, Python 3.13 venv).

### 5.1 Syntax / byte-compilation
```bash
.env/bin/python -m py_compile main.py __init__.py example_v4.py camerafails.py \
  src/__init__.py src/platform_utils.py src/check.py \
  src/V3_Windows_Tracking.py src/V3_Windows_Calibrate.py \
  scripts/csv_reader.py scripts/heatmap_maker.py
# -> PY_COMPILE_OK
```
**Why:** proves every edited module is syntactically valid and importable at the
bytecode level; would fail on any leftover/mismatched edit.

### 5.2 No stray Windows-only calls outside the abstraction
```bash
grep -rn "ctypes.windll\|CREATE_NEW_CONSOLE\|\"py\"\|'py'\|subprocess.Popen\|mouse.move\|explorer\|/recordings" \
  --include=*.py . --exclude-dir=.env
```
Result: matches only inside `src/platform_utils.py` (all guarded by
`IS_WINDOWS`) — no `ctypes.windll`, `CREATE_NEW_CONSOLE`, `py` launcher,
`mouse.move`, `explorer`, or `"/recordings"` remain in application code.
**Why:** proves the Windows-only behavior is isolated to one place, so importing
the app on Linux/macOS cannot crash on `windll` or constructive flags.

### 5.3 Import smoke test + helper behavior
```python
import src
from src import platform_utils as pu
pu.get_python_command()            # -> virtualenv interpreter
pu.build_script_command("src/V3_Windows_Tracking.py", ["1", "True"])
pu.get_screen_size()               # -> (1920, 1200)
pu.open_path("does/not/exist")     # -> False (+ debug log)
```
Observed:
```
[platform_utils] Using virtualenv interpreter: .../.env/bin/python
python cmd: ['.../.env/bin/python']
script cmd: ['.../.env/bin/python', 'src/V3_Windows_Tracking.py', '1', 'True']
screen: (1920, 1200)
[platform_utils] open_path target does not exist: does/not/exist
open missing: False
app import ok: <class 'src.EyeControlApp_TK'>
```
**Why:** proves (a) `import src` no longer triggers `ctypes.windll` at import
time, (b) the interpreter command is built correctly, (c) screen size resolves
without user32, and (d) `open_path` fails safely instead of raising when the
target is missing.

### 5.4 Manual test matrix (for OS-specific paths)
| Check | Windows | Linux | macOS |
|---|---|---|---|
| App imports without `windll` crash | expected OK | OK (tested) | expected OK |
| Child process uses latest Python | `py -3` | `python3`/venv (tested) | `python3` |
| File manager opens | `explorer` | `xdg-open` | `open` |
| Absolute mouse move | `SetCursorPos` | X11 `XWarpPointer` (tested path) | `CGWarpMouseCursorPosition` |
| Missing scripts show warning | expected | expected (guarded) | expected |

---

## 6. Notes / limitations

- **Wayland:** absolute pointer warping is intentionally unsupported; a warning
  is logged. Use an X11 session for tracking.
- **macOS permissions:** moving the cursor may require enabling
  Accessibility permissions for the terminal/Python.
- **Windows console:** `CREATE_NEW_CONSOLE` is applied only on Windows.
- **V2 / Stats / face_check** are still absent from the repository; they are now
  guarded so the UI warns instead of crashing. Add the files at the documented
  paths to enable those buttons.
- **Virtualenv precedence:** inside a venv the venv interpreter wins over the
  bare `python3`/`py` command so installed packages keep working. Outside a venv
  the OS launcher is used.
- The root `__init__.py` is now only a re-export shim; `main.py` continues to use
  `src`.

---

## 7. eyeGestures v4 migration, sessions, heatmaps and Gaze Zones

### 7.1 Why the migration was required
The installed package is **eyeGestures 4.0.0**, which exposes only
`EyeGestures_v4` and removed the v3 API:

| v3 call (removed) | v4 replacement |
|---|---|
| `uploadCalibrationMap(...)` | inline calibration via `step(...)` |
| `addContext(...)` / `loadModel(...)` / `saveModel(...)` | no equivalent (no persistence) |
| `step(frame, calibrate, w, h, context=...)` | `step(frame, width, height)` |
| `whichAlgorithm(context)` | `whichAlgorithm()` |
| `event.point` / `event.sub_frame` | `step` returns `[x, y], is_calibrating, [calib_x, calib_y]` |
| `cevent.point` / `cevent.acceptance_radius` | plain `[calib_x, calib_y]` |

`step` is wrapped with `@recoverable(ret_error_params=(None, None, None))`, so
wrong signatures silently return `(None, None, None)` instead of raising. The
runtime now handles this and skips no-face frames.

### 7.2 New architecture
- `src/v4_runtime.py` — single **inline calibrate + track** loop (v4 has no
  persisted model). Feeds **raw BGR** frames (FaceFinder converts internally),
  no rotation, maps calibration to `is_calibrating`/`calib_point`, moves the
  cursor, records the session and finalizes it.
- `src/session_store.py` — persists each session and generates the heatmap.
- `src/gaze_zones.py` — Gaze Zones / Sticky Targets heuristic + `DwellTracker`.
- `src/gaze_zones_wizard.py` — Tkinter Calibration Wizard to resize zones live.
- `src/V3_Windows_Tracking.py`, `src/V3_Windows_Calibrate.py`,
  `src/run_calibration_v2_pygame.py` — now thin wrappers around the v4 runtime.

### 7.3 Session persistence & calibration map reuse
Each run writes `src/sessions/<session_id>/`:

```
session.json   metadata + calibration_map + zones + events
data.csv       samples (heatmap-compatible columns)
heatmap.png    density heatmap of the session
```

The latest calibration map and zones are mirrored to
`src/sessions/reusable_calibration_map.json` and `reusable_zones.json`. On the
next session the runtime:
1. loads the reusable zone layout,
2. replays the saved calibration points through
   `gestures.engine.add_calibration_point(x, y)` (the only v4 hook available),
3. records both the reused and newly collected calibration points.

### 7.4 Heatmaps
`SessionStore._generate_heatmap()` uses Matplotlib (`Agg`) + NumPy
`histogram2d` over `screen_x/screen_y`, overlays the active zone grid and saves
`heatmap.png`. It is generated automatically when a session ends and can be
opened from the UI (**Sesiones / Heatmap**).

### 7.5 Gaze Zones / Sticky Targets
- Screen divided into **4** (`2x2`), **8** (`2x4`) or **9** (`3x3`) large zones.
- A dwell timer (default **1.0 s**, adjustable in the wizard) triggers an
  action; the default action snaps the cursor to the zone center (sticky).
- Re-triggering requires leaving the zone (avoids repeated firing).
- The wizard lets the user **drag the divider lines** to resize zones in real
  time, change the layout and dwell time, then save for reuse.

### 7.6 Verification performed
```bash
# compile every module
.env/bin/python -m py_compile main.py __init__.py example_v4.py \
  src/*.py scripts/*.py            # -> PY_COMPILE_OK

# import smoke test (package + script contexts)
.env/bin/python -c "import src, src.v4_runtime, src.gaze_zones, \
  src.session_store, src.gaze_zones_wizard"   # -> imports OK

# zones + dwell + session + heatmap self-test (synthetic data)
# -> 4/8 zone rectangles correct, dwell triggers at 1.0s once,
#    session.json/data.csv/heatmap.png written, reusable files load back.
```
Notes:
- v4 has no native model save/load; cross-session reuse is best-effort via
  `add_calibration_point`, so a short calibration may still be required.
- `face_check.py` now exists; the UI's V2 calibration route points to
  `run_calibration_v2_pygame.py` (v4-native).
- Wayland absolute mouse movement remains unsupported (X11/Windows/macOS OK).
