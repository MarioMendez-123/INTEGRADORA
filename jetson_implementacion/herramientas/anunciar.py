#!/usr/bin/env python3
"""Revisa que todo Aether responda en la Jetson y lo dice por la bocina. Lo usa autoarranque.sh; solo biblioteca estándar.

No dice "listo" por tiempo: pregunta a cada parte. Si algo falta después de esperar, dice qué es, y cuando por fin
responda todo anuncia que el sistema está listo.

  python3 anunciar.py                      espera y anuncia
  python3 anunciar.py --estado             imprime qué responde y qué falta
  python3 anunciar.py --probar-voz         solo suena
  python3 anunciar.py --esperar-vision N   espera hasta N segundos a que la visión cargue
"""
import json
import os
import pathlib
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import wave

VOZ = pathlib.Path(__file__).resolve().parent / "voz"
SIN_CERT = ssl._create_unverified_context()     # el certificado es propio y la petición no sale de la Jetson
ESPERA_MAX_S = 300       # lo que se espera antes de decir que algo falta
ESPERA_RUEDAS_S = 45     # si solo falta el ESP32 (carrito apagado) no vale la pena esperar tanto

FRASES = {               # cada una es voz/<clave>.wav; si cambias un texto hay que volver a grabar su archivo
    "listo": "Aether activado. Todo está encendido y el sistema está listo.",
    "parcial": "Aether encendió, pero falta algo.",
    "red": "No hay conexión a la red.",
    "simulador": "El control del carrito no arrancó.",
    "vision": "La visión del carrito no arrancó.",
    "camara": "La cámara no responde. Revisa su cable.",
    "ruedas": "Las ruedas no responden. Revisa que el carrito esté encendido.",
    "servidor": "El servidor de Lumina no arrancó.",
    "direccion": "Mi dirección es:",
    "repito": "Repito:",
    ".": "punto", "0": "cero", "1": "uno", "2": "dos", "3": "tres", "4": "cuatro",
    "5": "cinco", "6": "seis", "7": "siete", "8": "ocho", "9": "nueve",
}


def pide(url):
    try:
        with urllib.request.urlopen(url, timeout=3, context=SIN_CERT if url.startswith("https") else None) as r:
            return r.read()
    except Exception:
        return None


def mi_ip():
    """La IP de la Jetson en la red, o "" si no hay."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 9))        # no manda nada: solo pregunta por dónde saldría
        ip = s.getsockname()[0]
        return "" if ip.startswith("127.") else ip
    except OSError:
        return ""
    finally:
        s.close()


def estado_vivo():
    try:
        return json.loads(pide("http://127.0.0.1:8780/estado.json") or b"{}")
    except ValueError:
        return {}


def vision_lista(e):
    """Los modelos cargaron sin falla y la profundidad, que es la última, ya está midiendo."""
    return "prof" in (e.get("ms") or {}) and not any(str(v).startswith("FALLA") for v in (e.get("modelos") or {}).values())


def revisar():
    """Lista de lo que falta, en el orden en que se dice. Vacía = todo listo."""
    e = estado_vivo()
    falta = []
    if not mi_ip():
        falta.append("red")
    if pide("http://127.0.0.1:8770/control") is None:
        falta.append("simulador")
    elif (e.get("carrito") or {}).get("paro_mv") is None and e:      # el ESP32 reporta el paro dos veces por segundo
        falta.append("ruedas")
    if e and (e.get("cam_edad") is None or e["cam_edad"] > 2):
        falta.append("camara")                                       # sin cámara los modelos no tienen qué medir
    elif not vision_lista(e):
        falta.append("vision")
    if b'"status"' not in (pide("https://127.0.0.1:8443/health") or b""):
        falta.append("servidor")
    return falta


def archivo(clave):
    return VOZ / f"{'punto' if clave == '.' else clave}.wav"


def direccion():
    """Claves para decir la IP dos veces, cifra por cifra: sirve cuando el teléfono no entiende mario-desktop.local."""
    ip = mi_ip()
    return ["direccion", *ip, "repito", *ip] if ip else []


def unir(claves, destino):
    """Pega las grabaciones en un solo WAV para que se oigan seguidas."""
    with wave.open(str(destino), "wb") as sal:
        for i, c in enumerate(claves):
            with wave.open(str(archivo(c)), "rb") as ent:
                if i == 0:
                    sal.setparams(ent.getparams())
                sal.writeframes(ent.readframes(ent.getnframes()))


def sonar(claves):
    """Suena por la salida predeterminada; si no hay sesión de audio, prueba cada tarjeta. False = no hubo por dónde."""
    wav = str(pathlib.Path(tempfile.gettempdir()) / f"aether-anuncio-{os.getpid()}.wav")
    unir(claves, wav)
    ordenes = [["paplay", wav]]
    try:
        lista = subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=5).stdout
        ordenes += [["aplay", "-q", "-D", f"plughw:{t},{d}", wav] for t, d in re.findall(r"^\w+ (\d+):.*?, \w+ (\d+):", lista, re.M)]
    except Exception:
        pass
    for o in ordenes:
        try:
            if subprocess.run(o, capture_output=True, timeout=90).returncode == 0:
                return True
        except Exception:
            continue
    return False


def decir(claves):
    texto = " ".join(FRASES[c] for c in claves)
    print(texto, mi_ip(), flush=True)
    # También por las páginas abiertas: Lumina y Vivo leen en voz alta lo que Vivo narra.
    pide("http://127.0.0.1:8780/orden?" + urllib.parse.urlencode({"j": json.dumps({"accion": "decir", "texto": texto})}))
    if not sonar(claves + direccion()):
        print("AVISO: no encontré bocina. Conecta una USB o un monitor HDMI con audio y prueba: autoarranque.sh voz", flush=True)


def anunciar(dormir=time.sleep, reloj=time.monotonic):
    inicio, solo_ruedas, avisado = reloj(), None, False
    while True:
        falta = revisar()
        if not falta:
            decir(["listo"])
            return
        t = reloj()
        solo_ruedas = (solo_ruedas or t) if falta == ["ruedas"] else None
        if not avisado and (t - inicio > ESPERA_MAX_S or (solo_ruedas is not None and t - solo_ruedas > ESPERA_RUEDAS_S)):
            decir(["parcial", *falta])
            avisado = True
        dormir(3)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--estado"]:
        f = revisar()
        print("Todo responde." if not f else "Falta: " + " ".join(FRASES[c] for c in f))
    elif a[:1] == ["--probar-voz"]:
        sys.exit(0 if sonar(["listo", *direccion()]) else "No encontré bocina: conecta una USB o un monitor HDMI con audio.")
    elif a[:1] == ["--esperar-vision"]:
        limite = time.monotonic() + float(a[1])
        while time.monotonic() < limite and not vision_lista(estado_vivo()):
            time.sleep(2)
    else:
        anunciar()
