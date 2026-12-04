"""Librería para programar el carrito Aether desde la Jetson (o desde el simulador).

Un programa del carrito es un archivo de Python que usa estas funciones; el mismo archivo corre con el
simulador y con el carrito real (solo cambia el puerto de `correr_programa.py`). Cada movimiento espera a
que el ESP32 avise que terminó, y levanta `ErrorCarrito` si algo falla (paro, atasco, sin latido).

Sistema de coordenadas (el de la guía de navegación): origen en el eje de las ruedas con el carrito
acoplado en la banda; x hacia la banda; y a la izquierda; ángulos en grados, 0° = mirando a la banda,
positivo = giro a la izquierda.

Protocolo con el ESP32 (líneas de texto por USB, 115200 baud):
  Jetson -> ESP32: HB | STOP | VMAX v | RES | REARME | DRV id dist v rumbo | TRN id rumbo wmax
                   APR id dist v frente_cm esperado_cm | MAN vIzq vDer
  ESP32 -> Jetson: ODO t_ms sIzq sDer rumbo vIzq vDer | MOT .. | RNG frente izq der pila | PWR bat_mV paro_mV
                   EVT id DONE | BLOCKED mm | CLEAR | FAULT motivo
"""
from __future__ import annotations

import math
import time

LATIDO_S = 0.2
VIA = 0.259                 # m entre las dos ruedas (igual que el firmware)
V_RUEDAS_MAX = 0.35         # m/s, límite de las funciones sin brújula (el ESP32 además respeta su VMAX)


class ErrorCarrito(RuntimeError):
    """El ESP32 avisó una falla o no contestó."""


def _ang(a):
    while a > 180:
        a -= 360
    while a <= -180:
        a += 360
    return a


class Carrito:
    def __init__(self, puerto, decir=print, pose=(0.0, 0.0, 0.0), limite_ayuda_s=20.0, vision_url=None):
        """`puerto` tiene escribir(bytes) y lineas() -> list[str] (ver mision.Puerto). `pose` = (x, y, grados)."""
        self.p, self._decir = puerto, decir
        self.x, self.y, self.th = pose[0], pose[1], pose[2]        # th en grados
        self.limite_ayuda_s = limite_ayuda_s
        self.vision_url = vision_url          # agente de visión: http://localhost:8001/status (real) o el del simulador
        self.fuente_vision = None             # alternativa: una función que devuelva el mismo JSON (pruebas)
        self._s_prev = None
        self._t_hb = 0.0
        self._id = 0
        self._rng = [8190, 8190, 8190, 8190]
        self._pwr = (None, None)
        self._odo = False
        self._bloq = None
        self._avisado = False
        self._ev = {}
        self._sI = self._sD = None   # metros que lleva cada rueda (del ODO)
        self.imu = None              # True si el ESP32 manda rumbo de la BNO055; False si llega "nan" (sin brújula)

    # ------------------------------------------------------------------ conversación con el ESP32
    def _enviar(self, linea: str):
        self.p.escribir((linea + "\n").encode())

    def _bombear(self):
        """Lee lo que mandó el ESP32, actualiza la pose y los sensores y manda el latido."""
        ahora = time.monotonic()
        if ahora - self._t_hb > LATIDO_S:
            self._t_hb = ahora
            self._enviar("HB")
        for ln in self.p.lineas():
            t = ln.split()
            if not t:
                continue
            if t[0] == "ODO" and len(t) >= 6:
                sI, sD = float(t[2]), float(t[3])
                s = (sI + sD) / 2
                self.imu = t[4] != "nan"
                if self.imu:
                    th = float(t[4])
                elif self._sI is not None:          # sin brújula: el rumbo sale de la diferencia entre las ruedas
                    th = _ang(self.th + math.degrees(((sD - self._sD) - (sI - self._sI)) / VIA))
                else:
                    th = self.th
                if self._s_prev is not None:
                    ds = s - self._s_prev
                    self.x += ds * math.cos(math.radians(th))
                    self.y += ds * math.sin(math.radians(th))
                self._s_prev, self.th, self._odo = s, th, True
                self._sI, self._sD = sI, sD
            elif t[0] == "RNG" and len(t) >= 5:
                self._rng = [int(v) for v in t[1:5]]
            elif t[0] == "PWR" and len(t) >= 3:
                self._pwr = (int(t[1]), int(t[2]))
            elif t[0] == "EVT" and len(t) >= 3:
                self._ev[int(t[1])] = t[2:]
        if self._bloq and not self._avisado and ahora - self._bloq > self.limite_ayuda_s:
            self._avisado = True
            self.decir(f"Necesito ayuda: llevo {self.limite_ayuda_s:.0f} s con algo en el camino")

    def _ejecutar(self, orden: str, tiempo_max: float = 300.0):
        """Manda una orden con id y espera su evento final."""
        self._id += 1
        n = self._id
        self._enviar(orden.replace("{id}", str(n)))
        t0 = time.monotonic()
        self._bloq, self._avisado = None, False
        while time.monotonic() - t0 < tiempo_max:
            self._bombear()
            for clave in (n, 0):
                ev = self._ev.pop(clave, None)
                if not ev:
                    continue
                if ev[0] in ("DONE", "DOCKED"):
                    self._bloq = None
                    return
                if ev[0] == "BLOCKED":
                    self._bloq, self._avisado = time.monotonic(), False
                    self._decir(f"algo enfrente a {ev[1]} mm: espero a que se quite")
                elif ev[0] == "CLEAR":
                    self._bloq = None
                    self._decir("camino libre: sigo")
                elif ev[0] == "FAULT":
                    raise ErrorCarrito(" ".join(ev[1:]))
        raise ErrorCarrito("el ESP32 no terminó el movimiento a tiempo")

    def listo(self, espera_s: float = 5.0):
        """Espera la primera lectura del ESP32 (odometría y rumbo). Lo llama el corredor al arrancar."""
        t0 = time.monotonic()
        while not self._odo:
            if time.monotonic() - t0 > espera_s:
                raise ErrorCarrito("el ESP32 no contesta: ¿está encendido (KCD1) y conectado al puerto?")
            self._bombear()
        if self.imu is False:
            self._decir("aviso: el ESP32 no tiene brújula (BNO055). avanzar/girar no funcionan; usa adelante(), atras(), "
                        "girar_ruedas() o ruedas()")

    def _sin_brujula(self):
        if self.imu is False:
            raise ErrorCarrito("sin brújula (BNO055): esta función la necesita. Usa adelante(), atras(), girar_ruedas() o ruedas()")

    # ------------------------------------------------------------------ movimientos
    def avanzar(self, metros: float, v: float = 0.35, rumbo: float | None = None):
        """Recta de `metros` (negativo = reversa), sosteniendo el rumbo actual o el dado. Frena a 40 cm de un obstáculo."""
        self._sin_brujula()
        self._ejecutar(f"DRV {{id}} {metros:.3f} {v} {self.th if rumbo is None else rumbo:.2f}")

    def retroceder(self, metros: float, v: float = 0.10, avisar: bool = True):
        """Reversa lenta. No hay sensor atrás: por seguridad Lumina avisa y espera 2 s antes de moverse."""
        if avisar:
            self.decir("Atención, voy a retroceder")
            self.esperar(2.0)
        self.avanzar(-abs(metros), v)

    def girar_a(self, grados: float, wmax: float = 0.6):
        """Gira en su lugar hasta mirar a `grados` (absoluto en el mapa)."""
        self._sin_brujula()
        self._ejecutar(f"TRN {{id}} {_ang(grados):.2f} {wmax}")

    def girar(self, grados: float):
        """Gira `grados` a partir de donde está (positivo = izquierda)."""
        self.girar_a(self.th + grados)

    def ir_a(self, x: float, y: float, v: float = 0.35):
        """Gira hacia el punto (x, y) y avanza en recta hasta él."""
        dx, dy = x - self.x, y - self.y
        if math.hypot(dx, dy) < 0.02:
            return
        self.girar_a(math.degrees(math.atan2(dy, dx)))
        self.avanzar(math.hypot(dx, dy), v)

    def acoplar(self, distancia: float = 2.0):
        """Entra recto a una estación: rápido (0.15 m/s) y los últimos 40 cm a 5 cm/s hasta los topes."""
        self._sin_brujula()
        self._ejecutar(f"APR {{id}} {distancia - 0.3:.2f} 0.15 30 {distancia * 100:.0f}")
        self._ejecutar("APR {id} 0.40 0.05 0 30")

    # ------------------------------------------------------------------ movimientos SIN brújula (orden MAN, como el joystick)
    # Funcionan con o sin la BNO055: miden lo que gira cada rueda (odometría). No corrigen si el carrito se desvía,
    # así que en el piso no van perfectamente rectos. El ESP32 frena solo si algo está a menos de 40 cm al frente
    # (cuando haya VL53) y nunca pasa de su VMAX. Si el paro se aprieta, levantan ErrorCarrito.
    def _mover_ruedas(self, izq: float, der: float, termino, tiempo_max: float):
        self._bombear()
        self._ev.pop(0, None)                    # descarta avisos viejos (REARMADO, DONE stop...)
        t0 = time.monotonic()
        t_man = t0 - 1.0
        try:
            while not termino():
                ahora = time.monotonic()
                if ahora - t0 > tiempo_max:
                    raise ErrorCarrito("las ruedas no llegaron a tiempo: ¿algo enfrente, VMAX muy baja o una rueda trabada?")
                if ahora - t_man >= 0.1:           # MAN dura 0.3 s en el ESP32: se repite cada 0.1 s
                    self._enviar(f"MAN {izq:.3f} {der:.3f}")
                    t_man = ahora
                self._bombear()
                ev = self._ev.pop(0, None)
                if ev and ev[0] == "FAULT":
                    raise ErrorCarrito(" ".join(ev[1:]) + " (si soltaste el paro, usa carrito.rearmar())")
        finally:
            self._enviar("STOP")
        self.esperar(0.6)                        # deja que las ruedas paren antes de lo siguiente

    def ruedas(self, izq: float, der: float, segundos: float):
        """Mueve cada rueda a su velocidad (m/s; negativo = atrás) durante `segundos`. Sin brújula, como el joystick."""
        izq = max(-V_RUEDAS_MAX, min(V_RUEDAS_MAX, izq))
        der = max(-V_RUEDAS_MAX, min(V_RUEDAS_MAX, der))
        if (izq < 0 and der < 0) and abs(izq + der) / 2 * segundos > 0.6:
            raise ErrorCarrito("reversa de más de 0.6 m: no hay sensor atrás")
        t0 = time.monotonic()
        self._mover_ruedas(izq, der, lambda: time.monotonic() - t0 >= segundos, segundos + 2)

    def adelante(self, metros: float, v: float = 0.10):
        """Avanza `metros` midiendo con las ruedas (sin brújula). v en m/s, máximo 0.35."""
        v = min(abs(v), V_RUEDAS_MAX)
        metros = abs(metros)
        self._bombear()
        s0 = (self._sI + self._sD) / 2
        self._mover_ruedas(v, v, lambda: (self._sI + self._sD) / 2 - s0 >= metros - 0.01, metros / v * 2 + 3)

    def atras(self, metros: float, v: float = 0.10, avisar: bool = True):
        """Reversa de `metros` (máximo 0.6 m, a 0.10 m/s o menos) midiendo con las ruedas. Avisa y espera 2 s antes."""
        metros, v = abs(metros), min(abs(v), 0.10)
        if metros > 0.6:
            raise ErrorCarrito("reversa de más de 0.6 m: no hay sensor atrás")
        if avisar:
            self.decir("Atención, voy a retroceder")
            self.esperar(2.0)
        self._bombear()
        s0 = (self._sI + self._sD) / 2
        self._mover_ruedas(-v, -v, lambda: s0 - (self._sI + self._sD) / 2 >= metros - 0.01, metros / v * 2 + 3)

    def girar_ruedas(self, grados: float, v: float = 0.08):
        """Gira en su lugar `grados` (positivo = izquierda) midiendo con las ruedas, sin brújula. v = m/s de cada rueda."""
        v = min(abs(v), V_RUEDAS_MAX)
        objetivo = math.radians(abs(grados))
        sgn = 1 if grados > 0 else -1
        self._bombear()
        i0, d0 = self._sI, self._sD
        girado = lambda: sgn * ((self._sD - d0) - (self._sI - i0)) / VIA
        self._mover_ruedas(-sgn * v, sgn * v, lambda: girado() >= objetivo - math.radians(1),
                           objetivo * VIA / 2 / v * 2 + 3)

    def esperar(self, segundos: float):
        t0 = time.monotonic()
        while time.monotonic() - t0 < segundos:
            self._bombear()

    # ------------------------------------------------------------------ lectura y utilidades
    def distancia(self, lado: str = "frente") -> int:
        """Distancia en mm del VL53L0X (8190 = nada a menos de 1.2 m). lado: frente, izquierda, derecha, pila."""
        self._bombear()
        return self._rng[{"frente": 0, "izquierda": 1, "derecha": 2, "pila": 3}[lado]]

    def vision(self) -> dict:
        """Lo que ve el sistema de visión (la cámara), con el mismo formato del agente del Jetson (`GET /status`).

        {"obstaculos": {"cantidad", "clases", "area_max_pct"}, "arucos": [...], "detalle": [...]}
        - obstaculos: lo que publica hoy el agente real: clases del YOLO general y qué porcentaje del cuadro ocupa
          el más grande. Una cámara sola NO mide distancia: el porcentaje es un indicio de cercanía.
        - arucos y detalle: SOLO existen en el simulador. El agente real todavía no calcula la posición de los ArUco
          (solo detecta el ID) ni da detalle por objeto; en el carrito real `arucos` llega vacío.
        """
        import json
        import urllib.request
        try:
            if self.fuente_vision is not None:
                d = self.fuente_vision()
            elif self.vision_url:
                with urllib.request.urlopen(self.vision_url, timeout=1.5) as r:
                    d = json.load(r)
            else:
                raise ErrorCarrito("no hay sistema de visión configurado (pasa --vision URL a correr_programa.py)")
        except ErrorCarrito:
            raise
        except Exception as ex:
            raise ErrorCarrito(f"no pude leer el sistema de visión en {self.vision_url}: {ex}")
        o = d.get("obstacles") or {}
        return {"obstaculos": {"cantidad": o.get("count", 0), "clases": o.get("classes", []), "area_max_pct": o.get("max_area_pct", 0.0)},
                "arucos": d.get("arucos", []), "detalle": d.get("detalle", [])}

    def hay_persona(self, area_min_pct: float = 3.0) -> bool:
        """True si la cámara ve una persona que ocupa al menos `area_min_pct` % del cuadro (más porcentaje = más cerca)."""
        v = self.vision()
        return "person" in v["obstaculos"]["clases"] and v["obstaculos"]["area_max_pct"] >= area_min_pct

    def bateria(self):
        """Voltaje de la batería en V (None si el ESP32 todavía no lo ha reportado)."""
        self._bombear()
        return None if self._pwr[0] is None else self._pwr[0] / 1000

    def paro_presionado(self) -> bool:
        self._bombear()
        return self._pwr[1] is not None and self._pwr[1] < 1000

    def pose(self):
        self._bombear()
        return self.x, self.y, self.th

    def fijar_pose(self, x: float, y: float, grados: float):
        """Dile al carrito dónde está (por ejemplo al acoplar en una estación)."""
        self.x, self.y, self.th = x, y, grados

    def velocidad_maxima(self, v: float):
        self._enviar(f"VMAX {v}")

    def rearmar(self):
        self._enviar("REARME")
        self.esperar(0.5)

    def detener(self):
        self._enviar("STOP")

    def decir(self, texto: str):
        """Lo que Lumina diría en voz alta (por ahora solo se imprime)."""
        self._decir(f'Lumina: "{texto}"')
