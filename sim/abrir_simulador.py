"""Abre el simulador del carrito Aether con un doble clic: arranca el servidor, busca el ESP32 y abre el navegador.

    python sim/abrir_simulador.py              # desde el repo (laptop o Jetson)
    AetherSimulador.exe                        # lo mismo, empaquetado (ver sim/empaquetar/LEEME.md)

Opciones: --sin-esp32 (solo simulación) · --esp32 COM5 (un puerto fijo) · --sin-navegador ·
--telefono (la página también se abre desde el teléfono en la misma Wi-Fi: http://IP:8770/control).
Si el ESP32 no está conectado al abrir, el simulador lo sigue buscando cada segundo; cuando aparece se puede elegir
"Simulación + ESP32 real" en la página. Para cerrar: cierra esta ventana (o Ctrl+C).
"""
from __future__ import annotations

import os
import pathlib
import runpy
import shutil
import socket
import sys
import threading
import time
import webbrowser

# Lo que usan los scripts del simulador y de la Jetson. Se importa aquí para que PyInstaller lo meta en el .exe
# (esos scripts viajan como archivos y se corren con runpy, así que PyInstaller no los analiza).
import argparse, asyncio, collections, ctypes, dataclasses, json, math, mimetypes, random, re, subprocess, traceback  # noqa: E401,F401
import urllib.request  # noqa: F401
import websockets.asyncio.server, websockets.datastructures, websockets.http11  # noqa: E401,F401

try:
    import serial, serial.tools.list_ports  # noqa: E401,F401
except ImportError:                          # sin pyserial el simulador funciona, solo sin ESP32 real
    serial = None

CONGELADO = getattr(sys, "frozen", False)    # True dentro del .exe
BASE = pathlib.Path(sys._MEIPASS) if CONGELADO else pathlib.Path(__file__).resolve().parent.parent
PUERTO_WEB = 8770


def correr_script():
    """El servidor arranca programas y misiones como `<python> script.py ...`. Dentro del .exe ese python es el propio .exe."""
    script = pathlib.Path(sys.argv[1])
    sys.argv = sys.argv[1:]
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")


def ocupado(puerto: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


def abrir_navegador():
    for _ in range(100):                     # hasta 20 s
        if ocupado(PUERTO_WEB):
            webbrowser.open(f"http://localhost:{PUERTO_WEB}")
            return
        time.sleep(0.2)


def main():
    if len(sys.argv) > 1 and sys.argv[1].endswith(".py"):
        return correr_script()
    args = sys.argv[1:]
    navegador = "--sin-navegador" not in args
    if ocupado(PUERTO_WEB):
        print(f"El simulador ya está abierto: http://localhost:{PUERTO_WEB}")
        if navegador:
            webbrowser.open(f"http://localhost:{PUERTO_WEB}")
        return
    if CONGELADO:                            # los programas que escribas se guardan junto al .exe
        carpeta = pathlib.Path(sys.executable).resolve().parent / "programas_aether"
        if not carpeta.exists():
            shutil.copytree(BASE / "edge" / "navigation" / "programas", carpeta)
        os.environ["AETHER_PROGRAMAS"] = str(carpeta)
        print(f"Tus programas se guardan en: {carpeta}")
    sys.argv = ["servidor.py"]
    if "--esp32" in args:
        sys.argv += ["--esp32", args[args.index("--esp32") + 1]]
    elif "--sin-esp32" not in args and serial is not None:
        sys.argv += ["--esp32", "auto"]
    if "--telefono" in args:
        sys.argv += ["--host", "0.0.0.0"]
    if navegador:
        threading.Thread(target=abrir_navegador, daemon=True).start()
    print("Para cerrar el simulador, cierra esta ventana.")
    sys.path.insert(0, str(BASE / "sim"))
    runpy.run_path(str(BASE / "sim" / "servidor.py"), run_name="__main__")


if __name__ == "__main__":
    main()
