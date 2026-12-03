"""Interactive Calibration Wizard for Gaze Zones / Sticky Targets.

Shows the current zones as large colored rectangles and lets the user drag the
divider lines to resize them in real time. The result is saved to
``sessions/reusable_zones.json`` so the next session reuses it.
"""

import tkinter as tk
from tkinter import ttk

try:
    from .gaze_zones import DEFAULT_ZONES_PATH, GazeZones
    from .session_store import SessionStore
except ImportError:
    from gaze_zones import DEFAULT_ZONES_PATH, GazeZones
    from session_store import SessionStore


class GazeZonesWizard:
    def __init__(self, master, screen_w, screen_h, zones=None):
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.zones = zones or GazeZones(screen_w, screen_h)
        self.saved = False
        self.result = None
        self._drag = None

        self.win = tk.Toplevel(master) if master is not None else tk.Tk()
        self.win.title("Calibration Wizard - Gaze Zones (Sticky Targets)")
        self.win.geometry(f"{self.screen_w}x{self.screen_h}+0+0")
        self.win.configure(bg="#101010")

        controls = ttk.Frame(self.win, padding=6)
        controls.pack(fill="x", side="top")

        ttk.Label(controls, text="Zonas:").pack(side="left", padx=(0, 6))
        ttk.Button(controls, text="4", command=lambda: self._set_layout("2x2")).pack(
            side="left", padx=2
        )
        ttk.Button(controls, text="8", command=lambda: self._set_layout("2x4")).pack(
            side="left", padx=2
        )
        ttk.Button(controls, text="9", command=lambda: self._set_layout("3x3")).pack(
            side="left", padx=2
        )

        self.dwell_label = ttk.Label(controls, text=f"Dwell: {self.zones.dwell_seconds:.1f}s")
        self.dwell_label.pack(side="left", padx=12)
        ttk.Button(controls, text="-", command=lambda: self._change_dwell(-0.1)).pack(
            side="left", padx=2
        )
        ttk.Button(controls, text="+", command=lambda: self._change_dwell(0.1)).pack(
            side="left", padx=2
        )

        ttk.Button(controls, text="Reiniciar", command=self._reset).pack(
            side="right", padx=4
        )
        ttk.Button(controls, text="Cancelar", command=self._cancel).pack(
            side="right", padx=4
        )
        ttk.Button(controls, text="Guardar", command=self._save).pack(
            side="right", padx=4
        )

        self.hint = ttk.Label(
            self.win,
            text="Arrastra las líneas amarillas para redimensionar las zonas. "
            "Dwell = tiempo mirando una zona antes de activarla.",
        )
        self.hint.pack(fill="x", side="top", padx=8, pady=(0, 4))

        self.canvas = tk.Canvas(
            self.win,
            width=self.screen_w,
            height=self.screen_h,
            bg="#101010",
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Configure>", lambda _event: self._redraw())

        self.win.protocol("WM_DELETE_WINDOW", self._cancel)
        self.win.transient(master) if master is not None else None
        self.win.grab_set()
        self._redraw()

    # ------------------------------------------------------------- controls
    def _set_layout(self, layout):
        self.zones.set_layout(layout)
        self._redraw()

    def _change_dwell(self, delta):
        self.zones.dwell_seconds = round(
            min(max(self.zones.dwell_seconds + delta, 0.2), 5.0), 1
        )
        self.dwell_label.config(text=f"Dwell: {self.zones.dwell_seconds:.1f}s")

    def _reset(self):
        keep_dwell = self.zones.dwell_seconds
        self.zones.set_layout(self.zones.layout)
        self.zones.dwell_seconds = keep_dwell
        self._redraw()

    def _save(self):
        path = self.zones.save(DEFAULT_ZONES_PATH)
        print(f"[wizard] zones saved -> {path} {self.zones.to_dict()}")
        self.saved = True
        self.result = self.zones
        self.win.destroy()

    def _cancel(self):
        self.result = None
        self.win.destroy()

    # -------------------------------------------------------------- drawing
    def _scale(self):
        try:
            cw = self.canvas.winfo_width() or self.screen_w
            ch = self.canvas.winfo_height() or self.screen_h
        except Exception:
            cw, ch = self.screen_w, self.screen_h
        return cw, ch

    def _to_canvas(self, x, y):
        cw, ch = self._scale()
        return x * cw / self.screen_w, y * ch / self.screen_h

    def _redraw(self):
        self.canvas.delete("all")
        cw, ch = self._scale()
        zones = GazeZones(
            cw,
            ch,
            layout=self.zones.layout,
            vertical_dividers=self.zones.vertical_dividers,
            horizontal_dividers=self.zones.horizontal_dividers,
            dwell_seconds=self.zones.dwell_seconds,
        )
        for zone in zones.rects():
            color = "#%02x%02x%02x" % zone["color"]
            self.canvas.create_rectangle(
                zone["x"],
                zone["y"],
                zone["x"] + zone["w"],
                zone["y"] + zone["h"],
                outline=color,
                width=3,
                fill="#1b1b1b",
            )
            self.canvas.create_text(
                zone["x"] + zone["w"] / 2,
                zone["y"] + zone["h"] / 2,
                text=f"Z{zone['index'] + 1}\n{zone['action']}",
                fill=color,
                font=("Arial", 22, "bold"),
                justify="center",
            )

        for value in self.zones.vertical_dividers:
            x, _ = self._to_canvas(value * self.screen_w, 0)
            self.canvas.create_line(x, 0, x, ch, fill="#f1c40f", width=6)
        for value in self.zones.horizontal_dividers:
            _, y = self._to_canvas(0, value * self.screen_h)
            self.canvas.create_line(0, y, cw, y, fill="#f1c40f", width=6)

    # --------------------------------------------------------------- events
    def _canvas_to_norm(self, event):
        cw, ch = self._scale()
        return event.x / max(1, cw), event.y / max(1, ch)

    def _on_press(self, event):
        nx, ny = self._canvas_to_norm(event)
        cw, ch = self._scale()
        tol_x = 30 / max(1, cw)
        tol_y = 30 / max(1, ch)

        best = None
        for index, value in enumerate(self.zones.vertical_dividers):
            distance = abs(nx - value)
            if distance <= tol_x and (best is None or distance < best[2]):
                best = ("v", index, distance)
        for index, value in enumerate(self.zones.horizontal_dividers):
            distance = abs(ny - value)
            if distance <= tol_y and (best is None or distance < best[2]):
                best = ("h", index, distance)
        self._drag = best

    def _on_drag(self, event):
        if not self._drag:
            return
        kind, index, _ = self._drag
        nx, ny = self._canvas_to_norm(event)

        if kind == "v":
            values = self.zones.vertical_dividers
            low = values[index - 1] if index > 0 else 0.0
            high = values[index + 1] if index + 1 < len(values) else 1.0
            values[index] = min(max(nx, low + 0.02), high - 0.02)
        else:
            values = self.zones.horizontal_dividers
            low = values[index - 1] if index > 0 else 0.0
            high = values[index + 1] if index + 1 < len(values) else 1.0
            values[index] = min(max(ny, low + 0.02), high - 0.02)

        self._redraw()

    def _on_release(self, _event):
        self._drag = None

    def run(self):
        try:
            self.win.wait_window()
        except Exception:
            pass
        return self.result


def open_wizard(master=None, screen_w=None, screen_h=None):
    """Open the wizard and return the saved :class:`GazeZones` (or ``None``)."""
    if screen_w is None or screen_h is None:
        base = master
        if base is None:
            base = tk.Tk()
            base.withdraw()
        screen_w = base.winfo_screenwidth()
        screen_h = base.winfo_screenheight()

    reusable = SessionStore.load_reusable_zones()
    zones = (
        GazeZones.from_dict(reusable, screen_w, screen_h)
        if reusable
        else GazeZones(screen_w, screen_h)
    )
    return GazeZonesWizard(master, screen_w, screen_h, zones=zones).run()
