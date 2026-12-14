# ...existing code...
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox
import math
try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

from .platform_utils import (
    get_screen_size,
    open_path,
    popen_script,
)


ASSETS_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "assets")
)

HEIGHT = 0
WIDTH = 0

points = 0


def run_subprocess(path, argv=None, version=None):
    """Backward-compatible wrapper around platform_utils.popen_script."""
    print(f"[route] run_subprocess -> {path} argv={argv}")
    return popen_script(path, argv)


def _launch_if_exists(path, argv=None, label=None):
    """Guard a script launch: verify the path, log it and warn the user.

    Returns True when the process was launched, False otherwise.
    """
    exists = os.path.exists(path)
    print(f"[route] checking {label or 'script'}: {path} -> exists={exists}")
    if not exists:
        message = (
            f"No se encontró el archivo requerido:\n{path}\n\n"
            f"Función: {label or 'desconocida'}"
        )
        print(f"[route] MISSING -> {path}")
        try:
            messagebox.showwarning("Archivo no encontrado", message)
        except Exception as exc:
            print(f"[route] could not show warning: {exc}")
        return False

    print(f"[route] launching {label or 'script'}: {path}")
    run_subprocess(path, argv)
    return True

class EyeControlApp_TK:
    def __init__(self, master):
        import sys
        self.master = master
        WIDTH, HEIGHT = get_screen_size(master)
        print(f"[platform] screen size detected: {WIDTH}x{HEIGHT} ({sys.platform})")
        self.w = int(WIDTH / 2)
        self.h = int(HEIGHT / 2) + 40
        master.geometry(f"{self.w}x{self.h}")
        master.title("Eye Motion - V4 (Gaze Zones)")

        # Main layout frame
        main = ttk.Frame(master, padding=8)
        main.pack(fill="both", expand=True)

        # Top label
        header = ttk.Label(main, text="Eye Motion", anchor="center", font=("Arial", 20))
        header.pack(fill="x", pady=(0,8))

        # Canvas with background image (if available)
        canvas = tk.Canvas(main, width=self.w, height=int(self.h*0.55), highlightthickness=0)
        self._load_background_on_canvas(canvas, self.w, int(self.h*0.55))
        canvas.pack(fill="both", expand=True, anchor=tk.CENTER)
        useThisFrameToCanvas = tk.Frame(canvas, bg="#0b3c1d")
        canvas.create_window(50, 50, window=useThisFrameToCanvas, anchor="nw")

        # Buttons frame
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill="both", expand=True, pady=10)

        # Play V2 (tracking)
        btn_play_v2 = ttk.Button(btn_frame, text="Play V2 (Tracking)", command=self.play_v2)
        btn_play_v2.grid(row=0, column=0, padx=4, pady=6, sticky="ew", rowspan=1)

        # Calibrate V2 (open calibration script)
        btn_calibrate_v2 = ttk.Button(btn_frame, text="Play V2 (Calibrar)", command=self.calibrate_v2)
        btn_calibrate_v2.grid(row=0, column=1, padx=4, pady=6, sticky="ew", rowspan=1)

        # Play V3
        btn_play_v3 = ttk.Button(btn_frame, text="Play V3 (Tracking)", command=self.play_v3)
        btn_play_v3.grid(row=1, column=0, padx=4, pady=6, sticky="ew", rowspan=1)

        # Calibrate V3 (open calibration script)
        btn_calibrate_v3 = ttk.Button(btn_frame, text="Play V3 (Calibrar)", command=self.calibrate_v3)
        btn_calibrate_v3.grid(row=1, column=1, padx=4, pady=6, sticky="ew", rowspan=1)

        # Heatmap / Stats
        btn_stats = ttk.Button(btn_frame, text="Estadisticas", command=self.open_stats)
        btn_stats.grid(row=2, column=0, padx=4, pady=6, sticky="ew", rowspan=1)

        # Data export
        btn_data = ttk.Button(btn_frame, text="Mis Datos", command=self.download_data)
        btn_data.grid(row=2, column=1, columnspan=2, padx=6, pady=6, sticky="ew")

        # Gaze Zones / Sticky Targets calibration wizard
        btn_zones = ttk.Button(
            btn_frame, text="Zonas (Sticky) / Wizard", command=self.open_zones_wizard
        )
        btn_zones.grid(row=3, column=0, padx=4, pady=6, sticky="ew")

        # Sessions + heatmap
        btn_sessions = ttk.Button(
            btn_frame, text="Sesiones / Heatmap", command=self.open_sessions
        )
        btn_sessions.grid(row=3, column=1, padx=4, pady=6, sticky="ew")

        # Minijuegos controlados con la mirada (src/minigames)
        btn_games = ttk.Button(btn_frame, text="Minijuegos", command=self.play_minigames)
        btn_games.grid(row=4, column=0, columnspan=2, padx=4, pady=6, sticky="ew")

        # make columns expand evenly
        btn_frame.columnconfigure(0, weight=1)
        btn_frame.columnconfigure(1, weight=1)

        # footer
        print("In module products sys.path[0], __package__ ==", sys.path[0], __package__)
        footer = ttk.Label(main, text="Versión: V4 · EyeGestures · Gaze Zones", anchor="center")
        footer.pack(fill="x", pady=(6,0))

    def sub_menu(self, Ver=None):
        win = tk.Toplevel(self.master)
        x = math.floor((self.w - (self.w)/2))
        y = math.floor((self.h - (self.h)*0.23))
        win.geometry(f"+{x}+{y}")
        win.title("Calibración - Opciones")

        ttk.Label(win,text="Aviso:").pack(padx=7, pady=7)
        info = tk.Text(win, width=50, height=7, wrap="word")
        info.insert('1.0', '1) Asegúrate de estar en un entorno bien iluminado\n2) Mirar directamente a la cámara durante la calibración para obtener mejores resultados.\n3) Recomendable no usar ningun accesorio o impedimento en el lugar de los ojos.\n\nFinalmente teclé \'CTRL + Q\' para salir y mire fijamente la camara para escanear ultimamente su rostro.')
        info.pack(padx=7, pady=7)
        ttk.Label(win,text="Número de puntos:").pack(padx=7, pady=7)

        # guardar widget en la instancia para que calibrate_v3_action lo lea
        self.pointsObject = tk.Text(win, width=10, height=1)
        self.pointsObject.insert('1.0', '20')
        self.pointsObject.pack(padx=7, pady=10)

        ttk.Label(win,text="¿Crear nueva calibración?:").pack(padx=7, pady=7)
        self.newCalibrationVar = tk.BooleanVar(value=True)
        ttk.Checkbutton(win, variable=self.newCalibrationVar).pack(padx=7, pady=7)

        self.check_face()
        if (Ver == "V2"):
            btn_start_calibration = ttk.Button(win, text="Iniciar calibración", command=lambda: self.calibrate_v2(val=True, win=win))
        elif Ver == "V3":
            btn_start_calibration = ttk.Button(win, text="Iniciar calibración", command=lambda: self.calibrate_v3(val=True, win=win))

        btn_start_calibration.pack(padx=10, pady=(0,10))

        return win

    def _load_background_on_canvas(self, canvas, w, h):
        path = os.path.join(ASSETS_DIR, "aBackground.jpg")
        if Image and os.path.exists(path):
            try:
                img = Image.open(path).convert("RGB")
                img = img.resize((w, h), Image.LANCZOS)
                self.bg_imgtk = ImageTk.PhotoImage(img)
                canvas.create_image(0, 0, anchor="nw", image=self.bg_imgtk)
            except Exception:
                canvas.create_rectangle(0,0,w,h,fill="#0b3c1d")
        else:
            canvas.create_rectangle(0,0,w,h,fill="#0b3c1d")

    # button callbacks
    def play_v2(self):
        # ejecuta V2_Tracking.py en nueva consola (si existe)
        v2_path = os.path.join(os.path.dirname(__file__), "V2_Tracking.py")
        _launch_if_exists(v2_path, label="V2 Tracking")

    def play_v3(self):
        v3_path = os.path.join(os.path.dirname(__file__), "V3_Windows_Tracking.py")
        _launch_if_exists(v3_path, label="V3 Tracking")

    def calibrate_v2(self, val=False, win=None):
        # usar Toplevel en vez de crear otra raíz Tk()
        if not win:
            win = self.sub_menu("V2")

        if val:
            points = self._read_calibration_points()
            if points is None:
                return
            bol = self.newCalibrationVar.get()
            win.destroy()
            calib_path = os.path.join(os.path.dirname(__file__), "run_calibration_v2_pygame.py")
            _launch_if_exists(calib_path, [str(points), str(bol)], label="V2 Calibración (v4)")

    def calibrate_v3(self, val=False, win=None):
# usar Toplevel en vez de crear otra raíz Tk()
        if not win:
            win = self.sub_menu("V3")

        if val:
            points = self._read_calibration_points()
            if points is None:
                return
            bol = self.newCalibrationVar.get()
            win.destroy()
            calib_path = os.path.join(os.path.dirname(__file__), "V3_Windows_Calibrate.py")
            _launch_if_exists(calib_path, [str(points), str(bol)], label="V3 Calibración")

    def _read_calibration_points(self):
        """Lee y valida el número de puntos; avisa al usuario si no es válido."""
        raw = self.pointsObject.get("1.0", "end-1c").strip()
        try:
            points = int(raw)
        except ValueError:
            messagebox.showwarning(
                "Puntos inválidos",
                "Escribe un número entero de puntos de calibración (por ejemplo, 20).",
            )
            return None
        if points < 1:
            messagebox.showwarning(
                "Puntos inválidos",
                "El número de puntos debe ser al menos 1.",
            )
            return None
        return points

    def check_face(self):
        """Lanza la comprobación de rostro en otro proceso."""
        face_check_path = os.path.join(os.path.dirname(__file__), "face_check.py")
        return _launch_if_exists(
            face_check_path,
            ["--show", "--frames", "40", "--threshold", "0.0000001"],
            label="comprobación de rostro (face_check)",
        )

    # modo -> (texto del botón, explicación); el modo se pasa como --input
    MINIGAME_MODES = [
        ("auto", "Ojos (EyeGestures)", "Sigue tu mirada. Calibra mirando el círculo azul."),
        ("cabeza", "Cabeza (nariz)", "Apunta con la nariz. Más estable con lentes o si te mueves."),
        ("mouse", "Mouse (sin cámara)", "Para probar los juegos sin calibrar."),
    ]

    def play_minigames(self):
        """Ventana para elegir el modo de control antes de abrir los minijuegos."""
        win = tk.Toplevel(self.master)
        win.title("Minijuegos - Modo de control")
        win.resizable(False, False)
        ttk.Label(win, text="¿Cómo quieres controlar los juegos?",
                  font=("Arial", 13)).pack(padx=14, pady=(14, 8))
        for mode, text, hint in self.MINIGAME_MODES:
            ttk.Button(win, text=text,
                       command=lambda m=mode: self.launch_minigames(m, win)).pack(
                fill="x", padx=14, pady=(6, 0))
            ttk.Label(win, text=hint, foreground="gray").pack(padx=14, pady=(0, 4))
        ttk.Label(win, text="Durante el juego: R recalibra · Esc vuelve al menú",
                  foreground="gray").pack(padx=14, pady=(6, 14))
        return win

    def launch_minigames(self, mode, win=None):
        games_path = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "minijuegos.py")
        )
        launched = _launch_if_exists(games_path, ["--input", mode], label=f"Minijuegos ({mode})")
        if launched and win is not None:
            win.destroy()
        return launched

    def open_zones_wizard(self):
        print("[route] opening Gaze Zones calibration wizard")
        try:
            from .gaze_zones_wizard import open_wizard
        except ImportError:
            from gaze_zones_wizard import open_wizard
        zones = open_wizard(self.master)
        if zones is not None:
            messagebox.showinfo(
                "Zonas guardadas",
                f"Se guardó el layout {zones.layout} con "
                f"{len(zones.rects())} zonas y dwell {zones.dwell_seconds:.1f}s.",
            )
        else:
            print("[route] zones wizard cancelled")

    def open_sessions(self):
        try:
            from .session_store import SessionStore
        except ImportError:
            from session_store import SessionStore
        heatmap = SessionStore.latest_heatmap()
        target = heatmap or SessionStore.latest_session_dir()
        print(f"[route] opening sessions: {target} -> exists={os.path.exists(target)}")
        if not open_path(target):
            messagebox.showwarning(
                "Sesiones no encontradas",
                f"No se encontró la carpeta de sesiones:\n{target}",
            )

    def open_stats(self):
        self.open_sessions()

    def download_data(self):
        try:
            from .session_store import SessionStore
        except ImportError:
            from session_store import SessionStore
        sessions_dir = SessionStore.latest_session_dir()
        print(f"[route] opening data folder: {sessions_dir} -> exists={os.path.exists(sessions_dir)}")
        if not open_path(sessions_dir):
            messagebox.showwarning(
                "Carpeta no encontrada",
                f"No se encontró la carpeta de datos:\n{sessions_dir}",
            )
    


# ...existing code...
