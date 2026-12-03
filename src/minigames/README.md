# Minijuegos con la mirada

Cuatro juegos que se controlan mirando zonas grandes de la pantalla. Se apoyan
en la plantilla del proyecto: `GazeZones` y `DwellTracker` (mirar una zona un
rato equivale a un clic) y `SessionStore` (cada partida guarda su CSV y su mapa
de calor en `src/sessions/`).

| Juego | Cómo se juega | Zonas |
|---|---|---|
| **Topo** | Aparece un topo en una zona; míralo 0.5 s antes de que huya. 40 s de partida, cada vez más rápido. | 2x4 |
| **Memoria** | Se iluminan zonas en secuencia; repítela mirándolas (0.9 s cada una). | 2x2 |
| **Quiz** | Pregunta en el centro y 4 respuestas, una por zona; mira la correcta 1.5 s. Mirar la pregunta no selecciona nada. | 2x2 |
| **Atrapa** | Caen frutas y bombas; la canasta se mueve a la columna que miras. Fruta +1, bomba −2. 45 s. | 4 columnas |

## Cómo correrlo

Desde la raíz del proyecto:

```bash
python minijuegos.py                  # calibra y abre el menú
python minijuegos.py --input mouse    # sin cámara: el mouse hace de mirada
python minijuegos.py --game quiz      # abrir un juego directo
python minijuegos.py --layout 3x3     # cambiar la cuadrícula (Topo, Memoria, Atrapa)
python minijuegos.py --windowed       # en ventana
```

También hay un botón **Minijuegos** en la app principal (`python main.py`).

Controles: en el menú se elige un juego mirándolo 1.5 s (o teclas 1-4).
`Esc` en un juego vuelve al menú; `Esc` en el menú sale. `C` muestra u oculta
el cursor de mirada.

## Entrada de mirada

`--input auto` (por defecto) elige en este orden:

1. **EyeGestures v4** (motor Rust): Windows y Linux, versión de `requirements.txt`.
2. **EyeGestures v3**: para macOS, donde v4 no tiene paquete publicado.
   Necesita Python 3.11 con `eyeGestures==3.2.4`, `mediapipe==0.10.14`,
   `numpy==1.26.4`, `scikit-learn==1.3.2`.
3. **Mouse**, si no hay EyeGestures o la cámara no abre.

La calibración se hace una vez al inicio y sirve para todos los juegos.

## Pruebas

```bash
python -m pytest tests/test_minigames.py
```

Simulan la mirada y el reloj, así que no necesitan cámara ni pantalla.
