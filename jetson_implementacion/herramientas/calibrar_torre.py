"""Calibrar la torre desde el teléfono: el NEMA da N vueltas exactas y tú mides con el calibrador.

Corre en la Jetson, con el firmware nuevo (el de la torre) ya cargado en el ESP32:
    python3 jetson_implementacion/herramientas/calibrar_torre.py --serie /dev/ttyUSB0

Imprime una dirección con un código (http://IP:8772/?c=1234): ábrela en el teléfono, en la misma red.

Qué puede hacer el teléfono, y nada más:
- JOG del elevador o del empujador en vueltas enteras de motor (1 vuelta = 3200 pulsos, sin importar el husillo),
  partido en trozos de menos de 50 mm porque el firmware niega JOG más largos;
- STOP, y TORQUE 0 (soltar los motores para girarlos a mano);
- guardar lo que mediste en jetson_implementacion/calibracion_torre.log.
Nunca manda órdenes de ruedas. Si el teléfono se desconecta con la torre moviéndose, manda STOP.

Usa las constantes de firmware/motor_control/src/main.cpp: debe ser el mismo main.cpp que está cargado en el ESP32.
Necesita pyserial y websockets (los mismos que sim/puente_real.py). Úsalo solo en la red del laboratorio.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import math
import pathlib
import re
import secrets
import socket

import serial
from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.http11 import Response

AQUI = pathlib.Path(__file__).resolve().parent
MAIN_CPP = AQUI.parents[1] / "firmware" / "motor_control" / "src" / "main.cpp"
BITACORA = AQUI.parent / "calibracion_torre.log"
PULSOS_VUELTA = 3200            # 200 pasos del NEMA × micropaso 1/16 (MS1-MS3 a VDD)
MAX_VUELTAS = {"ELEV": 10, "EMP": 2}


def constante(nombre: str, texto: str) -> float:
    """Lee 'static const float NOMBRE = expresión' de main.cpp (p. ej. 3200.0f / (PI * 30.0f))."""
    m = re.search(rf"\b{nombre}\s*=\s*([^;,]+)", texto)
    if not m:
        raise SystemExit(f"No encontré {nombre} en {MAIN_CPP}")
    expr = re.sub(r"(\d)f\b", r"\1", m.group(1)).replace("PI", "pi")
    return float(eval(expr, {"__builtins__": {}}, {"pi": math.pi}))   # solo aritmética del propio repo


def plan_jog(eje: str, vueltas: int, signo: int, ppm: float, jog_max: float) -> list[float]:
    """mm de cada JOG para dar 'vueltas' exactas: trozos iguales, cada uno por debajo del límite del firmware."""
    mm = vueltas * PULSOS_VUELTA / ppm
    trozos = math.ceil(mm / (jog_max - 2))
    return [signo * mm / trozos] * trozos


class Torre:
    def __init__(self, puerto: str, baud: int, cpp: str):
        self.ppm = {"ELEV": constante("PASOS_MM_E", cpp), "EMP": constante("PASOS_MM_P", cpp)}
        self.vel = {"ELEV": constante("V_JOG_E", cpp), "EMP": constante("V_JOG_P", cpp)}
        self.jog_max = constante("JOG_MAX_MM", cpp)
        self.esp = serial.serial_for_url(puerto, baudrate=baud, timeout=0.05)
        self.paginas: set = set()
        self.cola: list[str] = []
        self.espera: int | None = None
        self.id = 100
        self.resto = ""
        self.twr = ""

    # ---- hacia el ESP32
    def mandar(self, linea: str):
        self.esp.write((linea + "\n").encode())
        self.avisar({"t": "log", "de": "tx", "linea": linea})

    def mover(self, eje: str, vueltas: int, signo: int):
        self.cola = [f"JOG {{id}} {eje} {mm:.6f}" for mm in plan_jog(eje, vueltas, signo, self.ppm[eje], self.jog_max)]
        self.siguiente()

    def siguiente(self):
        if not self.cola:
            self.espera = None
            self.avisar({"t": "fin", "ok": True})
            return
        self.id += 1
        self.espera = self.id
        self.mandar(self.cola.pop(0).format(id=self.id))
        self.avisar(self.estado())

    def cancelar(self, motivo: str):
        self.cola, self.espera = [], None
        self.avisar({"t": "fin", "ok": False, "motivo": motivo})

    # ---- desde el ESP32
    def linea_esp(self, ln: str):
        if ln.startswith("TWR"):
            self.twr = ln
            self.avisar(self.estado())
            return
        self.avisar({"t": "log", "de": "rx", "linea": ln})
        m = re.match(r"EVT (\d+) (DONE|FAULT) (\S+)", ln)
        if not m:
            return
        if m[3] == "paro":
            self.cancelar("paro apretado: motores sueltos")
        elif self.espera == int(m[1]):
            if m[2] == "DONE" and m[3] == "jog":
                self.siguiente()
            else:
                self.cancelar(f"{m[2]} {m[3]}")

    async def leer_esp32(self):
        bucle = asyncio.get_running_loop()
        while True:
            datos = await bucle.run_in_executor(None, self.esp.read, 4096)
            if datos:
                *lineas, self.resto = (self.resto + datos.decode(errors="replace")).split("\n")
                for ln in lineas:
                    if ln.strip():
                        self.linea_esp(ln.strip())

    # ---- hacia y desde el teléfono
    def estado(self) -> dict:
        return {"t": "estado", "ocupado": self.espera is not None, "twr": self.twr,
                "ppm": self.ppm, "vel": self.vel, "max": MAX_VUELTAS}

    def avisar(self, msg: dict):
        texto = json.dumps(msg)
        for ws in list(self.paginas):
            asyncio.ensure_future(self._enviar(ws, texto))

    async def _enviar(self, ws, texto):
        try:
            await ws.send(texto)
        except Exception:
            self.paginas.discard(ws)

    def atender(self, m: dict):
        a = m.get("a")
        if a == "stop":
            self.cola = []
            self.mandar("STOP")
        elif a == "soltar":
            self.cola = []
            self.mandar("TORQUE 1 0")
        elif a == "mover":
            eje, vueltas, signo = m.get("eje"), m.get("vueltas"), m.get("signo")
            if eje not in MAX_VUELTAS or signo not in (1, -1) or not isinstance(vueltas, int) \
                    or not 1 <= vueltas <= MAX_VUELTAS[eje]:
                self.avisar({"t": "fin", "ok": False, "motivo": "orden no válida"})
            elif self.espera is not None:
                self.avisar({"t": "fin", "ok": False, "motivo": "todavía se está moviendo"})
            else:
                self.mover(eje, vueltas, signo)
        elif a == "medida":
            fecha = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with BITACORA.open("a", encoding="utf-8") as f:
                f.write(f"{fecha} {json.dumps(m.get('datos'), ensure_ascii=False)}\n")
            self.avisar({"t": "log", "de": "rx", "linea": f"guardado en {BITACORA.name}"})

    async def pagina(self, ws):
        self.paginas.add(ws)
        await ws.send(json.dumps(self.estado()))
        try:
            async for texto in ws:
                try:
                    self.atender(json.loads(texto))
                except (ValueError, AttributeError):
                    pass
        finally:
            self.paginas.discard(ws)
            if self.espera is not None:          # se fue el teléfono a medio movimiento: frenar
                self.cola = []
                self.mandar("STOP")


def ip_local() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))     # no manda nada: solo elige la interfaz de la red local
            return s.getsockname()[0]
    except OSError:
        return "IP-DE-LA-JETSON"


async def main():
    ap = argparse.ArgumentParser(description="Calibrar la torre desde el teléfono (vueltas exactas del NEMA)")
    ap.add_argument("--serie", required=True, help="/dev/ttyUSB0 en la Jetson")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--puerto-web", type=int, default=8772)
    a = ap.parse_args()
    try:
        torre = Torre(a.serie, a.baud, MAIN_CPP.read_text(encoding="utf-8"))
    except serial.SerialException as e:
        raise SystemExit(f"No pude abrir {a.serie}: {e}\n¿Lo tiene abierto el simulador o el puente (tmux 'simulador')?")
    codigo = f"{secrets.randbelow(10000):04d}"
    html = (AQUI / "calibrar_torre.html").read_bytes()

    def http(conexion, peticion):
        ruta, _, consulta = peticion.path.partition("?")
        if ruta == "/ws":
            return None if f"c={codigo}" in consulta.split("&") else \
                Response(403, "Forbidden", Headers({"Content-Type": "text/plain"}), b"Codigo incorrecto")
        if ruta == "/":
            return Response(200, "OK", Headers({"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}), html)
        return Response(404, "Not Found", Headers({"Content-Type": "text/plain"}), b"No existe")

    async with serve(torre.pagina, "0.0.0.0", a.puerto_web, process_request=http):
        print(f"Firmware según main.cpp: elevador {torre.ppm['ELEV']:.2f} pasos/mm, empujador {torre.ppm['EMP']:.2f} pasos/mm")
        print(f"Abre en el teléfono (misma red):  http://{ip_local()}:{a.puerto_web}/?c={codigo}")
        await torre.leer_esp32()


def _prueba():
    """python3 calibrar_torre.py --prueba : revisa la cuenta de vueltas sin ESP32."""
    assert plan_jog("ELEV", 10, 1, 1600, 50) == [20.0]                    # husillo de 2 mm: 10 vueltas = 20 mm
    assert plan_jog("ELEV", 10, -1, 400, 50) == [-40.0, -40.0]            # husillo de 8 mm: 80 mm en 2 trozos
    t = plan_jog("EMP", 1, 1, 3200 / (math.pi * 30), 50)
    assert len(t) == 2 and abs(sum(t) * 3200 / (math.pi * 30) - 3200) < 1e-6   # 94.2 mm en 2 trozos = 3200 pulsos
    assert constante("PASOS_MM_P", MAIN_CPP.read_text(encoding="utf-8")) > 30
    print("ok")


if __name__ == "__main__":
    import sys
    if "--prueba" in sys.argv:
        _prueba()
    else:
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            pass
