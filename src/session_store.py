"""Session persistence: calibration map, gaze samples, zones and heatmaps.

Every run creates ``src/sessions/<session_id>/`` containing:

- ``data.csv``       raw gaze samples (heatmap-compatible column layout)
- ``session.json``   metadata + calibration map + zones config
- ``heatmap.png``    generated density map of the session

The latest calibration map and zone layout are also mirrored to
``src/sessions/reusable_calibration_map.json`` and ``reusable_zones.json`` so
they can be reused by the next session.
"""

import csv
import json
import os
import time

import numpy as np

SESSIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sessions")
REUSABLE_ZONES_PATH = os.path.join(SESSIONS_DIR, "reusable_zones.json")
REUSABLE_CALIB_PATH = os.path.join(SESSIONS_DIR, "reusable_calibration_map.json")

CSV_HEADER = [
    "timestamp",
    "point_x",
    "point_y",
    "blink",
    "fixation",
    "screen_x",
    "screen_y",
    "screen_width",
    "screen_height",
    "zone",
    "dwell",
    "event",
    "rois",
]


class SessionStore:
    """Record a calibration/tracking session and persist it to disk."""

    def __init__(
        self,
        screen_w,
        screen_h,
        mode="tracking",
        zones=None,
        calibration_map=None,
        session_id=None,
    ):
        os.makedirs(SESSIONS_DIR, exist_ok=True)
        self.session_id = session_id or time.strftime("%Y%m%d_%H%M%S")
        self.dir = os.path.join(SESSIONS_DIR, self.session_id)
        os.makedirs(self.dir, exist_ok=True)

        self.csv_path = os.path.join(self.dir, "data.csv")
        self.json_path = os.path.join(self.dir, "session.json")
        self.heatmap_path = os.path.join(self.dir, "heatmap.png")

        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.mode = mode
        self.zones_config = zones.to_dict() if hasattr(zones, "to_dict") else zones
        self.calibration_map = [list(map(float, p)) for p in (calibration_map or [])]
        self.reused_calibration = bool(self.calibration_map)
        self.events = []
        self.sample_count = 0
        self.start_time = time.time()

        self._csv_file = open(self.csv_path, "w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._csv_file)
        self._writer.writerow(CSV_HEADER)

        print(
            f"[session] started {self.session_id} "
            f"({self.screen_w}x{self.screen_h}, mode={mode}, "
            f"reused_calibration={self.reused_calibration})"
        )

    def log_sample(
        self,
        point,
        screen_point=None,
        blink=False,
        fixation=0.0,
        is_calibrating=False,
        zone=None,
        dwell=0.0,
        event="",
        timestamp=None,
    ):
        timestamp = time.time() if timestamp is None else timestamp
        px, py = (float(point[0]), float(point[1])) if point is not None else ("", "")
        sx, sy = (
            (float(screen_point[0]), float(screen_point[1]))
            if screen_point is not None
            else (px, py)
        )
        self._writer.writerow(
            [
                f"{timestamp:.6f}",
                px,
                py,
                int(bool(blink)),
                f"{float(fixation):.4f}",
                sx,
                sy,
                self.screen_w,
                self.screen_h,
                "" if zone is None else zone,
                f"{float(dwell):.4f}",
                event,
                "[]",
            ]
        )
        self.sample_count += 1

    def log_event(self, kind, zone=None, x=None, y=None):
        event = {
            "type": kind,
            "zone": zone,
            "x": x,
            "y": y,
            "timestamp": time.time(),
        }
        self.events.append(event)
        self.log_sample(
            point=(x, y) if x is not None and y is not None else None,
            screen_point=(x, y) if x is not None and y is not None else None,
            zone=zone,
            event=kind,
            timestamp=event["timestamp"],
        )
        print(f"[session] event {kind} zone={zone} at ({x}, {y})")

    def set_calibration_map(self, points):
        self.calibration_map = []
        for point in points or []:
            try:
                self.calibration_map.append([float(point[0]), float(point[1])])
            except Exception:
                continue
        print(f"[session] calibration map has {len(self.calibration_map)} points")

    def _write_metadata(self):
        metadata = {
            "session_id": self.session_id,
            "mode": self.mode,
            "start_time": self.start_time,
            "end_time": time.time(),
            "sample_count": self.sample_count,
            "screen_width": self.screen_w,
            "screen_height": self.screen_h,
            "reused_calibration": self.reused_calibration,
            "calibration_map": self.calibration_map,
            "zones": self.zones_config,
            "events": self.events,
            "files": {
                "csv": os.path.basename(self.csv_path),
                "heatmap": os.path.basename(self.heatmap_path)
                if os.path.exists(self.heatmap_path)
                else None,
            },
        }
        with open(self.json_path, "w", encoding="utf-8") as handle:
            json.dump(metadata, handle, indent=2)
        return metadata

    def _save_reusable(self):
        with open(REUSABLE_CALIB_PATH, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "screen_width": self.screen_w,
                    "screen_height": self.screen_h,
                    "session_id": self.session_id,
                    "calibration_map": self.calibration_map,
                },
                handle,
                indent=2,
            )
        if self.zones_config:
            with open(REUSABLE_ZONES_PATH, "w", encoding="utf-8") as handle:
                json.dump(self.zones_config, handle, indent=2)
        print(
            f"[session] reusable calibration map saved "
            f"({len(self.calibration_map)} points) -> {REUSABLE_CALIB_PATH}"
        )

    def _generate_heatmap(self):
        if self.sample_count == 0:
            print("[heatmap] no samples, skipping")
            return None

        rows = []
        try:
            with open(self.csv_path, "r", newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    try:
                        x = float(row["screen_x"])
                        y = float(row["screen_y"])
                    except (TypeError, ValueError):
                        continue
                    rows.append((x, y))
        except Exception as exc:
            print(f"[heatmap] could not read samples: {exc}")
            return None

        if not rows:
            print("[heatmap] no valid coordinates, skipping")
            return None

        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Rectangle

        points = np.array(rows)
        w, h = self.screen_w, self.screen_h
        heat, xedges, yedges = np.histogram2d(
            points[:, 0], points[:, 1], bins=50, range=[[0, w], [0, h]]
        )
        extent = [xedges[0], xedges[-1], yedges[-1], yedges[0]]

        figure, axis = plt.subplots(figsize=(12, 7))
        # La pantalla tiene y=0 arriba; con origin="upper" la fila 0 del
        # histograma (y≈0) se dibuja arriba y el mapa no sale invertido.
        axis.imshow(heat.T, extent=extent, origin="upper", cmap="hot", alpha=0.85)
        axis.set_xlim(0, w)
        axis.set_ylim(h, 0)

        zones = (self.zones_config or {}).get("vertical_dividers"), (
            self.zones_config or {}
        ).get("horizontal_dividers")
        vdiv, hdiv = zones
        if vdiv is not None and hdiv is not None:
            x_edges = [0.0] + list(vdiv) + [1.0]
            y_edges = [0.0] + list(hdiv) + [1.0]
            for row in range(len(y_edges) - 1):
                for col in range(len(x_edges) - 1):
                    x0, x1 = x_edges[col] * w, x_edges[col + 1] * w
                    y0, y1 = y_edges[row] * h, y_edges[row + 1] * h
                    axis.add_patch(
                        Rectangle(
                            (x0, y0),
                            x1 - x0,
                            y1 - y0,
                            fill=False,
                            edgecolor="cyan",
                            linewidth=1.2,
                            alpha=0.7,
                        )
                    )

        axis.set_title(f"Gaze heatmap - session {self.session_id}")
        axis.set_xlabel("screen x (px)")
        axis.set_ylabel("screen y (px)")
        figure.tight_layout()
        figure.savefig(self.heatmap_path, dpi=120)
        plt.close(figure)
        print(f"[heatmap] saved -> {self.heatmap_path}")
        return self.heatmap_path

    def finalize(self):
        try:
            self._csv_file.close()
        except Exception:
            pass
        heatmap_path = self._generate_heatmap()
        self._save_reusable()
        metadata = self._write_metadata()
        print(f"[session] finalized {self.session_id}: {self.dir}")
        if heatmap_path:
            metadata["files"]["heatmap"] = os.path.basename(heatmap_path)
        return {
            "dir": self.dir,
            "csv": self.csv_path,
            "json": self.json_path,
            "heatmap": heatmap_path,
        }

    # ------------------------------------------------------------------ reuse
    @staticmethod
    def load_reusable_calibration_map():
        if not os.path.exists(REUSABLE_CALIB_PATH):
            return None
        try:
            with open(REUSABLE_CALIB_PATH, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            points = data.get("calibration_map") or []
            result = [[float(p[0]), float(p[1])] for p in points if len(p) == 2]
            print(f"[session] loaded reusable calibration map ({len(result)} points)")
            return result
        except Exception as exc:
            print(f"[session] could not load reusable calibration map: {exc}")
            return None

    @staticmethod
    def load_reusable_zones():
        if not os.path.exists(REUSABLE_ZONES_PATH):
            return None
        try:
            with open(REUSABLE_ZONES_PATH, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            print("[zones] loaded reusable zones")
            return data
        except Exception as exc:
            print(f"[zones] could not load reusable zones: {exc}")
            return None

    @staticmethod
    def latest_session_dir():
        if not os.path.isdir(SESSIONS_DIR):
            return SESSIONS_DIR
        candidates = [
            os.path.join(SESSIONS_DIR, name)
            for name in os.listdir(SESSIONS_DIR)
            if os.path.isdir(os.path.join(SESSIONS_DIR, name))
        ]
        if not candidates:
            return SESSIONS_DIR
        return max(candidates, key=os.path.getmtime)

    @staticmethod
    def latest_heatmap():
        session_dir = SessionStore.latest_session_dir()
        candidate = os.path.join(session_dir, "heatmap.png")
        return candidate if os.path.exists(candidate) else None
