"""SickCapture contra un servidor HTTP falso que responde como la PIM60 (/LiveImage.jpg)."""

import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from camera_publisher import CameraPublisher  # noqa: E402
from sick_camera import SickCapture  # noqa: E402

GRIS_640 = cv2.imencode(".jpg", np.full((480, 640), 128, np.uint8))[1].tobytes()
VACIA = cv2.imencode(".jpg", np.zeros((8, 8), np.uint8))[1].tobytes()  # "empty image" del manual


def servidor(respuesta: bytes):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/LiveImage.jpg":  # la PIM60 distingue mayúsculas
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(respuesta)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def test_lee_imagen_monocroma_como_bgr():
    srv, url = servidor(GRIS_640)
    try:
        cap = SickCapture(url + "/")
        assert cap.isOpened()
        ok, frame = cap.read()
        assert ok and frame.shape == (480, 640, 3)
        assert cap.get(cv2.CAP_PROP_FRAME_WIDTH) == 640
    finally:
        srv.shutdown()


def test_imagen_vacia_es_fallo():
    srv, url = servidor(VACIA)
    try:
        assert not SickCapture(url).isOpened()
    finally:
        srv.shutdown()


def test_camara_apagada_no_abre_y_el_publicador_da_error_claro():
    cap = SickCapture("http://127.0.0.1:9", timeout=0.5)
    assert not cap.isOpened() and cap.read() == (False, None)
    pub = CameraPublisher("http://127.0.0.1:9", make_processor=lambda: (lambda f: None), label="t")
    try:
        pub.subscribe()
        raise AssertionError("debió fallar")
    except RuntimeError as exc:
        assert "127.0.0.1:9" in str(exc)


def test_publicador_entrega_cuadros_de_la_sick():
    srv, url = servidor(GRIS_640)
    vistos = []
    pub = CameraPublisher(url, make_processor=lambda: vistos.append, label="t")
    try:
        pub.subscribe()
        jpeg = next(pub.stream_frames())
        assert jpeg.startswith(b"--frame") and vistos[0].shape == (480, 640, 3)
    finally:
        pub.unsubscribe()
        srv.shutdown()
