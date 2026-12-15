"""Demo web (Streamlit) del control ocular con eyeGestures v4.

Usa WebRTC para recibir el video continuo de la webcam del navegador,
calibra la mirada (ojos) o la cabeza (nariz) y, al terminar, muestra un
menu de minijuegos que se juega mirando las zonas de la pantalla. Todo se
dibuja sobre el video en tiempo real (equivalente a la app de escritorio).
No mueve el cursor real: es una demo visual.
"""

import functools
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import av
import cv2
import streamlit as st
import streamlit.components.v1 as components
from streamlit_webrtc import VideoProcessorBase, webrtc_streamer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

for _entry in ("", ROOT, os.getcwd()):
    while _entry in sys.path:
        sys.path.remove(_entry)

RTC_CONFIGURATION = {
    "iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]
}

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)

MODEL_MIN_BYTES = 100_000

VOICE_BRIDGE_HTML = """
<script>
(function () {
  var seq = __SEQ__;
  var phrase = __PHRASE__;
  var active = __ACTIVE__;
  var tick = "__TICK__";
  var repeatMs = __REPEAT_MS__;
  var host = window.parent;
  var synth = null;
  var Utterance = null;
  try {
    synth = host.speechSynthesis;
    Utterance = host.SpeechSynthesisUtterance;
  } catch (err) {
    host = window;
    synth = window.speechSynthesis;
    Utterance = window.SpeechSynthesisUtterance;
  }
  var state = host.__servicioLlamada || (host.__servicioLlamada = {
    seq: null, phrase: "", timer: null, watchdog: null, lastSeen: 0, active: false
  });
  state.lastSeen = Date.now();
  state.active = active;

  function stop() {
    if (state.timer !== null) {
      host.clearInterval(state.timer);
      state.timer = null;
    }
    try { synth.cancel(); } catch (err) {}
  }

  if (!host.__servicioLlamadaSpeak) {
    try {
      var engineCode = [
        "var state = window.__servicioLlamada;",
        "if (!state || !state.active || !state.phrase) { return; }",
        "var synth = window.speechSynthesis;",
        "var Utterance = window.SpeechSynthesisUtterance;",
        "function beep() {",
        "  try {",
        "    var Ctx = window.AudioContext || window.webkitAudioContext;",
        "    if (!Ctx) { return; }",
        "    var ctx = window.__servicioLlamadaAudio;",
        "    if (!ctx) { ctx = window.__servicioLlamadaAudio = new Ctx(); }",
        "    if (ctx.state === 'suspended') { ctx.resume(); }",
        "    var osc = ctx.createOscillator();",
        "    var gain = ctx.createGain();",
        "    osc.type = 'sine';",
        "    osc.frequency.value = 880;",
        "    gain.gain.setValueAtTime(0.0001, ctx.currentTime);",
        "    gain.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + 0.02);",
        "    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.4);",
        "    osc.connect(gain);",
        "    gain.connect(ctx.destination);",
        "    osc.start();",
        "    osc.stop(ctx.currentTime + 0.45);",
        "  } catch (err) {}",
        "}",
        "if (!synth || !Utterance) { beep(); return; }",
        "var voices = [];",
        "try { voices = synth.getVoices() || []; } catch (err) {}",
        "if (!voices.length) { beep(); return; }",
        "var voice = null;",
        "for (var i = 0; i < voices.length; i += 1) {",
        "  if (/^es/i.test(voices[i].lang || '')) { voice = voices[i]; break; }",
        "}",
        "if (!voice) { beep(); }",
        "try {",
        "  synth.cancel();",
        "  var utterance = new Utterance(state.phrase);",
        "  utterance.lang = voice ? voice.lang : 'es-ES';",
        "  if (voice) { utterance.voice = voice; }",
        "  utterance.rate = 0.95;",
        "  utterance.pitch = 1.0;",
        "  utterance.volume = 1.0;",
        "  synth.speak(utterance);",
        "} catch (err) { beep(); }"
      ].join("\\n");
      host.__servicioLlamadaSpeak = new host.Function(engineCode);
    } catch (err) {
      host.__servicioLlamadaSpeak = function () {
        if (!state.active || !state.phrase) { return; }
        try { synth.cancel(); } catch (ignore) {}
        try {
          var utterance = new Utterance(state.phrase);
          utterance.lang = "es-ES";
          synth.speak(utterance);
        } catch (ignore) {}
      };
    }
  }

  if (!host.__servicioLlamadaWatchdog) {
    try {
      host.__servicioLlamadaWatchdog = new host.Function([
        "var state = window.__servicioLlamada;",
        "if (!state || !state.active) { return; }",
        "if (Date.now() - state.lastSeen <= 6000) { return; }",
        "if (state.timer !== null) { window.clearInterval(state.timer); state.timer = null; }",
        "try { window.speechSynthesis.cancel(); } catch (err) {}",
        "state.seq = null;",
        "state.active = false;"
      ].join("\\n"));
    } catch (err) {
      host.__servicioLlamadaWatchdog = function () {};
    }
  }
  if (state.watchdog === null) {
    state.watchdog = host.setInterval("window.__servicioLlamadaWatchdog()", 1000);
  }

  if (!active) {
    stop();
    state.seq = null;
    state.phrase = "";
    state.active = false;
    return;
  }
  if (state.seq !== seq) {
    stop();
    state.seq = seq;
    state.phrase = phrase;
    state.active = true;
    host.__servicioLlamadaSpeak();
    state.timer = host.setInterval("window.__servicioLlamadaSpeak()", repeatMs);
  } else {
    state.phrase = phrase;
    state.active = true;
    if (state.timer === null) {
      host.__servicioLlamadaSpeak();
      state.timer = host.setInterval("window.__servicioLlamadaSpeak()", repeatMs);
    }
  }
})();
</script>
"""


def _load_module(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


gz = _load_module("gaze_zones", os.path.join("..", "src", "gaze_zones.py"))
nose = _load_module("nose_tracker", "nose_tracker.py")
arcade = _load_module("web_arcade", "arcade.py")
core_mg, games_mg = arcade.load_minigames(os.path.join(ROOT, "src"))
from minigames.learning_game import LearningGame as LearningGameMG  # noqa: E402

learning_panel = _load_module(
    "web_learning_panel", os.path.join(ROOT, "web", "learning_panel.py")
)
choice_panel = _load_module(
    "web_choice_panel", os.path.join(ROOT, "web", "choice_panel.py")
)
intro = _load_module("web_intro", "intro.py")

from eyeGestures import EyeGestures_v4


def _ensure_face_model():
    cache_dir = Path(tempfile.gettempdir()) / "eyegestures"
    cache_dir.mkdir(parents=True, exist_ok=True)
    model_path = cache_dir / "face_landmarker.task"
    try:
        size = model_path.stat().st_size
    except OSError:
        size = 0
    if size < MODEL_MIN_BYTES:
        tmp_path = cache_dir / f"face_landmarker-{os.getpid()}-{time.monotonic_ns()}.tmp"
        try:
            with urllib.request.urlopen(FACE_MODEL_URL, timeout=30) as response:
                with open(tmp_path, "wb") as handle:
                    shutil.copyfileobj(response, handle)
            if tmp_path.stat().st_size < MODEL_MIN_BYTES:
                raise RuntimeError("La descarga del modelo quedo incompleta")
            os.replace(tmp_path, model_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    os.environ["EYEGESTURES_FACE_LANDMARKER_MODEL"] = str(model_path)
    return model_path


def _draw_text(frame, text, color, y=50):
    cv2.putText(
        frame,
        text,
        (20, y),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        color,
        2,
        cv2.LINE_AA,
    )


def _draw_calibration(frame, calib_point, progress=None, hint=None):
    out = frame.copy()
    accent = (219, 152, 52)
    _draw_text(out, hint or "Calibrando: mira el circulo azul", accent)
    if progress is not None:
        _draw_text(out, f"Calibrando... {progress * 100:.0f}%", accent, y=85)
        cv2.rectangle(out, (20, 100), (20 + int(300 * progress), 110), accent, -1)
    if calib_point is None:
        return out
    cx, cy = int(calib_point[0]), int(calib_point[1])
    if progress is not None:
        cv2.ellipse(
            out,
            (cx, cy),
            (36, 36),
            -90,
            0,
            int(360 * min(1.0, max(0.0, progress))),
            accent,
            4,
        )
    cv2.circle(out, (cx, cy), 30, accent, 4)
    cv2.circle(out, (cx, cy), 6, (245, 240, 235), -1)
    return out


class GazeProcessor(VideoProcessorBase):
    def __init__(self, mode, initial_activity=None):
        self.mode = mode
        self.activity = initial_activity
        self.gestures = None
        self.nose = None
        self.arcade = None
        self.calibrated = False
        self.request_menu = False
        self.request_choice = False
        self.learning_request = None
        self.error = None

    def _ensure_engine(self, width, height):
        if self.error is not None:
            return False
        try:
            if self.mode == "nariz":
                if self.nose is None:
                    self.nose = nose.NoseTracker(_ensure_face_model())
            elif self.gestures is None:
                _ensure_face_model()
                self.gestures = EyeGestures_v4()
            if self.arcade is None:
                self.arcade = arcade.Arcade(
                    gz,
                    core_mg,
                    games_mg,
                    width,
                    height,
                    learning_game_cls=LearningGameMG,
                )
            else:
                self.arcade.resize(width, height)
        except Exception as exc:
            self.error = str(exc)
            return False
        return True

    def on_ended(self):
        # streamlit-webrtc llama on_ended() sin argumentos (processor.on_ended).
        if self.arcade is not None:
            self.arcade.reset_state()
        if self.nose is not None:
            self.nose.close()
            self.nose = None
            self.calibrated = False
        self.learning_request = None

    def voice_state(self):
        """Frase activa del Servicio de llamada para el puente de voz."""
        if self.arcade is None:
            return 0, "", False
        return self.arcade.voice_state()

    def start_learning(self, questions, student=None, data_dir=None):
        """Pide al hilo de video que cambie al cuestionario del docente."""
        self.learning_request = (questions, student, data_dir)

    def __del__(self):
        try:
            if self.nose is not None:
                self.nose.close()
        except Exception:
            pass

    # Por si las moscas tenias algun tipo de issue con el calibrado, miralo aquí
    def _process(self, img, width, height):
        if self.mode == "nariz":
            point, calibrating, calib_point, progress, face = self.nose.read(
                img, width, height
            )
            if face and not calibrating and point is None and progress is not None and progress >= 1.0:
                calibrating = True
            hint = nose.CALIBRATION_HINT
        else:
            point, calibrating, calib_point = self.gestures.step(img, width, height)
            progress, hint = None, None

        if calibrating:
            return _draw_calibration(img, calib_point, progress, hint)
        if point is None:
            out = img.copy()
            _draw_text(out, "No se detecta rostro", (0, 0, 255))
            return out
        if not self.calibrated:
            self.calibrated = True
            if self.activity is None:
                # Sin actividad fijada, la mirada aún debe elegirla.
                self.arcade.show_choice()
            elif self.activity != "quiz_config":
                # La portada ya decidió: se entra directo a su panel. Con el
                # quiz no se muestra el menú clásico: su panel está abajo.
                self.arcade.reset_state()
        if self.learning_request is not None:
            request, self.learning_request = self.learning_request, None
            self.arcade.start_learning(*request)
        espera = choice_panel.mensaje_video(
            self.activity, getattr(self.arcade, "learning_active", False)
        )
        if espera is not None:
            out = img.copy()
            _draw_text(out, espera[0], (0, 200, 0))
            _draw_text(out, espera[1], (200, 200, 200), y=85)
            return out
        gaze_point = (float(point[0]), float(point[1]))
        now = time.monotonic()
        self.arcade.step(gaze_point, now)
        return self.arcade.draw(img, gaze_point, now)

    def recv(self, frame):
        img = frame.to_ndarray(format="bgr24")
        height, width = img.shape[:2]

        img = cv2.flip(img, 1)

        if not self._ensure_engine(width, height):
            out = img.copy()
            _draw_text(out, f"Error: {self.error}", (0, 0, 255))
            return av.VideoFrame.from_ndarray(out, format="bgr24")

        try:
            if self.request_menu:
                self.request_menu = False
                self.arcade.reset_state()
            if self.request_choice:
                self.request_choice = False
                self.arcade.show_choice()
            out = self._process(img, width, height)
        except Exception as exc:
            out = img.copy()
            _draw_text(out, f"Error de procesamiento: {type(exc).__name__}", (0, 0, 255))

        return av.VideoFrame.from_ndarray(out, format="bgr24")


VOICE_UNLOCK_HTML = """
<button id="voice-unlock" style="padding:6px 12px;border-radius:8px;border:1px solid #4b5563;
  background:#1f2937;color:#f9fafb;font-size:14px;cursor:pointer;">
  Activar voz (una vez)
</button>
<span id="voice-unlock-state" style="margin-left:10px;color:#9ca3af;font-size:13px;"></span>
<script>
(function () {
  var host = window.parent;
  var button = document.getElementById("voice-unlock");
  var state = document.getElementById("voice-unlock-state");
  button.addEventListener("click", function () {
    var ok = false;
    try {
      var synth = host.speechSynthesis;
      var Utterance = host.SpeechSynthesisUtterance;
      if (synth && Utterance) {
        var utterance = new Utterance(" ");
        utterance.volume = 0;
        synth.speak(utterance);
        ok = true;
      }
    } catch (err) {}
    try {
      var Ctx = host.AudioContext || host.webkitAudioContext;
      if (Ctx) {
        var ctx = host.__servicioLlamadaAudio;
        if (!ctx) { ctx = host.__servicioLlamadaAudio = new Ctx(); }
        if (ctx.state === "suspended") { ctx.resume(); }
        ok = true;
      }
    } catch (err) {}
    state.textContent = ok
      ? "Voz activada para este navegador."
      : "No se pudo activar la voz.";
  });
})();
</script>
"""


@st.fragment
def _voice_activation():
    """Desbloquea el audio del navegador con un clic (Safari/Chrome)."""
    # El clic debe ocurrir dentro del iframe para que el navegador lo cuente
    # como gesto de usuario al hablar con el sintetizador de la pagina.
    _embed_html(VOICE_UNLOCK_HTML, height=56)


def _embed_html(html, height=1):
    """Embebe HTML ejecutable; usa la API nueva si esta disponible."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:
        components.html(html, height=height)


@st.fragment(run_every=0.75)
def _voice_bridge(stream):
    """Puente servidor -> navegador para la voz del Servicio de llamada."""
    seq, phrase, active = 0, "", False
    processor = getattr(stream, "video_processor", None)
    if processor is not None:
        try:
            seq, phrase, active = processor.voice_state()
        except Exception:
            seq, phrase, active = 0, "", False
    html = (
        VOICE_BRIDGE_HTML.replace("__SEQ__", str(int(seq)))
        .replace("__PHRASE__", json.dumps(phrase))
        .replace("__ACTIVE__", "true" if active else "false")
        .replace("__TICK__", f"{time.monotonic():.6f}")
        .replace("__REPEAT_MS__", "3000")
    )
    _embed_html(html)


def main():
    st.set_page_config(
        page_title=intro.TITULO,
        page_icon="👁",
        layout="wide",
    )
    if not st.session_state.get("empezar"):
        perfil = st.query_params.get("perfil")
        if intro.es_perfil(perfil):
            # Recarga o redespliegue con el perfil en la URL: se entra directo
            # a su panel en vez de volver a la portada.
            st.session_state["empezar"] = True
            st.session_state["activity"] = perfil
        else:
            # Portada: el tutor elige el perfil antes de encender la cámara.
            intro.render()
            return

    # La actividad de la portada se fija antes de crear el video: así el
    # procesador nace sabiendo a dónde ir y no pasa por la pantalla de
    # elección al terminar de calibrar (eso producía un parpadeo de 1 s).
    pendiente = st.session_state.get("actividad_inicial")
    if pendiente is not None and st.session_state.get("activity") is None:
        st.session_state["activity"] = pendiente
        st.session_state.pop("actividad_inicial", None)

    st.title("Control ocular")
    st.caption(
        "Seguimiento continuo con la webcam del navegador. Calibra mirando el "
        "punto (ojos) o apuntando con la nariz (cabeza); al terminar entras "
        "directo a la actividad elegida, que se maneja mirando el video."
    )

    with st.sidebar:
        st.header("Configuracion")
        mode_label = st.radio(
            "Modo de seguimiento",
            ["Ojos (eyeGestures)", "Nariz (cabeza)"],
            index=1,
        )
        if st.button("Reiniciar calibracion"):
            st.session_state["reset_count"] = st.session_state.get("reset_count", 0) + 1
        if mode_label.startswith("Nariz"):
            st.caption(
                "Calibracion de nariz: apunta con la nariz al circulo azul "
                "(centro, izquierda, derecha, arriba, abajo). ~10 s."
            )
        else:
            st.caption("Calibracion de ojos: mira el circulo azul hasta que termine.")
        st.caption(
            "Tras calibrar entras a la actividad elegida en la portada; su "
            "panel se usa con el mouse."
        )
        st.caption(
            "Si hay varias camaras, elige la externa en 'SELECT DEVICE' "
            "dentro del recuadro de video."
        )
        st.caption(
            "La voz del Servicio de llamada usa el sintetizador del navegador "
            "(espanol) y repite la frase cada 3 s hasta que mires "
            "'Desactivar llamada'. Al activarla puedes apartar la mirada."
        )
        st.caption(
            "Sistema de aprendizaje: elige la actividad debajo del video. El "
            "docente configura el quiz con el mouse y el alumno lo responde "
            "mirando una tarjeta."
        )
        _voice_activation()
        st.caption("Cambiar de modo reinicia el video y la calibracion.")

    mode = "nariz" if mode_label.startswith("Nariz") else "ojos"
    reset_count = st.session_state.get("reset_count", 0)

    choice_panel.render_status()

    with st.container(key=choice_panel.VIDEO_KEY):
        stream = webrtc_streamer(
            key=f"gaze-{mode}-{reset_count}",
            video_processor_factory=functools.partial(
                GazeProcessor,
                mode,
                initial_activity=st.session_state.get("activity"),
            ),
            rtc_configuration=RTC_CONFIGURATION,
            media_stream_constraints={"video": True, "audio": False},
            async_processing=True,
        )

    # Guarda cámara y calibración ANTES de decidir el CSS: sin esto el estilo
    # del video llegaría un run tarde. No pinta nada, así que no altera la
    # estructura anterior al componente.
    choice_panel.sincronizar_video(stream)

    # El estilo va siempre detrás del video y siempre presente: cambiar la
    # estructura anterior al componente lo remonta y tumba la calibración.
    st.markdown(
        choice_panel.video_css(choice_panel.ocultar_ahora()),
        unsafe_allow_html=True,
    )

    with st.sidebar:
        playing = getattr(stream.state, "playing", False)
        if st.button("Volver al menu", disabled=not playing):
            processor = stream.video_processor
            if processor is not None:
                processor.request_menu = True
        st.caption("Vuelve al menu sin recalibrar (util en Topo o Atrapa).")

    st.divider()
    choice_panel.render(stream, learning_panel)

    _voice_bridge(stream)

    st.caption(
        "El procesamiento corre en el servidor de Streamlit. Para mover el "
        "cursor real de tu PC usa la app de escritorio (main.py)."
    )


if __name__ == "__main__":
    main()
