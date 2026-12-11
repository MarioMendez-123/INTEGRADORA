"""Aether Vivo: el carrito que ve, recuerda y se mueve solo, con Lumina visible desde varios dispositivos.

Un solo proceso, dueño de la cámara:
  - personas con puntos del cuerpo (yolo11n-pose + seguimiento ByteTrack) -> gestos, mirar, seguir
  - objetos comunes (yolo11s, COCO) y del laboratorio (YOLOE con objetos_lab.txt), con seguimiento
  - profundidad métrica (Depth Anything V2 Metric Indoor Small) -> obstáculos sin sensores de distancia
  - memoria de objetos, odometría, comportamientos (cerebro.py) y frases de Lumina
  - página /ver para muchos dispositivos (QR) y control con código de 4 dígitos
  - para Lumina (backend/vivo_puente.py): video con recuadros en :8781/stream.mjpg, /estado.json y /orden (solo local)

Las ruedas se mueven por el mismo canal que el teléfono: ws://127.0.0.1:8770/ws-control del simulador
(sim/servidor.py --esp32 /dev/ttyUSB0 --host 0.0.0.0). Ahí siguen los topes de velocidad, el relleno de MAN
y el STOP al desconectarse. Un STOP o el joystick del teléfono bloquea al piloto automático.

Uso (en la Jetson, con el venv del backend):
  python edge/vivo/vivo.py --exportar          # una vez: baja los modelos a edge/vivo/modelos y los pasa a TensorRT
  python edge/vivo/vivo.py                     # corre; imprime la URL para ver y el código de control
  python edge/vivo/vivo.py --camara foto.jpg --sin-ruedas   # prueba sin cámara ni carrito
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import pathlib
import random
import re
import socket
import sys
import threading
import time
import unicodedata
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.http11 import Response

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import cerebro as cb  # noqa: E402

MODELOS = AQUI / "modelos"
DATOS = AQUI / "datos"
REPO_PROF = "depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf"


# ---------------------------------------------------------------------------------------------- cámara
class Camara(threading.Thread):
    """Lee sin parar y guarda solo el último cuadro. Si la cámara se cae, la reabre cada segundo."""

    def __init__(self, fuente: str, ancho: int, alto: int):
        super().__init__(daemon=True)
        self.fuente, self.ancho, self.alto = fuente, ancho, alto
        self.cuadro, self.t = None, 0.0
        self.n = 0

    def _abrir(self):
        if pathlib.Path(self.fuente).suffix.lower() in (".jpg", ".jpeg", ".png"):
            return None
        src = int(self.fuente) if self.fuente.isdigit() else self.fuente
        cap = cv2.VideoCapture(src, cv2.CAP_V4L2) if isinstance(src, int) and sys.platform.startswith("linux") else cv2.VideoCapture(src)
        if isinstance(src, int):
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.ancho)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.alto)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def run(self):
        foto = cv2.imread(self.fuente) if pathlib.Path(self.fuente).suffix.lower() in (".jpg", ".jpeg", ".png") else None
        cap = None
        while True:
            if foto is not None:
                self.cuadro, self.t, self.n = foto, time.monotonic(), self.n + 1
                time.sleep(1 / 15)
                continue
            if cap is None or not cap.isOpened():
                cap = self._abrir()
                if not cap.isOpened():
                    time.sleep(1.0)
                    continue
            ok, c = cap.read()
            if not ok:
                if not str(self.fuente).isdigit() and cap.get(cv2.CAP_PROP_FRAME_COUNT) > 0:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)          # video de prueba: vuelve a empezar
                    continue
                cap.release()
                cap = None
                time.sleep(0.5)
                continue
            self.cuadro, self.t, self.n = c, time.monotonic(), self.n + 1
            if not str(self.fuente).isdigit():
                time.sleep(1 / 30)


# ---------------------------------------------------------------------------------------------- modelos
def _yolo(nombre: str, tarea: str):
    from ultralytics import YOLO
    eng, pt = MODELOS / f"{nombre}.engine", MODELOS / f"{nombre}.pt"
    if eng.exists():
        return YOLO(str(eng), task=tarea), eng.name
    MODELOS.mkdir(exist_ok=True)
    return YOLO(str(pt), task=tarea), pt.name + " (sin TensorRT)"


def _yoloe(lab: list[tuple[str, str]], libre: bool):
    """YOLOE con las clases de objetos_lab.txt (o sin lista: el modelo 'pf', miles de clases en inglés)."""
    from ultralytics import YOLO, YOLOE
    if libre:
        return YOLOE(str(MODELOS / "yoloe-11s-seg-pf.pt")), "yoloe-11s-seg-pf.pt (vocabulario libre)"
    nombres = [en for en, _ in lab]
    eng = MODELOS / "yoloe-11s-seg.engine"
    clases = MODELOS / "yoloe-11s-seg.clases.json"
    if eng.exists() and clases.exists() and json.loads(clases.read_text(encoding="utf-8")) == nombres:
        return YOLO(str(eng), task="segment"), eng.name
    m = YOLOE(str(MODELOS / "yoloe-11s-seg.pt"))
    _poner_clases(m, nombres)
    nota = " (sin TensorRT" + (": la lista cambió, corre --exportar)" if eng.exists() else ")")
    return m, "yoloe-11s-seg.pt" + nota


def _poner_clases(m, nombres):
    try:
        m.set_classes(nombres, m.get_text_pe(nombres))
    except (TypeError, AttributeError):
        m.set_classes(nombres)


class Profundidad:
    """Depth Anything V2 métrico de interiores: metros por pixel. Entrada chica (múltiplos de 14) para ir rápido."""

    def __init__(self, ancho: int = 448, alto: int = 252, a: float = 0.0, b: float = 1.0):
        import torch
        self.a_cal, self.b_cal = a, b
        from transformers import AutoModelForDepthEstimation
        self.torch, self.ancho, self.alto = torch, ancho, alto
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.float16 if self.dev == "cuda" else torch.float32
        self.m = AutoModelForDepthEstimation.from_pretrained(REPO_PROF).to(self.dev, self.dtype).eval()
        self.media = torch.tensor([0.485, 0.456, 0.406], device=self.dev).view(1, 3, 1, 1)
        self.desv = torch.tensor([0.229, 0.224, 0.225], device=self.dev).view(1, 3, 1, 1)

    def __call__(self, bgr):
        t = self.torch
        rgb = cv2.cvtColor(cv2.resize(bgr, (self.ancho, self.alto)), cv2.COLOR_BGR2RGB)
        x = t.from_numpy(rgb).to(self.dev).permute(2, 0, 1)[None].float() / 255.0
        x = ((x - self.media) / self.desv).to(self.dtype)
        with t.inference_mode():
            d = self.m(pixel_values=x).predicted_depth[0]
        return cb.corregir_profundidad(d.float().cpu().numpy(), self.a_cal, self.b_cal)


def exportar(args):
    """Baja los pesos a edge/vivo/modelos y los convierte a TensorRT FP16 (solo en la Jetson, tarda varios minutos)."""
    from ultralytics import YOLO, YOLOE
    MODELOS.mkdir(exist_ok=True)
    for nombre in ("yolo11n-pose", "yolo11s"):
        print(f"== {nombre}: exportando a TensorRT (imgsz {args.imgsz})...", flush=True)
        YOLO(str(MODELOS / f"{nombre}.pt")).export(format="engine", half=True, imgsz=args.imgsz, device=0)
    lab = cb.leer_objetos_lab((AQUI / "objetos_lab.txt").read_text(encoding="utf-8"))
    nombres = [en for en, _ in lab]
    print(f"== yoloe-11s-seg con {len(nombres)} clases del laboratorio...", flush=True)
    m = YOLOE(str(MODELOS / "yoloe-11s-seg.pt"))
    _poner_clases(m, nombres)
    m.export(format="engine", half=True, imgsz=args.imgsz, device=0)
    (MODELOS / "yoloe-11s-seg.clases.json").write_text(json.dumps(nombres), encoding="utf-8")
    print("== listo. La profundidad se baja sola de Hugging Face la primera vez que corre vivo.py.")


# ---------------------------------------------------------------------------------------------- visión
class Vision(threading.Thread):
    """Corre los modelos sobre el último cuadro y deja una 'foto' del mundo (self.snap) y el JPEG para las páginas."""

    def __init__(self, cam: Camara, args):
        super().__init__(daemon=True)
        self.cam, self.a = cam, args
        self.snap = {"id": 0, "t": 0.0, "t_proc": 0.0, "personas": [], "objs": [], "prof": None, "t_prof": 0.0}
        self.jpeg, self.jpeg_n, self.chico = None, 0, None
        self.modelos: dict[str, str] = {}
        self.ms: dict[str, float] = {}
        self.fps = 0.0
        self.lab = cb.leer_objetos_lab((AQUI / "objetos_lab.txt").read_text(encoding="utf-8"))
        self.lab_es = dict(self.lab)

    def _cargar(self):
        a = self.a
        cargas = [("pose", lambda: _yolo("yolo11n-pose", "pose"), True),
                  ("coco", lambda: _yolo("yolo11s", "detect"), not a.sin_coco),
                  ("lab", lambda: _yoloe(self.lab, a.lab_libre), not a.sin_lab),
                  ("prof", lambda: (Profundidad(a=a.prof_a, b=a.prof_b), REPO_PROF.split("/")[1] + f" (corrección a={a.prof_a} b={a.prof_b})"), not a.sin_profundidad)]
        m = {}
        for clave, f, usar in cargas:
            if not usar:
                self.modelos[clave] = "apagado"
                continue
            try:
                m[clave], self.modelos[clave] = f()
                print(f"[vivo] {clave}: {self.modelos[clave]}", flush=True)
            except Exception as ex:                              # sin ese modelo se sigue con los demás
                self.modelos[clave] = f"FALLA: {type(ex).__name__}: {str(ex)[:160]}"
                print(f"[vivo] {clave}: {self.modelos[clave]}", flush=True)
        return m

    def _medir(self, clave, t0):
        ms = (time.perf_counter() - t0) * 1000
        self.ms[clave] = round(0.8 * self.ms.get(clave, ms) + 0.2 * ms, 1)

    def run(self):
        m = self._cargar()
        a, k, visto, t_fps, n_fps = self.a, 0, -1, time.monotonic(), 0
        personas, objs_coco, objs_lab = [], [], []
        prof, t_prof = None, 0.0
        coco_ok = [i for i, n in getattr(m.get("coco"), "names", {}).items() if n != "person" and n not in cb.COCO_IGNORAR]
        kw = {"persist": True, "tracker": "bytetrack.yaml", "imgsz": a.imgsz, "verbose": False}
        while True:
            if self.cam.n == visto or self.cam.cuadro is None:
                time.sleep(0.003)
                continue
            visto, cuadro, t_cuadro = self.cam.n, self.cam.cuadro, self.cam.t
            k += 1
            try:
                if "pose" in m:
                    t0 = time.perf_counter()
                    r = m["pose"].track(cuadro, conf=0.45, classes=[0], **kw)[0]
                    self._medir("pose", t0)
                    personas = _personas(r)
                if "coco" in m and k % a.cada_coco == 0:
                    t0 = time.perf_counter()
                    r = m["coco"].track(cuadro, conf=0.40, classes=coco_ok, **kw)[0]
                    self._medir("coco", t0)
                    objs_coco = _objetos(r, lambda n: cb.COCO_ES.get(n, n), "coco")
                if "lab" in m and k % a.cada_lab == 1 % a.cada_lab:
                    t0 = time.perf_counter()
                    r = m["lab"].track(cuadro, conf=a.conf_lab, **kw)[0]
                    self._medir("lab", t0)
                    objs_lab = _objetos(r, lambda n: self.lab_es.get(n, n), "lab")
                if "prof" in m and k % a.cada_prof == 0:
                    t0 = time.perf_counter()
                    prof, t_prof = m["prof"](cuadro), t_cuadro
                    self._medir("prof", t0)
            except Exception as ex:
                print(f"[vivo] error de visión: {ex}", flush=True)
                time.sleep(0.2)
                continue
            self.snap = {"id": k, "t": t_cuadro, "t_proc": time.monotonic(), "personas": personas,
                         "objs": objs_coco + objs_lab, "prof": prof, "t_prof": t_prof}
            h, w = cuadro.shape[:2]
            chico = cv2.resize(cuadro, (640, int(640 * h / w)))
            ok, buf = cv2.imencode(".jpg", chico, [cv2.IMWRITE_JPEG_QUALITY, 70])
            if ok:
                self.jpeg, self.jpeg_n, self.chico = buf.tobytes(), k, chico
            n_fps += 1
            if time.monotonic() - t_fps >= 1.0:
                self.fps, n_fps, t_fps = round(n_fps / (time.monotonic() - t_fps), 1), 0, time.monotonic()


def _ids(r):
    b = r.boxes
    return b.id.int().tolist() if b.id is not None else [None] * len(b)


def _personas(r) -> list[dict]:
    if r.boxes is None or len(r.boxes) == 0:
        return []
    cajas = r.boxes.xyxyn.tolist()
    conf = r.boxes.conf.tolist()
    kp = r.keypoints
    xy = kp.xyn.tolist() if kp is not None else [[[0, 0]] * 17] * len(cajas)
    kc = kp.conf.tolist() if kp is not None and kp.conf is not None else [[0] * 17] * len(cajas)
    return [{"id": tid, "b": [round(v, 3) for v in caja], "c": round(c, 2),
             "kp": [[round(p[0], 3), round(p[1], 3), round(q, 2)] for p, q in zip(pts, cs)]}
            for tid, caja, c, pts, cs in zip(_ids(r), cajas, conf, xy, kc) if tid is not None]


def _objetos(r, etiqueta, fuente) -> list[dict]:
    if r.boxes is None or len(r.boxes) == 0:
        return []
    nombres = r.names
    return [{"id": tid, "et": etiqueta(nombres[int(cl)]), "c": round(c, 2), "b": [round(v, 3) for v in caja], "f": fuente}
            for tid, cl, c, caja in zip(_ids(r), r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxyn.tolist())]


def _prof_en_caja(prof, caja) -> float | None:
    """Profundidad típica dentro del centro de una caja (mediana del 40 % central)."""
    if prof is None:
        return None
    h, w = prof.shape
    x1, y1, x2, y2 = caja
    cx, cy, dx, dy = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) * 0.2, (y2 - y1) * 0.2
    zona = prof[max(0, int((cy - dy) * h)):max(1, int((cy + dy) * h)), max(0, int((cx - dx) * w)):max(1, int((cx + dx) * w))]
    return float(np.median(zona)) if zona.size else None


# ---------------------------------------------------------------------------------------------- video anotado (MJPEG)
ESQUELETO = [(5, 7), (7, 9), (6, 8), (8, 10), (5, 6), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (0, 5), (0, 6)]


def _ascii(s: str) -> str:
    """cv2.putText no dibuja acentos."""
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").replace("ñ", "n")


def anotar(img, snap, objetivo=None):
    """Dibuja recuadros, etiquetas y esqueletos (coordenadas normalizadas) sobre img, en su lugar."""
    h, w = img.shape[:2]

    def caja(b, color, texto):
        x1, y1, x2, y2 = int(b[0] * w), int(b[1] * h), int(b[2] * w), int(b[3] * h)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        (tw, th), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(img, (x1, max(0, y1 - th - 8)), (x1 + tw + 8, y1), color, -1)
        cv2.putText(img, texto, (x1 + 4, max(th + 2, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
    for o in snap["objs"]:
        if o["c"] >= 0.35:
            caja(o["b"], (59, 177, 255) if o["f"] == "lab" else (230, 214, 201), _ascii(f"{o['et']} {round(o['c'] * 100)}%"))
    for p in snap["personas"]:
        color = (132, 220, 61) if p["id"] == objetivo else (255, 209, 58)
        caja(p["b"], color, f"persona #{p['id']}")
        kp = p["kp"]
        for a, b in ESQUELETO:
            if kp[a][2] > 0.4 and kp[b][2] > 0.4:
                cv2.line(img, (int(kp[a][0] * w), int(kp[a][1] * h)), (int(kp[b][0] * w), int(kp[b][1] * h)), color, 2, cv2.LINE_AA)


class _MJPEG(BaseHTTPRequestHandler):
    """GET /stream.mjpg: el video con los recuadros dibujados. Lo usa el modo cámara de Lumina (backend/vivo_puente.py)
    para no abrir la cámara otra vez: la cámara es una sola y es de Vivo."""
    vivo = None

    def do_GET(self):
        if self.path.split("?")[0] != "/stream.mjpg":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        ult = -1
        try:
            while True:
                v = self.vivo.vision
                if v.jpeg_n == ult or v.chico is None:
                    time.sleep(0.02)
                    continue
                ult, img = v.jpeg_n, v.chico.copy()
                anotar(img, v.snap, self.vivo.comp.objetivo)
                ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if ok:
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n")
                time.sleep(1 / 12)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def log_message(self, *args):
        pass


def _plural(et: str, n: int) -> str:
    if n == 1:
        return cb.con_articulo(et)
    p, _, resto = et.partition(" ")
    p = p + ("s" if p[-1] in "aeiouáéíóú" else "es") if not p.endswith("s") else p
    return f"{n} {p}" + (" " + resto if resto else "")


def lo_que_veo(snap) -> str:
    cuenta: dict[str, int] = {}
    if snap["personas"]:
        cuenta["persona"] = len(snap["personas"])
    for o in snap["objs"]:
        if o["c"] >= 0.4:
            cuenta[o["et"]] = cuenta.get(o["et"], 0) + 1
    if not cuenta:
        return "Ahorita no veo nada que conozca."
    cosas = [_plural(et, n) for et, n in cuenta.items()]
    return "Veo " + (", ".join(cosas[:-1]) + " y " + cosas[-1] if len(cosas) > 1 else cosas[0]) + "."


# ---------------------------------------------------------------------------------------------- el carrito
class Vivo:
    def __init__(self, args):
        self.a = args
        DATOS.mkdir(exist_ok=True)
        self.cam = Camara(args.camara, args.ancho, args.alto)
        self.vision = Vision(self.cam, args)
        self.nar = cb.Narrador()
        self.comp = cb.Comportamiento(self.nar, vmax=args.vmax)
        self.gestos = cb.Gestos()
        self.mem = cb.Memoria()
        self.odo = cb.Odometria(**self._leer("odo.json", {}))
        self.ref_piso = self._leer("piso.json", None)
        self.comp.ruta = [tuple(p) for p in self._leer("ruta.json", [])]
        aj = self._leer("ajustes.json", {})
        self.gestos_mueven = bool(aj.get("gestos_mueven", True))     # pedido de Mario 7-dic: gestos activos de inicio
        self.d_alto = float(aj.get("d_alto", cb.D_ALTO))
        self.comp.d_seguir = float(aj.get("d_seguir", self.comp.d_seguir))
        self.programas = self._leer("programas.json", {})
        try:
            self.mem.de_json((DATOS / "memoria.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        self.codigo = args.codigo or f"{random.randint(0, 9999):04d}"
        self.srv = {"conectado": False, "modo": None, "paro_mv": None, "auto_bloqueado": False, "real": False}
        self.ws_srv = None
        self.estado_txt = "{}"
        self.pose = None
        self._ultimo_man = (0.0, 0.0)
        self._ult_snap = -1
        self._t_persona = -1e9
        self._dichos: set[str] = set()
        self.vfov = 2 * math.atan(math.tan(math.radians(args.hfov) / 2) * args.alto / args.ancho)
        self.hfov = math.radians(args.hfov)

    def _leer(self, nombre, defecto):
        try:
            return json.loads((DATOS / nombre).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return defecto

    def _guardar(self, nombre, valor):
        (DATOS / nombre).write_text(json.dumps(valor, ensure_ascii=False), encoding="utf-8")

    def _guardar_ajustes(self):
        self._guardar("ajustes.json", {"gestos_mueven": self.gestos_mueven, "d_alto": self.d_alto, "d_seguir": self.comp.d_seguir})

    # -------------------------------------------------------------------- canal con el simulador / ESP32
    async def canal_ruedas(self):
        if self.a.sin_ruedas:
            return
        while True:
            try:
                async with connect(self.a.control, open_timeout=3) as ws:
                    self.ws_srv = ws
                    self.srv["conectado"] = True
                    print(f"[vivo] conectado a las ruedas: {self.a.control}", flush=True)
                    # el tope de esta conexión en el simulador; el límite fino lo pone comp.vmax (y el VMAX del ESP32)
                    await ws.send(json.dumps({"accion": "vmax", "valor": self.a.vmax_tope}))
                    async for texto in ws:
                        m = json.loads(texto)
                        if m.get("tipo") == "estado":
                            self._estado_srv(m)
                        elif m.get("tipo") == "error" and "auto_bloqueado" not in m.get("texto", ""):
                            print(f"[vivo] el simulador dice: {m.get('texto')}", flush=True)
            except Exception as ex:
                if self.srv["conectado"]:
                    print(f"[vivo] se perdió el canal de ruedas ({ex}); reintento", flush=True)
            self.ws_srv, self.srv["conectado"] = None, False
            await asyncio.sleep(2)

    def _estado_srv(self, m):
        real = m.get("real") or {}
        self.srv.update(modo=m.get("modo"), paro_mv=real.get("paro_mv"), real=bool(real.get("disponible")),
                        auto_bloqueado=bool(m.get("auto_bloqueado")))
        if m.get("modo") == "dual" and m.get("odo"):
            sI, sD, rumbo = m["odo"]
            self.odo.actualizar(sI, sD, rumbo)
            self.pose = (self.odo.x, self.odo.y, self.odo.th)
        elif m.get("modo") == "sim" and m.get("sim"):          # sin ESP32 real: la pose del carrito simulado
            s = m["sim"]
            self.odo.x, self.odo.y, self.odo.th = s["x"], s["y"], s["th"]
            if not self.odo.rastro or math.hypot(s["x"] - self.odo.rastro[-1][0], s["y"] - self.odo.rastro[-1][1]) > 0.03:
                self.odo.rastro.append((s["x"], s["y"]))
            self.pose = (s["x"], s["y"], s["th"])

    async def _permitir(self):
        """Devuelve el mando al piloto automático. Se marca aquí mismo: si se espera al siguiente estado del simulador,
        el ciclo todavía ve el bloqueo viejo y regresa a quieto."""
        await self._al_srv({"accion": "auto_permitir"})
        self.srv["auto_bloqueado"] = False

    async def _al_srv(self, msg: dict):
        if self.ws_srv is not None:
            try:
                await self.ws_srv.send(json.dumps(msg))
            except Exception:
                pass

    # -------------------------------------------------------------------- el ciclo de 10 Hz
    async def ciclo(self):
        t_guardar = time.monotonic()
        while True:
            await asyncio.sleep(0.1)
            try:
                await self._paso()
            except Exception as ex:
                print(f"[vivo] error en el ciclo: {ex}", flush=True)
                await self._al_srv({"accion": "stop", "origen": "vivo"})
            if time.monotonic() - t_guardar > 15:
                t_guardar = time.monotonic()
                self._guardar_memoria()

    def _guardar_memoria(self):
        try:
            (DATOS / "memoria.json").write_text(self.mem.a_json(), encoding="utf-8")
        except OSError:
            pass

    async def _paso(self):
        t, pared = time.monotonic(), time.time()
        s = self.vision.snap
        nuevo = s["id"] != self._ult_snap
        self._ult_snap = s["id"]
        prof = s["prof"] if s["prof"] is not None and t - s["t_prof"] < 0.6 else None
        tiene_prof = prof is not None

        personas = []
        for p in s["personas"]:
            cx = (p["b"][0] + p["b"][2]) / 2
            d = cb.distancia_persona(p["b"], self.vfov, _prof_en_caja(prof, p["b"]))
            personas.append({"id": p["id"], "cx": cx, "h": p["b"][3] - p["b"][1], "dist": round(d, 2)})
            if nuevo:
                g = self.gestos.actualizar(p["id"], p["kp"], t)
                if g:
                    await self._gesto(g, p["id"], t)
        if nuevo:
            self.gestos.olvidar({p["id"] for p in s["personas"]})
        if personas:
            if t - self._t_persona > 20:
                self.nar.decir(t, "¡Hola! Te veo.", "hola", 30)
            self._t_persona = t

        obst, lado = cb.obstaculo_en_camino(prof, self.ref_piso) if tiene_prof else (None, 1)
        cerca = [p["dist"] for p in personas if 0.3 < p["cx"] < 0.7]
        seg = cb.seguridad(t - self.cam.t, t - s["t_proc"], tiene_prof, obst, min(cerca) if cerca else None,
                           self.d_alto, self.d_alto + 0.55)

        vistos = []
        if nuevo:
            for o in s["objs"]:
                if o["c"] < 0.35:
                    continue
                vistos.append(o["et"])
                cx = (o["b"][0] + o["b"][2]) / 2
                self.mem.ver(o["et"], o["id"], pared, o["c"], self.pose, cb.rumbo_en_imagen(cx, self.hfov), _prof_en_caja(prof, o["b"]))
                if o["c"] >= 0.5 and o["et"] not in self._dichos and self.nar.decir(t, f"Veo {cb.con_articulo(o['et'])}.", "veo-" + o["et"], 120):
                    self._dichos.add(o["et"])

        if self.srv["auto_bloqueado"] and self.comp.modo != "quieto":
            self.comp.cambiar("quieto", t)
            self.nar.decir(t, "Tomaste el control manual. Me quedo quieta.", urgente=True)

        izq, der = self.comp.paso(t, personas, seg, obst, lado, tiene_prof, self.pose, vistos)
        if self.comp.modo != "quieto" and (izq, der) != (0.0, 0.0):
            await self._al_srv({"accion": "man", "izq": izq, "der": der, "origen": "vivo"})
        elif self._ultimo_man != (0.0, 0.0):
            await self._al_srv({"accion": "man", "izq": 0, "der": 0, "origen": "vivo"})
        self._ultimo_man = (izq, der)

        objetivo = next((p for p in personas if p["id"] == self.comp.objetivo), None) or (max(personas, key=lambda p: p["h"]) if personas else None)
        mirada = None
        if objetivo:
            sp = next(q for q in s["personas"] if q["id"] == objetivo["id"])
            mirada = [round(objetivo["cx"], 3), round(sp["b"][1] + 0.15 * (sp["b"][3] - sp["b"][1]), 3)]
        self.estado_txt = json.dumps({
            "tipo": "estado", "modo": self.comp.modo, "objetivo": self.comp.objetivo, "gestos_mueven": self.gestos_mueven,
            "vmax": self.comp.vmax, "seg": {"f": round(seg[0], 2), "motivo": seg[1], "obst": None if obst is None else round(obst, 2)},
            "fps": self.vision.fps, "ms": self.vision.ms, "modelos": self.vision.modelos,
            "personas": [dict(q, dist=next((p["dist"] for p in personas if p["id"] == q["id"]), None)) for q in s["personas"]],
            "objs": s["objs"], "mirada": mirada, "memoria": self.mem.resumen(pared)[:40],
            "pose": None if self.pose is None else [round(v, 3) for v in self.pose], "imu": self.odo.imu,
            "rastro": list(self.odo.rastro)[-300:], "ruta": self.comp.ruta, "i_ruta": self.comp.i_ruta,
            "piso": self.ref_piso is not None, "carrito": self.srv, "ruedas": [izq, der],
            "ajustes": {"d_alto": self.d_alto, "d_seguir": self.comp.d_seguir}, "programas": self.programas,
            "prog": {"nombre": self.comp.prog_nombre, "i": self.comp.i_prog, "pasos": self.comp.prog, "repetir": self.comp.prog_repetir},
            "frases": list(self.nar.frases)[-8:], "cam_edad": round(t - self.cam.t, 2) if self.cam.t else None,
        }, ensure_ascii=False)

    async def _gesto(self, g: str, tid: int, t: float):
        if g == "dos_manos":
            if self.comp.modo != "quieto":
                self.comp.cambiar("quieto", t)
                await self._al_srv({"accion": "stop", "origen": "vivo"})
            self.nar.decir(t, "Me detengo.", urgente=True)
        elif g == "una_mano":
            if self.gestos_mueven:
                await self._permitir()
                self.comp.cambiar("seguir", t, objetivo=tid)
                self.nar.decir(t, "¡Te sigo! Levanta las dos manos para que me detenga.", urgente=True)
            else:
                self.comp.objetivo = tid
                self.nar.decir(t, "Te veo. Activa los gestos para que pueda seguirte.", "mano", 10)
        elif g == "saludo":
            self.nar.decir(t, random.choice(["¡Hola! Soy Lumina.", "¡Hola! Qué gusto verte.", "¡Hola! Te estoy viendo."]), urgente=True)

    # -------------------------------------------------------------------- órdenes desde las páginas
    async def orden(self, m: dict, control: bool):
        t, a = time.monotonic(), m.get("accion")
        if a == "pregunta":
            texto = str(m.get("texto", ""))[:200]
            if re.search(r"\bque (ves|estas viendo|hay)\b", cb.sin_acentos(texto)):
                self.nar.decir(t, lo_que_veo(self.vision.snap), urgente=True)
                return
            et = self.mem.buscar(texto)
            self.nar.decir(t, self.mem.describir(et, time.time(), self.pose) if et else "Todavía no he visto eso.", urgente=True)
            return
        if not control:
            raise PermissionError("solo con código de control")
        if a == "modo":
            v = m["valor"]
            if v == "programa":
                raise ValueError("los programas se arrancan con Ejecutar")
            if v != "quieto":
                await self._permitir()
            self.comp.cambiar(v, t)
            self.nar.decir(t, {"quieto": "Me quedo quieta.", "mirar": "Te voy a mirar.", "seguir": "Te sigo.",
                               "explorar": "Voy a explorar.", "ronda": "Empiezo la ronda."}[v], urgente=True)
        elif a == "stop":
            self.comp.cambiar("quieto", t)
            await self._al_srv({"accion": "stop", "origen": "vivo"})
        elif a == "vmax":
            self.comp.vmax = max(0.05, min(self.a.vmax_tope, float(m["valor"])))
        elif a == "gestos":
            self.gestos_mueven = bool(m["valor"])
            self._guardar_ajustes()
        elif a == "seguridad":
            self.d_alto = max(0.4, min(2.0, float(m["d_alto"])))
            self.comp.d_seguir = max(self.d_alto + 0.2, min(3.0, float(m["d_seguir"])))
            self._guardar_ajustes()
            self.nar.decir(t, f"Me detengo a {self.d_alto:.1f} metros de lo que tenga enfrente y te sigo a {self.comp.d_seguir:.1f}.", urgente=True)
        elif a == "programa_guardar":
            nombre = str(m.get("nombre", "")).strip()[:40]
            if not nombre:
                raise ValueError("ponle nombre al programa")
            self.programas[nombre] = cb.validar_programa(m.get("pasos"))
            self._guardar("programas.json", self.programas)
        elif a == "programa_borrar":
            self.programas.pop(str(m.get("nombre", "")), None)
            self._guardar("programas.json", self.programas)
        elif a == "programa_ejecutar":
            pasos = m.get("pasos") or self.programas.get(str(m.get("nombre", "")))
            await self._permitir()
            self.comp.programa(pasos, t, str(m.get("nombre", ""))[:40], bool(m.get("repetir")))
            self.nar.decir(t, f"Empiezo el programa {self.comp.prog_nombre}.".replace("  ", " ").replace(" .", "."), urgente=True)
        elif a == "calibrar_piso":
            s = self.vision.snap
            if s["prof"] is None:
                raise ValueError("no hay profundidad")
            self.ref_piso = cb.referencia_piso(s["prof"])
            self._guardar("piso.json", self.ref_piso)
            self.nar.decir(t, "Listo, ya conozco el piso.", urgente=True)
        elif a == "borrar_piso":
            self.ref_piso = None
            (DATOS / "piso.json").unlink(missing_ok=True)
        elif a == "olvidar":
            self.mem, self._dichos = cb.Memoria(), set()
            self._guardar_memoria()
        elif a == "origen":
            self.odo.reiniciar()
            self.pose = (0.0, 0.0, 0.0) if self.pose is not None else None
            self.nar.decir(t, "Este es mi punto de inicio.", urgente=True)
        elif a == "punto":
            if self.pose is None:
                raise ValueError("sin odometría todavía")
            self.comp.ruta.append((round(self.pose[0], 3), round(self.pose[1], 3)))
            self._guardar("ruta.json", self.comp.ruta)
            self.nar.decir(t, f"Guardé la estación {len(self.comp.ruta)}.", urgente=True)
        elif a == "borrar_ruta":
            self.comp.ruta = []
            self._guardar("ruta.json", [])
        elif a == "ruedas_reales":
            await self._al_srv({"accion": "modo", "valor": "dual"})
        elif a == "decir":
            self.nar.decir(t, str(m.get("texto", ""))[:200], urgente=True)
        elif a == "odo_escala":
            self.odo.escala, self.odo.escala_giro = float(m["escala"]), float(m["escala_giro"])
            self._guardar("odo.json", {"escala": self.odo.escala, "escala_giro": self.odo.escala_giro})
        else:
            raise ValueError("acción desconocida")

    # -------------------------------------------------------------------- páginas
    async def pagina(self, ws):
        q = ws.request.path.partition("?")[2] if ws.request else ""
        # Quien llega por el túnel público (Cloudflare pone Cf-Connecting-Ip) solo mira: nunca control, ni preguntas,
        # y menos cuadros por segundo para no saturar la red de la presentación.
        publico = bool(ws.request and ws.request.headers.get("Cf-Connecting-Ip"))
        control = not publico and f"c={self.codigo}" in q.split("&")
        fps = min(self.a.fps_paginas, 4) if publico else self.a.fps_paginas
        await ws.send(json.dumps({"tipo": "hola", "control": control, "url": self.url}))

        async def emitir():
            ult_jpeg, ult_estado = -1, 0.0
            while True:
                if self.vision.jpeg_n != ult_jpeg and self.vision.jpeg is not None:
                    ult_jpeg = self.vision.jpeg_n
                    await ws.send(self.vision.jpeg)
                if time.monotonic() - ult_estado > 0.2:
                    ult_estado = time.monotonic()
                    await ws.send(self.estado_txt)
                await asyncio.sleep(1 / fps)
        tarea = asyncio.ensure_future(emitir())
        try:
            async for texto in ws:
                if publico:
                    continue
                try:
                    m = json.loads(texto)
                    if m.get("accion") == "codigo":
                        control = str(m.get("c")) == self.codigo
                        await ws.send(json.dumps({"tipo": "hola", "control": control, "url": self.url}))
                        continue
                    await self.orden(m, control)
                except Exception as ex:
                    await ws.send(json.dumps({"tipo": "error", "texto": f"{type(ex).__name__}: {ex}"}))
        finally:
            tarea.cancel()

    async def http(self, conexion, peticion):
        if peticion.headers.get("Upgrade", "").lower() == "websocket":
            return None
        ruta, _, query = peticion.path.partition("?")
        json_h = Headers({"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"})
        if ruta == "/estado.json":
            return Response(200, "OK", json_h, self.estado_txt.encode())
        if ruta == "/orden":            # backend de Lumina: en la misma Jetson, o en la PC de la presentación con el código
            ip = conexion.remote_address[0] if conexion.remote_address else ""
            q = urllib.parse.parse_qs(query)
            if peticion.headers.get("Cf-Connecting-Ip") or (ip not in ("127.0.0.1", "::1") and q.get("c", [""])[0] != self.codigo):
                return Response(403, "Forbidden", json_h, b'{"ok": false, "error": "falta el codigo de control (VIVO_CODIGO)"}')
            try:
                await self.orden(json.loads(q["j"][0]), control=True)
                return Response(200, "OK", json_h, b'{"ok": true}')
            except Exception as ex:
                return Response(400, "Bad Request", json_h, json.dumps({"ok": False, "error": f"{type(ex).__name__}: {ex}"}).encode())
        if ruta in ("/", "/ver"):
            return Response(200, "OK", Headers({"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}),
                            (AQUI / "ver.html").read_bytes())
        if ruta == "/qr.svg" and self.qr:
            return Response(200, "OK", Headers({"Content-Type": "image/svg+xml", "Cache-Control": "no-store"}), self.qr)
        return Response(404, "Not Found", Headers({"Content-Type": "text/plain"}), b"No existe")

    async def correr(self):
        self.url = f"http://{_ip()}:{self.a.puerto}/"
        self.qr = None
        try:
            import segno
            self.qr = segno.make(self.url, error="m").svg_inline(scale=8, dark="#111", light="#fff").encode()
        except Exception:
            pass
        self.cam.start()
        self.vision.start()
        _MJPEG.vivo = self
        mjpeg = ThreadingHTTPServer((self.a.host, self.a.puerto_mjpeg), _MJPEG)
        mjpeg.daemon_threads = True
        threading.Thread(target=mjpeg.serve_forever, daemon=True).start()
        async with serve(self.pagina, self.a.host, self.a.puerto, process_request=self.http, max_size=2 ** 20):
            print(f"[vivo] para ver (cualquier dispositivo):  {self.url}", flush=True)
            print(f"[vivo] para controlar:                   {self.url}?c={self.codigo}", flush=True)
            await asyncio.gather(self.ciclo(), self.canal_ruedas())


def _ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main():
    ap = argparse.ArgumentParser(description="Aether Vivo")
    ap.add_argument("--exportar", action="store_true", help="bajar los modelos y pasarlos a TensorRT (Jetson)")
    ap.add_argument("--camara", default="0", help="índice de cámara, video o foto (para probar)")
    ap.add_argument("--ancho", type=int, default=1280)
    ap.add_argument("--alto", type=int, default=720)
    ap.add_argument("--hfov", type=float, default=60.0, help="campo de visión horizontal en grados; 60 medido el 6-dic con la 1080P Pro Stream")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--cada-coco", type=int, default=2, help="correr YOLO11s cada N cuadros")
    ap.add_argument("--cada-lab", type=int, default=3)
    ap.add_argument("--cada-prof", type=int, default=2)
    ap.add_argument("--conf-lab", type=float, default=0.30)
    ap.add_argument("--lab-libre", action="store_true", help="YOLOE sin lista (miles de clases en inglés)")
    ap.add_argument("--sin-coco", action="store_true")
    ap.add_argument("--sin-lab", action="store_true")
    ap.add_argument("--sin-profundidad", action="store_true")
    ap.add_argument("--prof-a", type=float, default=0.1472, help="corrección de profundidad: real = b/(1/modelo - a); medida 6-dic")
    ap.add_argument("--prof-b", type=float, default=0.24, help="(a=0 y b=1: sin corrección)")
    ap.add_argument("--sin-ruedas", action="store_true", help="no conectarse al simulador (solo ver)")
    ap.add_argument("--control", default="ws://127.0.0.1:8770/ws-control")
    ap.add_argument("--vmax", type=float, default=0.12, help="m/s al arrancar")
    ap.add_argument("--vmax-tope", type=float, default=0.20, help="lo más que deja subir la página")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--puerto", type=int, default=8780)
    ap.add_argument("--puerto-mjpeg", type=int, default=8781, help="video con recuadros para el modo cámara de Lumina")
    ap.add_argument("--fps-paginas", type=float, default=12)
    ap.add_argument("--codigo", help="código de control (4 dígitos); si no, uno al azar")
    args = ap.parse_args()
    if args.exportar:
        exportar(args)
        return
    try:
        asyncio.run(Vivo(args).correr())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
