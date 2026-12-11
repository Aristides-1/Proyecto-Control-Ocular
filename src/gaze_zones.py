"""Gaze Zones / Sticky Targets heuristic.

Instead of mapping the eyes to a precise pixel, the screen is divided into a
small number of large zones. Looking at a zone for ``dwell_seconds`` triggers
an action (by default: snap the cursor to the zone center). Large zones are far
more forgiving of calibration drift than pixel-accurate mapping.
"""

import json
import os
import time

DEFAULT_ZONES_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "sessions", "reusable_zones.json"
)

# layout name -> (rows, cols)
LAYOUTS = {
    "1x1": (1, 1),
    "1": (1, 1),
    "2x2": (2, 2),
    "4": (2, 2),
    "quadrants": (2, 2),
    "2x4": (2, 4),
    "8": (2, 4),
    "3x3": (3, 3),
}

ZONE_COLORS = [
    (52, 152, 219),
    (46, 204, 113),
    (241, 196, 15),
    (231, 76, 60),
    (155, 89, 182),
    (26, 188, 156),
    (230, 126, 34),
    (149, 165, 166),
    (52, 73, 94),
]


def _default_dividers(rows, cols):
    vertical = [i / cols for i in range(1, cols)]
    horizontal = [i / rows for i in range(1, rows)]
    return vertical, horizontal


class GazeZones:
    """Configurable grid of large gaze zones with pixel rectangles."""

    def __init__(
        self,
        screen_w,
        screen_h,
        layout="2x2",
        vertical_dividers=None,
        horizontal_dividers=None,
        dwell_seconds=1.0,
        zone_actions=None,
    ):
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.dwell_seconds = float(dwell_seconds)
        self.zone_actions = dict(zone_actions or {})
        self.set_layout(
            layout,
            vertical_dividers=vertical_dividers,
            horizontal_dividers=horizontal_dividers,
        )

    def set_layout(self, layout, vertical_dividers=None, horizontal_dividers=None):
        self.layout = str(layout) if str(layout) in LAYOUTS else "2x2"
        self.rows, self.cols = LAYOUTS[self.layout]
        default_v, default_h = _default_dividers(self.rows, self.cols)
        self.vertical_dividers = self._sanitize(
            vertical_dividers if vertical_dividers is not None else default_v,
            self.cols,
        )
        self.horizontal_dividers = self._sanitize(
            horizontal_dividers if horizontal_dividers is not None else default_h,
            self.rows,
        )

    @staticmethod
    def _sanitize(dividers, parts):
        cleaned = []
        for value in dividers or []:
            value = min(max(float(value), 0.03), 0.97)
            if value not in cleaned:
                cleaned.append(value)
        cleaned = sorted(cleaned)
        if len(cleaned) != parts - 1:
            return [i / parts for i in range(1, parts)]
        return cleaned

    def _edges(self):
        x_edges = [0.0] + self.vertical_dividers + [1.0]
        y_edges = [0.0] + self.horizontal_dividers + [1.0]
        return x_edges, y_edges

    def rects(self):
        """Return a list of zone dicts with pixel geometry and centers."""
        x_edges, y_edges = self._edges()
        zones = []
        index = 0
        for row in range(self.rows):
            for col in range(self.cols):
                x0 = int(round(x_edges[col] * self.screen_w))
                x1 = int(round(x_edges[col + 1] * self.screen_w))
                y0 = int(round(y_edges[row] * self.screen_h))
                y1 = int(round(y_edges[row + 1] * self.screen_h))
                zones.append(
                    {
                        "index": index,
                        "row": row,
                        "col": col,
                        "x": x0,
                        "y": y0,
                        "w": max(1, x1 - x0),
                        "h": max(1, y1 - y0),
                        "center": ((x0 + x1) // 2, (y0 + y1) // 2),
                        "color": ZONE_COLORS[index % len(ZONE_COLORS)],
                        "action": self.zone_actions.get(index, "move_cursor_to_center"),
                    }
                )
                index += 1
        return zones

    def zone_at(self, x, y):
        """Return the zone index containing pixel ``(x, y)`` or ``None``."""
        for zone in self.rects():
            if (
                zone["x"] <= x < zone["x"] + zone["w"]
                and zone["y"] <= y < zone["y"] + zone["h"]
            ):
                return zone["index"]
        return None

    def zone_center(self, index):
        for zone in self.rects():
            if zone["index"] == index:
                return zone["center"]
        return None

    def to_dict(self):
        return {
            "layout": self.layout,
            "rows": self.rows,
            "cols": self.cols,
            "vertical_dividers": list(self.vertical_dividers),
            "horizontal_dividers": list(self.horizontal_dividers),
            "dwell_seconds": self.dwell_seconds,
            "zone_actions": {str(k): v for k, v in self.zone_actions.items()},
            "screen_width": self.screen_w,
            "screen_height": self.screen_h,
        }

    @classmethod
    def from_dict(cls, data, screen_w=None, screen_h=None):
        data = data or {}
        return cls(
            screen_w or data.get("screen_width", 1920),
            screen_h or data.get("screen_height", 1080),
            layout=data.get("layout", "2x2"),
            vertical_dividers=data.get("vertical_dividers"),
            horizontal_dividers=data.get("horizontal_dividers"),
            dwell_seconds=data.get("dwell_seconds", 1.0),
            zone_actions=data.get("zone_actions"),
        )

    def save(self, path=DEFAULT_ZONES_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        return path

    @classmethod
    def load(cls, path=DEFAULT_ZONES_PATH, screen_w=None, screen_h=None):
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return cls.from_dict(json.load(handle), screen_w, screen_h)
        except Exception as exc:
            print(f"[zones] could not load {path}: {exc}")
            return None


class DwellTracker:
    """Track how long the gaze stays inside the current zone."""

    def __init__(self, zones, dwell_seconds=None):
        self.zones = zones
        self.dwell_seconds = (
            float(dwell_seconds) if dwell_seconds is not None else zones.dwell_seconds
        )
        self.current_zone = None
        self.entered_at = None
        self.triggered = False

    def reset(self):
        self.current_zone = None
        self.entered_at = None
        self.triggered = False

    def update(self, x, y, now=None):
        """Return ``(zone_index, progress, should_trigger)``."""
        now = time.time() if now is None else now
        zone = self.zones.zone_at(x, y)

        if zone != self.current_zone:
            self.current_zone = zone
            self.entered_at = now if zone is not None else None
            self.triggered = False
            return zone, 0.0, False

        if zone is None:
            return None, 0.0, False

        if self.dwell_seconds <= 0:
            progress = 1.0
        else:
            progress = min(1.0, (now - self.entered_at) / self.dwell_seconds)

        should_trigger = progress >= 1.0 and not self.triggered
        if should_trigger:
            self.triggered = True
        return zone, progress, should_trigger
