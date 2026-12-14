import os
import cv2
import numpy as np
from eyeGestures.utils import VideoCapture
# --- helper: open video source robustly and set resolution ---
def open_video_source(source):
    # source: int index or path/URL
    try:
        src = int(source)
    except Exception:
        src = source
    cap_local = VideoCapture(src)
    return cap_local

# --- helper: ensure a face is detected in at least `threshold` fraction of `frames` frames ---
def ensure_face_present(cap_obj, frames=30, threshold=0.8, min_face_ratio=0.01, preview=False):
    haarcascades_dir = getattr(cv2, "data", None)
    haarcascades_dir = getattr(haarcascades_dir, "haarcascades", None) if haarcascades_dir else None
    if haarcascades_dir:
        cascade_path = os.path.join(haarcascades_dir, "haarcascade_frontalface_default.xml")
    else:
        cascade_path = os.path.join(
            os.path.dirname(cv2.__file__), "data", "haarcascade_frontalface_default.xml"
        )
    face_cascade = cv2.CascadeClassifier(cascade_path)
    detections = 0
    total = 0
    frame_count = 0
    close_count = 0

    size_history = []
    while frame_count < frames: 
        ret, f = cap_obj.read()
        if not ret or f is None:
            break  # evita un bucle infinito si la cámara deja de entregar frames

        gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
        )
        frame_count += 1
        total += 1
        near_confirmed = False

        direction = "No reading"
        if len(faces) > 0:
            detections += 1
            x, y, w, h = max(faces, key=lambda r: r[2] * r[3])

            face_ratio = (w * h) / (f.shape[0] * f.shape[1])

            if face_ratio >= min_face_ratio:
                close_count += 1
                direction = f"Verificando cercanía: {close_count}/{frames}"
            else:
                close_count = 0
                direction = "Acércate"

            near_confirmed = close_count >= frames

        else:
            close_count = 0

        if preview:
            shown = f.copy()
            for (x, y, w, h) in faces:
                cv2.rectangle(shown, (x, y), (x + w, y + h), (0, 255, 0), 2)
            cv2.putText(
                shown,
                f"{direction}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (0, 255, 0),
                2,
            )
            cv2.imshow("Face check (q to quit)", shown)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    frac = detections / float(total) if total > 0 else 0.0
    return frac >= threshold, frac, detections, total


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Check that a face is detected in the camera feed.")
    parser.add_argument("--show", action="store_true", help="show a live preview window")
    parser.add_argument("--frames", type=int, default=40)
    parser.add_argument("--threshold", type=float, default=0.9)
    parser.add_argument("--source", default="0")
    args = parser.parse_args()

    cap = open_video_source(args.source)
    print(f"[face_check] frames={args.frames} threshold={args.threshold}")
    ok, frac, dets, tot = ensure_face_present(
        cap, frames=args.frames, threshold=args.threshold, preview=args.show
    )
    print(f"[face_check] detections={dets}/{tot} frac={frac:.2f} ok={ok}")
    if args.show:
        cv2.destroyAllWindows()
    cap.close()
    raise SystemExit(0 if ok else 2)


if __name__ == "__main__":
    main()
