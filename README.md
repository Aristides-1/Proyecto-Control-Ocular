# Eye Motion · Control ocular y acceso por mirada

Aplicación de accesibilidad que permite manejar una interfaz con la **mirada** o con el
**movimiento de la cabeza**. Está pensada para personas con **discapacidad motriz** que no
pueden usar el mouse o el teclado con comodidad: mirar una zona grande de la pantalla durante
un instante equivale a hacer clic.

El seguimiento de ojos usa [EyeGestures](https://github.com/NativeSensors/EyeGestures) v4
(motor Rust) con la cámara web. El proyecto incluye una **app de escritorio** (Tkinter +
Pygame) y una **demo web** (Streamlit + WebRTC), además de minijuegos, un tablero de
comunicación con voz y un sistema de aprendizaje con panel para el docente.

## Funcionalidades principales

### Seguimiento y calibración
- Dos modos de entrada: **ojos** (EyeGestures v4) y **cabeza/nariz** (MediaPipe FaceLandmarker,
  más estable con lentes o si la persona se mueve).
- Calibración guiada mirando un punto azul, o apuntando con la nariz en el modo cabeza.
- Opción de **crear una calibración nueva** o reutilizar la última guardada.
- **Zonas de mirada (Gaze Zones / Sticky Targets)**: la pantalla se divide en zonas grandes y
  mirar una zona durante un tiempo (*dwell*) dispara la acción. Es mucho más tolerante a los
  errores de calibración que perseguir un píxel exacto.
- Asistente de zonas para cambiar el diseño (4, 8 o 9 zonas), el *dwell* y los divisores
  arrastrando las líneas.

### App de escritorio
- Calibrar y seguir la mirada con el motor v4 (los botones V2/V3 se conservan por
  compatibilidad, pero ambos usan v4 por dentro).
- Estadísticas, sesiones y mapas de calor.
- Acceso a la carpeta de datos de la última sesión.
- Lanzamiento de los minijuegos con elección de modo: **Ojos**, **Cabeza** o **Mouse** (prueba
  sin cámara).
- En escritorio, el **cursor real** del sistema se mueve a la zona que se mira.

### Minijuegos
Cuatro juegos controlados con la mirada, también disponibles desde `minijuegos.py`:

| Juego | Objetivo |
| --- | --- |
| **Topo** | Mirar al topo antes de que huya |
| **Memoria** | Repetir la secuencia de colores |
| **Quiz** | Elegir la respuesta correcta entre cuatro |
| **Atrapa** | Coger frutas y esquivar bombas con la canasta |

- Diseños de zona configurables (`2x2`, `2x4`, `3x3`).
- Récords guardados y mapa de calor de cada partida.
- Modo prueba con el mouse, sin cámara.

### Demo web (Streamlit)
- La cámara del navegador llega por **WebRTC**; todo el procesamiento ocurre en el servidor.
- **Portada** antes de encender la cámara: el tutor elige *Personas con discapacidad severa*
  (tablero) o *Test para niños con discapacidad motriz* (quiz); tras calibrar la app entra
  directo en esa actividad.
- Al terminar la calibración se elige una actividad (si no se eligió en la portada):
  - **Tablero de comunicación** para habilidades especiales.
  - **Quiz** para personas con discapacidad motriz.
- Al mirar una tarjeta 1.5 s el video confirma la elección y la mirada deja de elegir; bajo
  el video se indica la **Actividad elegida** y hay un botón **Volver a elegir**.
- El panel de la actividad elegida se maneja con el mouse: el del quiz aparece en primer
  plano (el video se oculta) y el del tablero queda bajo el video.
- La cámara sigue conectada mientras se configura el quiz: al pulsar **Iniciar quiz con
  este alumno** el video vuelve sin recalibrar y el alumno responde mirando las tarjetas.
  Ocultar el video no corta la cámara: el componente sigue montado y solo se oculta con CSS.
- **Servicio de llamada**: tablero de frases grandes ("Tengo sed", "Necesito ayuda", "Sí",
  "No"...). Al mirar una frase se anuncia en voz alta con el sintetizador del navegador y se
  repite cada 3 s hasta mirar **Desactivar llamada**; así la persona puede apartar la mirada.
  Incluye el botón **Activar voz (una vez)** para desbloquear el audio del navegador.
- Menú con el Servicio de llamada y los cuatro minijuegos dibujados sobre el video.
- Botón **Volver al menú** sin recalibrar y **Reiniciar calibración**.
- En la web solo se resalta la zona mirada dentro del video: no se mueve el cursor del
  sistema.

### Sistema de aprendizaje (panel del docente)
- El docente crea preguntas con cuatro respuestas y marca la correcta, o carga preguntas de
  ejemplo.
- Banco de preguntas en JSON: se puede **importar y exportar**.
- Nombre del alumno/a que va a jugar.
- El alumno responde el quiz **mirando una de las cuatro tarjetas**.
- **Reporte** con partidas, respuestas, porcentaje de aciertos, segundos por respuesta,
  preguntas que más cuestan y descarga en CSV.
- Los resultados se guardan en el servidor y se pueden filtrar por alumno/a.

### Sesiones y datos
Cada sesión se guarda en `src/sessions/<id>/` con:
- `data.csv`: muestras de mirada.
- `session.json`: metadatos, calibración y zonas.
- `heatmap.png`: mapa de calor de la sesión.

También se conservan `reusable_calibration_map.json` y `reusable_zones.json` para la
siguiente calibración, los récords de los minijuegos y, en `src/sessions/aprendizaje/`,
`preguntas.json` y `resultados.jsonl` del sistema de aprendizaje.

## Requisitos

- **Python 3.13 o superior** (lo exige EyeGestures 4 para el motor compilado).
- Cámara web.
- Para la demo web: navegador con WebRTC (Chrome, Edge, Firefox o Safari reciente).
- En Windows/Linux se recomienda un entorno virtual. Tkinter viene incluido con Python en
  Windows; en Linux puede requerir `python3-tk`.

## Instalación

Demo web (es la que cubre `requirements.txt` de la raíz):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
```

Para la app de escritorio y los minijuegos se necesita además `pygame`, `matplotlib` y
`Pillow` (OpenCV y MediaPipe ya vienen con EyeGestures):

```bash
pip install pygame matplotlib Pillow
```

## Cómo ejecutar

```bash
# App de escritorio (Tkinter): calibración, seguimiento, zonas y minijuegos
python main.py

# Minijuegos directamente (elige ojos, cabeza o mouse)
python minijuegos.py
python minijuegos.py --input mouse        # probar sin cámara
python minijuegos.py --game topo          # abrir un juego directo
python minijuegos.py --help

# Demo web
streamlit run web/app.py
```

En la demo web, si hay varias cámaras elige la externa en **SELECT DEVICE** dentro del
recuadro de video.

## Uso rápido

1. Abre la app y permite el acceso a la cámara.
2. Calibra: en modo ojos mira el círculo azul; en modo cabeza apunta con la nariz a los cinco
   objetivos (centro, izquierda, derecha, arriba y abajo).
3. Al terminar, elige una actividad y mira las tarjetas: mantener la mirada sobre una zona
   durante el *dwell* la activa.

### Atajos de la app de escritorio y los minijuegos

| Tecla | Acción |
| --- | --- |
| `R` | Recalibrar durante los minijuegos |
| `Esc` | Salir o volver al menú |
| `Ctrl + Q` | Salir |
| `C` | Mostrar u ocultar el punto de mirada |
| `1`-`4` | Elegir un juego del menú con teclado |

## Pruebas

```bash
python -m pytest tests -q
```

La suite cubre la lógica de los minijuegos, las zonas/dwell, el tablero de llamada, el sistema
de aprendizaje y la comprobación de rostro, sin cámara ni ventana real.

## Despliegue en la nube

La demo web está preparada para Streamlit Community Cloud:

- `requirements.txt` (raíz) instala las dependencias web de `web/requirements.txt`.
- `packages.txt` instala las librerías del sistema que necesita OpenCV/MediaPipe
  (`libgl1`, `libglib2.0-0`, `libsm6`, `libxext6`, `libxrender1`, `libegl1`, `libgles2`,
  `libgbm1`).

Entrada de la demo: `web/app.py`.

## Estructura del proyecto

```
main.py                  App de escritorio (Tkinter)
minijuegos.py            Lanzador de minijuegos (elige modo)
src/
  __init__.py            Ventana Tk, diálogo de calibración y rutas
  v4_runtime.py          Calibración + seguimiento con EyeGestures v4 y zonas
  gaze_zones.py          Zonas de mirada y DwellTracker
  session_store.py       Sesiones, CSV, JSON y mapas de calor
  gaze_zones_wizard.py   Asistente para configurar las zonas
  face_check.py          Comprueba que hay un rostro en cámara
  platform_utils.py      Ratón, pantalla y procesos multiplataforma
  minigames/             Juegos, menú, aprendizaje, entrada de mirada/cabeza
web/
  app.py                 Demo web (Streamlit + WebRTC)
  arcade.py              Menú, minijuegos y tablero de llamada en OpenCV
  nose_tracker.py        Seguimiento por nariz para la web
  choice_panel.py        Elección de actividad tras calibrar
  learning_panel.py      Panel del docente y reporte
tests/                   Pruebas automatizadas
```

Las carpetas `examples/`, `Windows/`, `scripts/` y `tools/` son material heredado del
proyecto original de EyeGestures y no forman parte del flujo actual.

## Notas para desarrollo

- El motor activo es **EyeGestures v4**. En la raíz hay una copia antigua (v3) del paquete;
  los puntos de entrada (`main.py`, `minijuegos.py`, `web/app.py`, `example_v4.py`) quitan la
  raíz de `sys.path` para que no tape al v4 instalado.
- Los archivos de sesión usan claves en `snake_case`; la interfaz y los reportes se mantienen
  en español.

## Créditos y licencia

- Motor de seguimiento ocular: [EyeGestures](https://github.com/NativeSensors/EyeGestures)
  de NativeSensors.
- Rostro y malla facial: [MediaPipe](https://mediapipe.dev/).
- Este proyecto se distribuye con la licencia **GPL-3.0**; consulta [LICENSE](LICENSE).
