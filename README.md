# Eye Motion · Control ocular y acceso por mirada

Aplicación de accesibilidad para controlar una interfaz con la **mirada** (EyeGestures v4) o con el **movimiento de cabeza/nariz** (MediaPipe). Está pensada para personas con discapacidad motriz: mantener la mirada sobre una zona grande durante un tiempo (*dwell*) equivale a hacer clic.

Incluye una **app de escritorio** (Tkinter + Pygame) y una **demo web** (Streamlit + WebRTC), además de minijuegos, un tablero de comunicación con voz y un sistema de aprendizaje con panel docente.

## Funcionamiento del proyecto

### 1. Adquisición / ingreso de datos (interfaz de entrada)

La señal de entrada principal es **video en tiempo real** desde una cámara web (sensor de imagen). El sistema procesa frames BGR y obtiene una coordenada de interacción en pantalla.

#### 1.1 Entrada de video por cámara (escritorio)

`src/minigames/gaze_input.py` abre la cámara con OpenCV y valida que entregue frames (evita quedarse colgado si no hay permiso/cámara):

```python
# src/minigames/gaze_input.py
class Camera:
    def __init__(self, index=0, timeout=5.0):
        if sys.platform.startswith("win"):
            self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        else:
            self.cap = cv2.VideoCapture(index)
        if self.cap is None or not self.cap.isOpened():
            raise CameraError("No se pudo abrir la cámara ...")
        ok, frame = self.cap.read()  # valida entrega real de imagen
```

El runtime v4 (`src/v4_runtime.py`) captura frames y los envía al motor de mirada:
=======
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

```python
# src/v4_runtime.py
from eyeGestures.utils import VideoCapture
cap = VideoCapture(input_source)
...
ret, frame = cap.read()
point, is_calibrating, calib_point = gestures.step(frame, screen_w, screen_h)
```

#### 1.2 Entrada de video por navegador (web, WebRTC)

En la demo web, la cámara del navegador llega por WebRTC al servidor. `web/app.py` convierte el frame a BGR, lo espeja y lo procesa:

```python
# web/app.py
class GazeProcessor(VideoProcessorBase):
    def recv(self, frame):
        img = frame.to_ndarray(format="bgr24")
        img = cv2.flip(img, 1)
        out = self._process(img, width, height)
        return av.VideoFrame.from_ndarray(out, format="bgr24")
```

#### 1.3 Verificación de rostro (validación de entrada)

`src/face_check.py` comprueba que exista un rostro suficientemente cercano usando Haar Cascade (OpenCV) sobre frames en escala de grises:

```python
# src/face_check.py
face_cascade = cv2.CascadeClassifier(cascade_path)
ret, f = cap_obj.read()
gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
face_ratio = (w * h) / (f.shape[0] * f.shape[1])
if face_ratio >= min_face_ratio:
    detections += 1
```

Esto reduce falsos positivos cuando no hay usuario frente a la cámara.

#### 1.4 Modo ojos: estimación de mirada (sensor visual + EyeGestures v4)

El frame se entrega a `EyeGestures_v4`, que devuelve el punto estimado, si está calibrando y el objetivo de calibración:

```python
# src/v4_runtime.py
gestures = EyeGestures_v4(calibration_radius=calibration_radius)
point, is_calibrating, calib_point = gestures.step(frame, screen_w, screen_h)
```

Durante la calibración se registran objetivos y se puede reutilizar calibración previa (puntos guardados) en el motor:

```python
# src/v4_runtime.py
for old_point in previous_calibration:
    engine.add_calibration_point(float(old_point[0]), float(old_point[1]))
...
if is_calibrating:
    calibration_points.append([calib_x, calib_y])  # nuevo target
```

La app web usa el mismo flujo (`gestures.step(img, width, height)`) y muestra el círculo de calibración hasta completar.

#### 1.5 Modo cabeza/nariz: entrada por landmarks faciales (MediaPipe)

Alternativa cuando la mirada es inestable (lentes/movimiento). Se detectan landmarks faciales y se calcula una señal de nariz relativa al tamaño de la cara:

```python
# web/nose_tracker.py (equivalente al modo cabeza)
NOSE, LEFT_CHEEK, RIGHT_CHEEK, FOREHEAD, CHIN = 1, 234, 454, 10, 152

def head_signal(landmarks):
    nose = landmarks[NOSE]
    left, right = landmarks[LEFT_CHEEK], landmarks[RIGHT_CHEEK]
    top, bottom = landmarks[FOREHEAD], landmarks[CHIN]
    face_w = abs(right[0] - left[0]) or 1e-6
    face_h = abs(bottom[1] - top[1]) or 1e-6
    cx = (left[0] + right[0]) / 2
    cy = (top[1] + bottom[1]) / 2
    return (nose[0] - cx) / face_w, (nose[1] - cy) / face_h
```

La calibración toma 5 objetivos (centro, izquierda, derecha, arriba, abajo) y construye un mapeo señal → pantalla:

```python
# web/nose_tracker.py
TARGETS = [(0.5, 0.5), (0.1, 0.5), (0.9, 0.5), (0.5, 0.12), (0.5, 0.88)]
range_x = right[0] - left[0]; range_y = bottom[1] - top[1]
self.mapping = {"cx": cx, "cy": cy, "gain_x": span_x / range_x, "gain_y": span_y / range_y}
```

#### 1.6 Entrada de prueba (mouse)

Para pruebas sin cámara, el mouse simula la mirada:

```python
# src/minigames/gaze_input.py
class MouseSource(BaseSource):
    def read(self, w, h):
        x, y = pygame.mouse.get_pos()
        return GazeSample(point=self._smooth(x, y, w, h))
```

#### 1.7 Conversión de la señal a acción: zonas y dwell

La coordenada (x,y) no se usa como clic de píxel exacto; se interpreta por **zona** y **tiempo de permanencia** (`dwell`):

```python
# src/gaze_zones.py
def update(self, x, y, now=None):
    zone = self.zones.zone_at(x, y)
    progress = min(1.0, (now - self.entered_at) / self.dwell_seconds)
    should_trigger = progress >= 1.0 and not self.triggered
    return zone, progress, should_trigger
```

Cuando se completa el dwell, el runtime dispara el evento y define el objetivo al centro de la zona:

```python
# src/v4_runtime.py
active_zone, progress, triggered = dwell.update(point_x, point_y, now)
target_x, target_y = zones.zone_center(active_zone)
if triggered:
    session.log_event("dwell_trigger", zone=active_zone, x=int(target_x), y=int(target_y))
```

### 2. Salidas / actuadores

#### 2.1 Cursor real del sistema (actuador principal en escritorio)

La salida física principal es mover el cursor del sistema operativo al objetivo calculado. `src/platform_utils.py` selecciona el backend según plataforma:

```python
# src/platform_utils.py
def move_mouse(x, y):
    if IS_WINDOWS:
        _move_mouse_windows(x, y)   # ctypes.windll.user32.SetCursorPos
    elif IS_MACOS:
        _move_mouse_macos(x, y)     # CoreGraphics CGWarpMouseCursorPosition
    elif IS_LINUX:
        _move_mouse_x11(x, y)       # libX11: XWarpPointer + XFlush
```

Uso en runtime:

```python
# src/v4_runtime.py
move_mouse(int(target_x), int(target_y))
```

#### 2.2 Salida visual (pantalla/UI)

- **Escritorio (Pygame)**: dibuja zonas, barra de progreso de dwell, punto de calibración, mirada y objetivo.

```python
# src/v4_runtime.py
_draw_zones(screen, pygame, zones, active_zone, progress)
pygame.draw.circle(screen, (255, 0, 100), (int(point_x), int(point_y)), 12)    # mirada
pygame.draw.circle(screen, (0, 255, 0), (int(target_x), int(target_y)), 18, 3)  # objetivo
```

- **Web (OpenCV + Streamlit/WebRTC)**: no mueve el cursor real; superpone estado, zonas y menús sobre el video procesado.

```python
# web/app.py
out = self._process(img, width, height)
return av.VideoFrame.from_ndarray(out, format="bgr24")
```

#### 2.3 Salida de audio (voz sintetizada, web)

En el “Servicio de llamada”, al seleccionar una frase por mirada se anuncia con el sintetizador del navegador y se repite cada 3 s hasta desactivar. Incluye activación por gesto de usuario y fallback sonoro:

```js
// web/app.py (puente de voz)
var utterance = new Utterance(state.phrase);
utterance.lang = voice ? voice.lang : 'es-ES';
synth.speak(utterance);
state.timer = host.setInterval("window.__servicioLlamadaSpeak()", repeatMs); // 3000 ms
```

#### 2.4 Salida de datos (persistencia y análisis)

`SessionStore` registra muestras y eventos para auditoría/análisis:

```python
# src/session_store.py
CSV_HEADER = ["timestamp","point_x","point_y","blink","fixation","screen_x","screen_y",
              "screen_width","screen_height","zone","dwell","event","rois"]
self._writer = csv.writer(self._csv_file)
self._writer.writerow(CSV_HEADER)
```

También persiste calibración/zonas reutilizables y genera mapa de calor:

- `src/sessions/<id>/data.csv` (muestras)
- `src/sessions/<id>/session.json` (metadatos/calibración/zonas/eventos)
- `src/sessions/<id>/heatmap.png` (salida visual analítica)
- `reusable_calibration_map.json` y `reusable_zones.json`

#### 2.5 Salidas de control del sistema

- Lanzamiento de procesos/scripts según SO (`popen_script` / `popen_command`).
- Apertura de carpeta de datos en el explorador nativo (`explorer` / `open` / `xdg-open`).

## Diagrama general de bloques

```text
+-------------------------------+      +-----------------------------------+
| ENTRADAS                      |      | ENTRADAS AUXILIARES / PRUEBA      |
| - Cámara web (OpenCV)         |      | - Mouse (modo prueba)             |
| - Cámara navegador (WebRTC)   |      | - Rostro (Haar Cascade)           |
+---------------+---------------+      +-----------------+-----------------+
                \                                      /
                 \                                    /
                  v                                  v
        +------------------------------------------------------------+
        | ADQUISICIÓN Y PREPROCESAMIENTO                             |
        | - Lectura de frame BGR                                     |
        | - Flip horizontal (web) / conversión gris (face_check)     |
        | - Validación de rostro/disponibilidad de cámara            |
        +-----------------------------+------------------------------+
                                      |
                    +-----------------+------------------+
                    |                                    |
                    v                                    v
      +-------------------------------+    +-------------------------------+
      | MODO OJOS (EyeGestures v4)    |    | MODO CABEZA/NARIZ (MediaPipe) |
      | step(frame,w,h) ->            |    | FaceLandmarker -> landmarks   |
      | point, is_calibrating, target |    | head_signal + calibración 5pt |
      +----------------+--------------+    +---------------+---------------+
                       \                                  /
                        \                                /
                         v                              v
                  +---------------------------------------------+
                  | INTERPRETACIÓN DE INTERACCIÓN               |
                  | GazeZones.zone_at(x,y) + DwellTracker       |
                  | -> zona activa, progreso, trigger (clic)    |
                  +----------------------+----------------------+
                                         |
         +-------------------------------+-------------------------------+
         |                               |                               |
         v                               v                               v
+-----------------------+   +---------------------------+   +---------------------------+
| ACTUADOR CURSOR (PC)  |   | SALIDA VISUAL             |   | SALIDA AUDIO (WEB)        |
| move_mouse(x,y)       |   | Pygame / overlay OpenCV   |   | SpeechSynthesis + beep    |
| Win32 / X11 / Quartz  |   | zonas, barras, menús      |   | (Servicio de llamada)     |
+-----------------------+   +---------------------------+   +---------------------------+
         \                               |                               /
          \                              |                              /
           v                             v                             v
                  +---------------------------------------------+
                  | REGISTRO / SALIDA DE DATOS                  |
                  | SessionStore: CSV, JSON, heatmap, eventos  |
                  | calibración/zonas reutilizables             |
                  +---------------------------------------------+
```

## Librerías y justificación

### Lenguaje: Python

Se eligió **Python** porque integra de forma directa el pipeline completo del proyecto: captura de video, visión por computadora, estimación de mirada, UI de escritorio/web y persistencia de datos. Además, EyeGestures v4 expone su API en Python y el equipo puede prototipar rápido manteniendo compatibilidad multiplataforma.

### Librerías principales

| Librería | Rol en el proyecto | Justificación |
|---|---|---|
| `eyeGestures` (v4) | Estimación de mirada y calibración (`EyeGestures_v4.step`, `calibration_radius`, reutilización de puntos). | Es el núcleo de eye-tracking; abstrae el modelo/motor de inferencia y entrega coordenadas de mirada en tiempo real. |
| `opencv-python` (`cv2`) | Captura de cámara, conversión de color, flip, Haar Cascade, dibujo de overlays. | Estándar práctico para procesamiento de video en tiempo real y preprocesamiento de frames. |
| `mediapipe` | Detección de landmarks faciales para el modo cabeza/nariz (`FaceLandmarker`). | Permite una entrada alternativa robusta sin hardware extra, útil con lentes o baja estabilidad de mirada. |
| `numpy` | Cálculos numéricos (heatmap, arreglos, manejo de imagen). | Eficiente y compatible con OpenCV/Matplotlib para operaciones numéricas. |
| `pygame` | UI de escritorio en tiempo real y minijuegos. | Facilita renderizado rápido de zonas, HUD y escenas interactivas fullscreen. |
| `tkinter` / `ttk` | Lanzador de escritorio (`main.py`, `src/__init__.py`). | Viene con Python y resuelve una GUI nativa simple para iniciar modos y utilidades. |
| `matplotlib` | Generación de `heatmap.png` de sesión. | Visualización clara de densidad de mirada para análisis posterior. |
| `streamlit` | Demo web y paneles de configuración/docente. | Permite publicar una interfaz web interactiva rápidamente en Python. |
| `streamlit-webrtc` | Recepción de video WebRTC en navegador. | Integra streaming de cámara en tiempo real dentro de Streamlit. |
| `av` (PyAV) | Conversión de frames WebRTC (`VideoFrame` <-> ndarray). | Puente eficiente entre WebRTC y procesamiento con OpenCV/NumPy. |
| `Pillow` (`PIL`) | Carga de imagen de fondo en la GUI Tk. | Manejo sencillo de imágenes para interfaz de escritorio. |
| `pytest` | Pruebas automatizadas (`tests/`). | Valida lógica (zonas/dwell/juegos/aprendizaje/rostro) sin depender de cámara real. |
| Stdlib (`csv`, `json`, `time`, `os`, `ctypes`, `subprocess`) | Persistencia, tiempo, rutas, control de cursor/procesos multiplataforma. | Reduce dependencias externas y facilita portabilidad. |

> Nota: `requirements.txt` de la raíz instala la demo web (`-r web/requirements.txt`). Para escritorio/minijuegos también se requieren `pygame`, `matplotlib` y `Pillow`.

## Funcionalidades (resumen)

- Seguimiento por **ojos** (EyeGestures v4) o **cabeza/nariz** (MediaPipe).
- Calibración guiada y reutilización de calibración/zonas.
- **Gaze Zones + Dwell** para interacción tolerante a error.
- Minijuegos: Topo, Memoria, Quiz, Atrapa (ojos/cabeza/mouse).
- Demo web con menú, tablero de comunicación con voz y quiz docente.
- Registro de sesiones, CSV/JSON y mapa de calor.

## Requisitos

- **Python 3.13+** (requerido por EyeGestures v4).
- Cámara web.
- Navegador con WebRTC para demo web (Chrome/Edge/Firefox/Safari reciente).
- En Linux puede requerirse `python3-tk` para la GUI Tk.

## Instalación

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
```

Para app de escritorio/minijuegos:

```bash
pip install pygame matplotlib Pillow
```

## Ejecución

```bash
python main.py              # App de escritorio
python minijuegos.py        # Minijuegos (ojos/cabeza/mouse)
streamlit run web/app.py    # Demo web
```

Opciones útiles:

```bash
python minijuegos.py --input mouse
python minijuegos.py --game topo
python minijuegos.py --help
```

## Uso rápido

1. Abrir la app y permitir acceso a cámara.
2. Calibrar (ojos: mirar punto azul; cabeza: apuntar nariz a 5 objetivos).
3. Mirar una zona y mantenerla durante el *dwell* para activar la acción.

## Estructura del proyecto

```text
main.py                  App de escritorio (Tkinter)
minijuegos.py            Lanzador de minijuegos
src/
  v4_runtime.py          Calibración + seguimiento EyeGestures v4
  gaze_zones.py          Zonas de mirada y DwellTracker
  session_store.py       Sesiones, CSV, JSON y heatmap
  face_check.py          Verificación de rostro en cámara
  platform_utils.py      Mouse/pantalla/procesos multiplataforma
  minigames/             Juegos y fuentes de entrada (ojos/cabeza/mouse)
web/
  app.py                 Demo web Streamlit + WebRTC
  arcade.py              Menú/juegos/tablero en overlay de video
  nose_tracker.py        Seguimiento por nariz para web
tests/                   Pruebas automatizadas
```

## Pruebas

```bash
python -m pytest tests -q
```

## Despliegue web

- `requirements.txt` (raíz): dependencias web.
- `packages.txt`: libs del sistema para OpenCV/MediaPipe (`libgl1`, `libglib2.0-0`, etc.).
- Entrada: `web/app.py`.

## Créditos y licencia

- Eye tracking: [EyeGestures](https://github.com/NativeSensors/EyeGestures) (NativeSensors).
- Landmarks faciales: [MediaPipe](https://mediapipe.dev/).
- Licencia: **GPL-3.0** (ver [LICENSE](LICENSE)).
