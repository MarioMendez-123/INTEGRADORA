"""Puente con Aether Vivo (edge/vivo, en la Jetson): la página de Lumina (robot.html) le pide cosas por voz y
muestra su video, sin abrir otra cámara. Funciona con el backend en la misma Jetson o en la PC de la presentación.

Configuración (variables de entorno o backend/.env):
  VIVO_HOST=10.4.5.x       IP de la Jetson (sin esto: 127.0.0.1, el backend corre en la propia Jetson)
  VIVO_CODIGO=2468         el --codigo de vivo.py; hace falta cuando el backend NO está en la Jetson
  VIVO_URL / VIVO_MJPEG_URL  para cambiar los puertos 8780 / 8781 si hiciera falta

  GET  /vivo/estado   -> {"disponible": bool, "modo", "frases", "seg"}   (frases = lo que Lumina debe decir)
  POST /vivo/orden    -> solo modo, stop y pregunta
  stream_vivo()       -> StreamingResponse con el MJPEG con recuadros de Vivo, o None si Vivo no contesta
  contar_personas_vivo(s) -> (máximo de personas en s segundos, muestras), o None si Vivo no contesta

Se leen las variables en cada llamada (main.py carga backend/.env después de importar este módulo).
No importa nada de edge/: son procesos y máquinas distintas.
"""
import json
from pathlib import Path
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response, StreamingResponse

MODOS = {"quieto", "mirar", "seguir", "explorar", "ronda"}

router = APIRouter()


def _config():
    host = os.environ.get("VIVO_HOST", "").strip() or "127.0.0.1"
    url = os.environ.get("VIVO_URL", "").strip() or f"http://{host}:8780"
    mjpeg = os.environ.get("VIVO_MJPEG_URL", "").strip() or f"http://{host}:8781/stream.mjpg"
    return url.rstrip("/"), mjpeg, os.environ.get("VIVO_CODIGO", "").strip()


def _estado(timeout: float = 1.5) -> dict | None:
    try:
        with urllib.request.urlopen(_config()[0] + "/estado.json", timeout=timeout) as r:
            return json.loads(r.read())
    except Exception:
        return None


def _orden_valida(orden: dict) -> dict:
    """Por voz solo se permite cambiar de modo, parar, preguntar y activar los gestos: nada de calibrar, borrar ni velocidad."""
    a = orden.get("accion")
    if a == "stop":
        return {"accion": "stop"}
    if a == "modo" and orden.get("valor") in MODOS:
        return {"accion": "modo", "valor": orden["valor"]}
    if a == "gestos" and isinstance(orden.get("valor"), bool):
        return {"accion": "gestos", "valor": orden["valor"]}
    if a == "pregunta" and isinstance(orden.get("texto"), str):
        return {"accion": "pregunta", "texto": orden["texto"][:200]}
    raise HTTPException(status_code=400, detail="orden no permitida")


@router.get("/vivo/estado")
def vivo_estado():
    e = _estado()
    if e is None:
        return {"disponible": False}
    obj = next((p for p in e.get("personas") or [] if p.get("id") == e.get("objetivo")), None)
    return {"disponible": True, "modo": e.get("modo"), "frases": e.get("frases", []), "seg": e.get("seg"),
            "objetivo": e.get("objetivo"), "dist": obj and obj.get("dist"), "ruedas": e.get("ruedas"),
            "ruedas_reales": bool((e.get("carrito") or {}).get("conectado")), "veo": _veo(e), "fps": e.get("fps"),
            "personas": len(e.get("personas") or [])}


def _veo(e: dict) -> dict:
    """{etiqueta: cuántas} de lo que Vivo ve ahora (personas + objetos con confianza ≥ 0.35), para la vista grande de Lumina."""
    veo = {"persona": len(e.get("personas") or [])} if e.get("personas") else {}
    for o in e.get("objs") or []:
        if o.get("c", 0) >= 0.35 and o.get("et"):
            veo[o["et"]] = veo.get(o["et"], 0) + 1
    return veo


# scripts/lanzador/tunel_vivo.ps1 deja aquí la dirección pública (https://….trycloudflare.com) mientras el túnel está abierto.
TUNEL_URL = Path(os.environ.get("LOCALAPPDATA", ".")) / "AetherPitch" / "tunel" / "url.txt"


@router.get("/vivo/qr.svg")
def vivo_qr():
    """QR de la página pública de Vivo para la lámina de la demo: con túnel, la dirección pública (sirve desde cualquier red);
    sin túnel, el de Vivo (solo la red local)."""
    try:
        publica = TUNEL_URL.read_text(encoding="ascii").strip()
    except OSError:
        publica = ""
    if publica.startswith("https://"):
        try:
            import io
            import segno
            buf = io.BytesIO()
            segno.make(publica, error="m").save(buf, kind="svg", scale=8, dark="#111", light="#fff")
            return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})
        except ImportError:
            pass
    try:
        with urllib.request.urlopen(f"{_config()[0]}/qr.svg", timeout=2.0) as r:
            svg = r.read()
        if b"xmlns=" not in svg[:300]:  # como <img> el navegador exige el namespace, y Vivo (segno) no lo pone
            svg = svg.replace(b"<svg ", b'<svg xmlns="http://www.w3.org/2000/svg" ', 1)
        return Response(svg, media_type="image/svg+xml")
    except Exception as ex:
        raise HTTPException(status_code=503, detail=f"Aether Vivo no responde: {ex}") from ex


@router.post("/vivo/orden")
def vivo_orden(orden: dict):
    o = _orden_valida(orden)
    url, _, codigo = _config()
    q = "j=" + urllib.parse.quote(json.dumps(o)) + ("&c=" + urllib.parse.quote(codigo) if codigo else "")
    try:
        with urllib.request.urlopen(f"{url}/orden?{q}", timeout=3.0) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as ex:
        raise HTTPException(status_code=ex.code, detail=ex.read().decode(errors="replace")) from ex
    except Exception as ex:
        raise HTTPException(status_code=503, detail=f"Aether Vivo no responde: {ex}") from ex


def stream_vivo():
    try:
        fuente = urllib.request.urlopen(_config()[1], timeout=2.0)
    except Exception:
        return None

    def reenviar():
        try:
            while bloque := fuente.read(16384):
                yield bloque
        finally:
            fuente.close()
    return StreamingResponse(reenviar(), media_type="multipart/x-mixed-replace; boundary=frame")


def contar_personas_vivo(segundos: float = 2.0):
    """Máximo de personas que ve Vivo en ~segundos (una persona tapada en un cuadro sale en el siguiente)."""
    fin, maximo, muestras = time.monotonic() + max(0.5, min(segundos, 5.0)), 0, 0
    while time.monotonic() < fin:
        e = _estado(timeout=1.0)
        if e is None:
            return None if muestras == 0 else (maximo, muestras)
        maximo, muestras = max(maximo, len(e.get("personas", []))), muestras + 1
        time.sleep(0.2)
    return maximo, muestras
