"""Cámara SICK Inspector PIM60 (VSPM-6F2113) como fuente de cuadros, por su Web API.

La PIM60 no es una cámara USB: es un sensor de visión con servidor web propio. Cada GET a
http://<ip>/LiveImage.jpg devuelve un JPEG (monocromo, 640x480) — Reference Manual PIM60 ver 2.0,
sección 3.2.1. Esta clase imita lo que CameraPublisher usa de cv2.VideoCapture (isOpened, read,
release, get, set, getBackendName) para que el resto de la celda no cambie.

Límites que dice el manual:
  - Sin imagen viva mientras SOPAS ET está conectado a la cámara: aquí cuenta como cuadro fallido
    y el vigilante de celda_agent reintenta cada 5 s.
  - Si no hay imagen, la cámara manda un JPEG vacío más chico que uno normal: también es fallo.
  - Las URL distinguen mayúsculas: /LiveImage.jpg tal cual.
"""

import urllib.request

import cv2
import numpy as np

LADO_MINIMO = 100  # px; el "JPEG vacío" de la PIM60 es más chico que esto (el normal es 640x480)


class SickCapture:
    def __init__(self, url: str, timeout: float = 2.0):
        # url = base de la cámara, p. ej. http://192.168.1.110
        self._url = url.rstrip("/") + "/LiveImage.jpg"
        self._timeout = timeout
        self._size = (0, 0)
        self._abierta = self.read()[0]  # una imagen de prueba: si no llega, isOpened() da False

    def isOpened(self) -> bool:
        return self._abierta

    def read(self):
        try:
            with urllib.request.urlopen(self._url, timeout=self._timeout) as resp:
                datos = resp.read()
        except OSError:  # incluye URLError, timeout y conexión rechazada
            return False, None
        frame = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)  # gris -> 3 canales
        if frame is None or min(frame.shape[:2]) < LADO_MINIMO:
            return False, None
        self._size = (frame.shape[1], frame.shape[0])
        return True, frame

    def get(self, prop) -> float:
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            return float(self._size[0])
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            return float(self._size[1])
        return 0.0

    def set(self, prop, value) -> bool:
        return False  # resolución y formato se fijan en la cámara (SOPAS), no desde aquí

    def getBackendName(self) -> str:
        return "SICK-HTTP"

    def release(self) -> None:
        self._abierta = False
