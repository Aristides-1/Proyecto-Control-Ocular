"""Minijuegos con los ojos.

    python minijuegos.py                 # calibra y abre el menú
    python minijuegos.py --input mouse   # probar sin cámara (el mouse hace de mirada)
    python minijuegos.py --game topo     # abrir un juego directo
    python minijuegos.py --help
"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

# La raíz tiene una copia v3 de eyeGestures que tapa al paquete v4 instalado;
# sin quitarla, el modo ojos no encuentra EyeGestures_v4 y cae a mouse.
for _entry in ("", ROOT, os.getcwd()):
    while _entry in sys.path:
        sys.path.remove(_entry)

# src/ va al path para no importar src/__init__.py (la app Tk)
sys.path.insert(0, os.path.join(ROOT, "src"))

from minigames.app import main  # noqa: E402

if __name__ == "__main__":
    main()
