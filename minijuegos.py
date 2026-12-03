"""Minijuegos con los ojos.

    python minijuegos.py                 # calibra y abre el menú
    python minijuegos.py --input mouse   # probar sin cámara (el mouse hace de mirada)
    python minijuegos.py --game topo     # abrir un juego directo
    python minijuegos.py --help
"""

import os
import sys

# src/ va al path para no importar src/__init__.py (la app Tk)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from minigames.app import main  # noqa: E402

if __name__ == "__main__":
    main()
