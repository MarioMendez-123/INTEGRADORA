"""Puente con Aether Vivo (edge/vivo, en la misma Jetson): la página de Lumina (robot.html) le pide cosas por voz
y muestra su video, sin abrir la cámara otra vez. La cámara es una sola y, cuando Vivo corre, es de Vivo.

  GET  /vivo/estado  -> {"disponible": bool, "modo", "frases", "seg"}   (frases = lo que Lumina debe decir)
  POST /vivo/orden   -> una orden de la lista de abajo; Vivo solo acepta /orden desde 127.0.0.1
  abrir_stream_vivo() -> el MJPEG con recuadros de Vivo, o None si no corre (entonces /perception/stream usa la cámara)

Solo red local, sin importar nada de edge/ (son procesos distintos).
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, HTTPException

VIVO_URL = os.environ.get("VIVO_URL", "http://127.0.0.1:8780")
VIVO_MJPEG_URL = os.environ.get("VIVO_MJPEG_URL", "http://127.0.0.1:8781/stream.mjpg")
MODOS = {"quieto", "mirar", "seguir", "explorar", "ronda"}

router = APIRouter()


def _orden_valida(orden: dict) -> dict:
    """Por voz solo se permite cambiar de modo, parar y preguntar: nada de calibrar, borrar ni velocidad."""
    a = orden.get("accion")
    if a == "stop":
        return {"accion": "stop"}
    if a == "modo" and orden.get("valor") in MODOS:
        return {"accion": "modo", "valor": orden["valor"]}
    if a == "pregunta" and isinstance(orden.get("texto"), str):
        return {"accion": "pregunta", "texto": orden["texto"][:200]}
    raise HTTPException(status_code=400, detail="orden no permitida")


@router.get("/vivo/estado")
def vivo_estado():
    try:
        with urllib.request.urlopen(VIVO_URL + "/estado.json", timeout=0.8) as r:
            e = json.loads(r.read())
    except Exception:
        return {"disponible": False}
    return {"disponible": True, "modo": e.get("modo"), "frases": e.get("frases", []), "seg": e.get("seg")}


@router.post("/vivo/orden")
def vivo_orden(orden: dict):
    o = _orden_valida(orden)
    try:
        with urllib.request.urlopen(VIVO_URL + "/orden?j=" + urllib.parse.quote(json.dumps(o)), timeout=2.0) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as ex:
        raise HTTPException(status_code=ex.code, detail=ex.read().decode(errors="replace")) from ex
    except Exception as ex:
        raise HTTPException(status_code=503, detail=f"Aether Vivo no responde: {ex}") from ex


def abrir_stream_vivo():
    try:
        return urllib.request.urlopen(VIVO_MJPEG_URL, timeout=1.5)
    except Exception:
        return None
