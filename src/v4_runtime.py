"""v4-native runtime: inline calibration + tracking with Gaze Zones.

`EyeGestures_v4` removed the v3 calibration API (uploadCalibrationMap, addContext,
loadModel, saveModel). Calibration is performed inline by the Rust engine and
reported through ``step`` as ``(point, is_calibrating, calib_point)``.

This module therefore:
- runs calibration and tracking in a single process,
- records the session (samples + calibration map + zones) via SessionStore,
- reuses the saved calibration map and zone layout on the next session,
- implements the Gaze Zones / Sticky Targets dwell heuristic.
"""

import os
import sys
import time

try:
    from .gaze_zones import DwellTracker, GazeZones
    from .platform_utils import get_screen_size, move_mouse
    from .session_store import SessionStore
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from gaze_zones import DwellTracker, GazeZones
    from platform_utils import get_screen_size, move_mouse
    from session_store import SessionStore

DEFAULT_DWELL_SECONDS = 1.5
DEFAULT_CALIBRATION_RADIUS = 1400


def _rects_for_draw(zones):
    return zones.rects() if zones is not None else []


def _draw_zones(screen, pygame, zones, active_zone=None, progress=0.0):
    for zone in _rects_for_draw(zones):
        color = zone["color"]
        rect = pygame.Rect(zone["x"], zone["y"], zone["w"], zone["h"])
        active = zone["index"] == active_zone
        pygame.draw.rect(screen, color, rect, 3 if active else 1)
        label = pygame.font.SysFont("Arial", 28, bold=True).render(
            f"Z{zone['index'] + 1}", True, color
        )
        screen.blit(label, (zone["x"] + 10, zone["y"] + 10))
        if active and progress > 0:
            bar_w = int(zone["w"] * min(1.0, progress))
            bar = pygame.Rect(zone["x"], zone["y"] + zone["h"] - 14, bar_w, 10)
            pygame.draw.rect(screen, (0, 255, 0), bar)


def _draw_centered_text(screen, pygame, text, font_size=26, color=(255, 255, 255), y=None):
    font = pygame.font.SysFont("Arial", font_size, bold=True)
    surface = font.render(text, True, color)
    x = (screen.get_width() - surface.get_width()) // 2
    if y is None:
        y = (screen.get_height() - surface.get_height()) // 2
    screen.blit(surface, (x, y))


def run(
    mode="tracking",
    max_points=None,
    calibration_radius=DEFAULT_CALIBRATION_RADIUS,
    reuse_session=True,
    reuse_calibration=True,
    use_zones=True,
    input_source=0,
    dwell_seconds=None,
):
    """Run an inline v4 calibration/tracking session.

    ``mode``: ``"tracking"`` (calibrate then track) or ``"calibration"``
    (calibrate and finish once the engine reports calibration is complete).
    ``reuse_calibration=False`` starts from scratch (the UI's "nueva
    calibración" option) while still reusing the saved zone layout.
    """
    import cv2  # noqa: F401  (kept for parity / future use)
    import pygame
    import numpy as np
    from eyeGestures import EyeGestures_v4
    from eyeGestures.utils import VideoCapture

    print(f"[v4] starting session mode={mode} reuse={reuse_session} zones={use_zones}")

    pygame.init()
    pygame.font.init()
    screen_w, screen_h = get_screen_size()
    screen = pygame.display.set_mode((screen_w, screen_h))
    pygame.display.set_caption(f"EyeGestures v4 - {mode} (Gaze Zones)")
    clock = pygame.time.Clock()

    zones_data = SessionStore.load_reusable_zones() if reuse_session else None
    if zones_data:
        zones = GazeZones.from_dict(zones_data, screen_w, screen_h)
    elif use_zones:
        zones = GazeZones(screen_w, screen_h, dwell_seconds=dwell_seconds or DEFAULT_DWELL_SECONDS)
    else:
        zones = None
    if dwell_seconds is not None and zones is not None:
        zones.dwell_seconds = float(dwell_seconds)
    if zones is not None:
        print(f"[zones] layout={zones.layout} dwell={zones.dwell_seconds}s")
        for zone in zones.rects():
            print(
                f"[zones] Z{zone['index'] + 1} rect=({zone['x']},{zone['y']},"
                f"{zone['w']},{zone['h']}) center={zone['center']}"
            )

    previous_calibration = (
        SessionStore.load_reusable_calibration_map()
        if (reuse_session and reuse_calibration)
        else None
    )
    session = SessionStore(
        screen_w,
        screen_h,
        mode=mode,
        zones=zones,
        calibration_map=previous_calibration or [],
    )

    gestures = EyeGestures_v4(calibration_radius=calibration_radius)
    dwell = DwellTracker(zones) if (use_zones and zones is not None) else None
    cap = VideoCapture(input_source)

    calibration_points = list(previous_calibration or [])
    calibration_point_keys = {
        (round(p[0]), round(p[1])) for p in calibration_points
    }
    engine_configured = False
    ever_calibrating = False
    calibrated_once = False
    reuse_replayed = False
    running = True
    last_log = 0.0
    last_status = ""

    def status(text):
        nonlocal last_status
        if text != last_status:
            print(f"[v4] {text}")
            last_status = text

    try:
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif (
                        event.key == pygame.K_q
                        and pygame.key.get_mods() & pygame.KMOD_CTRL
                    ):
                        running = False

            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            # v4 expects raw BGR frames (FaceFinder converts BGR->RGB internally)
            point, is_calibrating, calib_point = gestures.step(
                frame, screen_w, screen_h
            )

            engine = getattr(gestures, "engine", None)
            if engine is not None and not engine_configured:
                if max_points and hasattr(engine, "calib_max"):
                    try:
                        engine.calib_max = int(max_points)
                        print(f"[v4] engine.calib_max set to {max_points}")
                    except Exception as exc:
                        print(f"[v4] could not set calib_max: {exc}")
                if previous_calibration:
                    replayed = 0
                    for old_point in previous_calibration:
                        try:
                            engine.add_calibration_point(
                                float(old_point[0]), float(old_point[1])
                            )
                            replayed += 1
                        except Exception as exc:
                            print(f"[v4] reuse stopped after {replayed} points: {exc}")
                            break
                    print(f"[v4] replayed {replayed} saved calibration points")
                    reuse_replayed = replayed > 0
                engine_configured = True

            now = time.time()
            if point is None:
                status("No se detecta rostro...")
                pygame.display.flip()
                clock.tick(60)
                continue

            point_x, point_y = float(point[0]), float(point[1])
            calib_x, calib_y = (
                (float(calib_point[0]), float(calib_point[1]))
                if calib_point is not None
                else (point_x, point_y)
            )

            if is_calibrating:
                ever_calibrating = True
                key = (round(calib_x), round(calib_y))
                if key not in calibration_point_keys:
                    calibration_point_keys.add(key)
                    calibration_points.append([calib_x, calib_y])
                    print(
                        f"[calibration] new target {len(calibration_points)}: "
                        f"({calib_x:.0f}, {calib_y:.0f})"
                    )
                status("Calibrando: mira el circulo azul")

                target_x, target_y = calib_x, calib_y
                move_mouse(int(target_x), int(target_y))
                if dwell is not None:
                    dwell.reset()
                active_zone = None
                progress = 0.0
            else:
                calibration_done = False
                if engine is not None and hasattr(engine, "calib_counter"):
                    try:
                        calibration_done = (
                            engine.calib_max > 0
                            and engine.calib_counter >= engine.calib_max
                        )
                    except Exception:
                        calibration_done = False
                if not calibrated_once and (
                    ever_calibrating or calibration_done or reuse_replayed
                ):
                    calibrated_once = True
                    print("[v4] calibration complete")
                    if mode == "calibration":
                        running = False
                        break
                status("Tracking")
                if dwell is not None:
                    active_zone, progress, triggered = dwell.update(
                        point_x, point_y, now
                    )
                    if active_zone is not None:
                        target_x, target_y = zones.zone_center(active_zone)
                    else:
                        target_x, target_y = point_x, point_y
                    move_mouse(int(target_x), int(target_y))
                    if triggered:
                        session.log_event(
                            "dwell_trigger",
                            zone=active_zone,
                            x=int(target_x),
                            y=int(target_y),
                        )
                        print(
                            f"[zones] dwell triggered Z{active_zone + 1} -> "
                            f"({int(target_x)}, {int(target_y)})"
                        )
                else:
                    active_zone = None
                    progress = 0.0
                    target_x, target_y = point_x, point_y
                    move_mouse(int(target_x), int(target_y))

            if now - last_log >= (1.0 / 30.0):
                last_log = now
                session.log_sample(
                    point=(point_x, point_y),
                    screen_point=(point_x, point_y),
                    is_calibrating=is_calibrating,
                    zone=active_zone,
                    dwell=progress,
                    event="calibrating" if is_calibrating else "tracking",
                    timestamp=now,
                )

            # ------------------------------------------------------- render
            screen.fill((10, 10, 10))
            _draw_zones(screen, pygame, zones, active_zone, progress)

            if is_calibrating:
                pygame.draw.circle(
                    screen,
                    (52, 152, 219),
                    (int(calib_x), int(calib_y)),
                    max(20, int(calibration_radius * 0.05)),
                    3,
                )
                progress_text = ""
                if engine is not None and hasattr(engine, "calib_counter"):
                    try:
                        progress_text = (
                            f" {engine.calib_counter}/{engine.calib_max}"
                        )
                    except Exception:
                        progress_text = ""
                _draw_centered_text(
                    screen,
                    pygame,
                    f"Calibrando{progress_text}",
                    34,
                    (52, 152, 219),
                    y=30,
                )
            else:
                pygame.draw.circle(
                    screen, (255, 0, 100), (int(point_x), int(point_y)), 12
                )
                pygame.draw.circle(
                    screen, (0, 255, 0), (int(target_x), int(target_y)), 18, 3
                )
                if active_zone is not None:
                    _draw_centered_text(
                        screen,
                        pygame,
                        f"Zona {active_zone + 1}  dwell {progress * 100:.0f}%",
                        26,
                        (0, 255, 0),
                        y=30,
                    )

            try:
                algorithm = gestures.whichAlgorithm()
            except Exception:
                algorithm = "?"
            footer = pygame.font.SysFont("Arial", 20).render(
                f"{algorithm} | session {session.session_id} | Ctrl+Q salir",
                True,
                (200, 200, 200),
            )
            screen.blit(footer, (10, screen_h - 28))
            pygame.display.flip()
            clock.tick(60)
    finally:
        try:
            cap.close()
        except Exception:
            pass
        try:
            pygame.quit()
        except Exception:
            pass

        try:
            cv2.destroyAllWindows()
        except Exception:
            pass

    session.set_calibration_map(calibration_points)
    result = session.finalize()
    print(f"[session] files: {result}")
    return result


def run_calibration(**kwargs):
    kwargs.setdefault("mode", "calibration")
    return run(**kwargs)


def run_tracking(**kwargs):
    kwargs.setdefault("mode", "tracking")
    return run(**kwargs)


if __name__ == "__main__":
    run_tracking()
