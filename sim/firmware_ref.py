"""Firmware de referencia del ESP32 en Python, para el simulador de PC cuando no hay compilador de C++.

Hace lo mismo que firmware/motor_control/src/main.cpp (mismo protocolo, mismos tramos y mismas
protecciones), pero corre dentro del simulador y le habla al ESP32 virtual directamente.
Cuando instales gcc, usa el C++ (--firmware ...): es el que va al carrito real.
"""
from __future__ import annotations

import math

from nucleo.m0601 import trama

RPM = 2 * math.pi / 60
R, VIA = 0.051, 0.259
SIGNO_IZQ, SIGNO_DER = -1, 1   # 7-dic-2026: el M0601 ID 1 (ahora el izquierdo) gira al revés con +rpm (igual que main.cpp)
ID_IZQ, ID_DER = 1, 2   # 7-dic-2026: la izquierda es el ID 1 y la derecha el ID 2 (igual que main.cpp)
DE, PARO, BAT = 4, 34, 39
XSHUT = (32, 33, 15)
CICLO, LATIDO_MAX, REFLEJO_MM = 0.02, 1.0, 400
A_ACEL, A_FRENO = 0.5, 0.6      # m/s²: rampa de las ruedas (igual que main.cpp, 4-dic-2026)
MARGEN_MM = 450      # la boca de las guías en V queda hasta ~40 cm antes de la estación y el sensor la ve


def ang_dif(a, b):
    d = a - b
    while d > 180:
        d -= 360
    while d < -180:
        d += 360
    return d


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


class FirmwareRef:
    def __init__(self, sim, salir):
        self.sim, self.e, self.salir = sim, sim.esp32, salir     # salir(bytes): lo que sale por el USB
        self.arrancado = False

    def usb(self, texto: str):
        self.salir((texto + "\n").encode())

    # ---------------------------------------------------------------- arranque
    def setup(self):
        e, t = self.e, self.sim.t
        e.pin_mode(DE, "O", t)
        e.digital_write(DE, 0, t)
        e.uart2_begin(115200, 16, 17)
        for ident in (ID_IZQ, ID_DER):
            self.enviar(bytes([ident, 0xA0, 0, 0, 0, 0, 0, 0, 0, 2]))
        for g in XSHUT:
            e.pin_mode(g, "O", t)
            e.digital_write(g, 0, t)
        e.i2c_begin(21, 22)
        ok = e.vl_init(0x29) and e.vl_set_address(0x29, 0x33)
        for i, g in enumerate(XSHUT):
            e.digital_write(g, 1, t)
            ok = e.vl_init(0x29) and e.vl_set_address(0x29, 0x30 + i) and ok
        self.sensores_ok, self.imu_ok = ok, e.bno_ok()
        self.prim, self.falla, self.bloqueado = None, False, False
        self.s_izq = self.s_der = 0.0
        self.rpm_izq = self.rpm_der = 0
        self.v_rampa = [0.0, 0.0]       # velocidades que de verdad se mandan (izq, der), después de la rampa
        self.vmax = 0.35
        self.t_hb = -1e9
        self.t_ciclo = self.t_odo = self.t_rng = self.t_pwr = t
        self.linea = ""
        self.rng = [8190] * 4
        self.turno = 0
        self.torre = TorreFw(self)
        self.torre.setup(t)
        self.arrancado = True
        self.usb(f"ESP32 listo: sensores {'ok' if ok else 'CON FALLA'}, IMU {'ok' if self.imu_ok else 'CON FALLA'}")

    def enviar(self, t10: bytes):
        e, t = self.e, self.sim.t
        e.digital_write(DE, 1, t)
        e.uart2_write(t10, t)
        e.digital_write(DE, 0, t + 10 * 10 / 115200 + 0.0001)

    def rumbo(self):
        if not self.imu_ok or not self.e.bno_ok():
            return None
        return ang_dif(-self.e.bno_euler()[0], 0)

    # ---------------------------------------------------------------- ciclo de 20 ms (se llama cada 1 ms)
    def paso(self):
        e, t = self.e, self.sim.t
        if not e.vivo:
            self.arrancado = False
            return
        if not self.arrancado:
            return self.setup()
        self.leer_usb()
        self.torre.ciclo(t)                   # finales y pulsos: cada milisegundo (en el real, un timer aparte)
        if t - self.t_ciclo < CICLO:
            return
        dt, self.t_ciclo = t - self.t_ciclo, t
        rx = e.uart2_read(t)
        for k in range(0, len(rx) - 9, 10):
            r = rx[k:k + 10]
            from nucleo.m0601 import crc8_maxim
            if crc8_maxim(r[:9]) != r[9]:
                continue
            v = int.from_bytes(r[4:6], "big", signed=True)
            if r[0] == ID_IZQ:
                self.rpm_izq = SIGNO_IZQ * v
            elif r[0] == ID_DER:
                self.rpm_der = SIGNO_DER * v
        self.s_izq += self.rpm_izq * RPM * R * dt
        self.s_der += self.rpm_der * RPM * R * dt
        # sensores: frontal cada ciclo, uno de los otros en turno
        d = e.vl_read(0x30)
        self.rng[0] = 8190 if d < 0 else d
        self.turno = (self.turno + 1) % 3
        k = (1, 2, 3)[self.turno]
        d = e.vl_read(0x30 + k)
        self.rng[k] = 8190 if d < 0 else d
        # paro y latido
        paro = e.analog_mv(PARO) < 1000
        if paro and not self.falla:
            self.falla = True
            self.terminar("FAULT paro")
            self.torre.falla_paro()
        if self.prim and self.prim["t"] != "M" and t - self.t_hb > LATIDO_MAX:
            self.terminar("FAULT sin_latido")
        vl = vr = 0.0
        frenar = True
        if self.prim and not self.falla:
            vl, vr, frenar = self.control(dt)
        if frenar:
            vl = vr = 0.0
        if self.falla:
            self.v_rampa = [0.0, 0.0]   # con el paro el relé ya cortó la energía: no hay nada que suavizar
        else:
            self.rampa(vl, vr, dt)
        frenar = frenar and self.v_rampa == [0.0, 0.0]
        k = 1 / (R * RPM)
        self.obj_l = round(self.v_rampa[0] * k)
        self.obj_r = round(self.v_rampa[1] * k)
        fl = 0xFF if frenar else 0
        oi = SIGNO_IZQ * self.obj_l
        self.enviar(trama(ID_IZQ, 0x64, oi >> 8, oi, 0, 0, 0, fl, 0))
        od = SIGNO_DER * self.obj_r
        self.enviar(trama(ID_DER, 0x64, od >> 8, od, 0, 0, 0, fl, 0))
        if t - self.t_odo >= 0.1:
            self.t_odo = t
            th = self.rumbo()
            self.usb(f"ODO {int(t * 1000)} {self.s_izq:.4f} {self.s_der:.4f} {'nan' if th is None else f'{th:.2f}'} "
                     f"{self.rpm_izq * RPM * R:.3f} {self.rpm_der * RPM * R:.3f}")
            self.usb(f"MOT {self.obj_l} {self.obj_r} {1 if frenar else 0}")
        if t - self.t_rng >= 0.2:
            self.t_rng = t
            self.usb("RNG " + " ".join(map(str, self.rng)))
        if t - self.t_pwr >= 0.5:
            self.t_pwr = t
            self.usb(f"PWR {e.analog_mv(BAT) * 6} {e.analog_mv(PARO)}")

    def rampa(self, vl, vr, dt):
        """Lleva v_rampa hacia (vl, vr) sin pasar de A_ACEL al acelerar ni de A_FRENO al frenar; las dos ruedas por igual."""
        al, ar = self.v_rampa
        dl, dr = vl - al, vr - ar
        d = max(abs(dl), abs(dr))
        if d < 1e-6:
            self.v_rampa = [vl, vr]
            return
        frena = max(abs(vl), abs(vr)) < max(abs(al), abs(ar)) or vl * al < 0 or vr * ar < 0
        k = min(1.0, (A_FRENO if frena else A_ACEL) * dt / d)
        self.v_rampa = [al + dl * k, ar + dr * k]

    # ---------------------------------------------------------------- USB
    def leer_usb(self):
        datos = self.e.usb_read()
        if not datos:
            return
        self.linea += datos.decode(errors="replace")
        *lineas, self.linea = self.linea.split("\n")
        for ln in lineas:
            if ln.strip():
                self.orden(ln.split())

    def orden(self, p):
        self.t_hb = self.sim.t
        if p[0] in ORDENES_TORRE:
            return self.torre.orden(p)
        n = []
        try:
            n = [float(x) for x in p[1:]]
        except ValueError:
            return
        c = p[0]
        s = (self.s_izq + self.s_der) / 2
        if c == "HB":
            return
        if c == "STOP":
            self.torre.parar()
            return self.terminar("DONE stop")
        if c == "VMAX" and n:
            self.vmax = n[0]
            return
        if c == "RES":
            self.s_izq = self.s_der = 0.0
            return
        if c == "REARME":
            if self.e.analog_mv(PARO) > 1500:
                self.falla = False
                self.usb("EVT 0 REARMADO")
            else:
                self.usb("EVT 0 FAULT paro_presionado")
            return
        if self.falla:
            if n:
                self.usb(f"EVT {int(n[0])} FAULT falla_paro")
            return
        if c == "DRV" and len(n) >= 4:
            self.prim = dict(t="D", id=int(n[0]), dist=n[1], v=n[2], rumbo=n[3], s0=s, lento=0.0)
        elif c == "TRN" and len(n) >= 2:
            self.prim = dict(t="T", id=int(n[0]), rumbo=n[1], wmax=n[2] if len(n) > 2 else 0.6)
        elif c == "APR" and len(n) >= 4:
            self.prim = dict(t="A", id=int(n[0]), dist=n[1], v=n[2], frente=n[3], esperado=n[4] if len(n) > 4 else 0, s0=s, lento=0.0)
        elif c == "MAN" and len(n) >= 2:
            self.prim = dict(t="M", vl=n[0], vr=n[1], hasta=self.sim.t + 0.3)
        else:
            return
        self.bloqueado = False

    def terminar(self, evento):
        if self.prim and "id" in self.prim:
            self.usb(f"EVT {self.prim['id']} {evento}")
        elif evento.startswith("FAULT"):
            self.usb(f"EVT 0 {evento}")
        self.prim = None

    # ---------------------------------------------------------------- control
    def control(self, dt):
        p, t = self.prim, self.sim.t
        s = (self.s_izq + self.s_der) / 2
        real = abs((self.rpm_izq + self.rpm_der) / 2 * RPM * R)
        if p["t"] == "M":
            if t > p["hasta"]:
                self.prim = None
                return 0, 0, True
            if p["vl"] + p["vr"] > 0 and self.rng[0] < REFLEJO_MM:
                return 0, 0, True
            return clamp(p["vl"], -self.vmax, self.vmax), clamp(p["vr"], -self.vmax, self.vmax), False
        th = self.rumbo()
        if th is None:
            self.terminar("FAULT sin_imu")
            return 0, 0, True
        if p["t"] == "T":
            err = ang_dif(p["rumbo"], th)
            if abs(err) < 0.6:
                self.terminar("DONE")
                return 0, 0, True
            w = clamp(0.04 * err, -p["wmax"], p["wmax"])
            wf = math.copysign(max(abs(w), 0.08), w if w else 1)
            return -wf * VIA / 2, wf * VIA / 2, False
        hecho = abs(s - p["s0"])
        resto = abs(p["dist"]) - hecho
        sig = -1 if p["dist"] < 0 else 1
        f = self.rng[0]
        if p["t"] == "D":
            if resto <= 0.003:
                self.terminar("DONE")
                return 0, 0, True
            if sig > 0:
                if f < REFLEJO_MM:
                    if not self.bloqueado:
                        self.usb(f"EVT {p['id']} BLOCKED {f}")
                    self.bloqueado = True
                elif self.bloqueado and f > 500:
                    self.bloqueado = False
                    self.usb(f"EVT {p['id']} CLEAR")
                if self.bloqueado:
                    return 0, 0, True
            p["lento"] = p["lento"] + dt if real < 0.01 else 0.0     # sin sensor trasero: detecta que está atascado
            if p["lento"] > 1.5:
                self.terminar("FAULT atascado")
                return 0, 0, True
            v = sig * min(p["v"], self.vmax, math.sqrt(2 * 0.3 * resto) + 0.02)
            w = clamp(0.05 * ang_dif(p["rumbo"], th), -0.5, 0.5)
            return v - w * VIA / 2, v + w * VIA / 2, False
        if resto <= 0 or (p["frente"] > 0 and f <= p["frente"] * 10):
            self.terminar("DONE")
            return 0, 0, True
        if p["esperado"] > 0:
            esp = (p["esperado"] - hecho * 100) * 10
            if f < esp - MARGEN_MM:
                if not self.bloqueado:
                    self.usb(f"EVT {p['id']} BLOCKED {f}")
                self.bloqueado = True
            elif self.bloqueado and f > esp - MARGEN_MM + 100:
                self.bloqueado = False
                self.usb(f"EVT {p['id']} CLEAR")
            if self.bloqueado:
                return 0, 0, True
        p["lento"] = p["lento"] + dt if real < 0.01 and hecho > 0.02 else 0.0
        if p["lento"] > 0.4:
            self.terminar("DONE topes")
            return 0, 0, True
        return p["v"], p["v"], False


# ------------------------------------------------------------------ torre: elevador y empujador (A4988 + NEMA 17)
# PROPUESTA del 4-dic-2026 (PLAN.md, Etapa 8): todavía NO está en firmware/motor_control/src/main.cpp. Falta que Mario
# apruebe las órdenes; hasta entonces solo existe en el simulador. Órdenes nuevas (Jetson -> ESP32):
#   HOME id ELEV|EMP|TODO     home con los finales (TODO: primero el empujador, luego el elevador)
#   ELEV id altura_m [v_m/s]  plataforma (cara de arriba, desde el piso) a esa altura; máx. 10 mm/s
#   EMP id pos_m [v_m/s]      empujador a esa posición desde su home (0 a 0.250 m); máx. 80 mm/s
#   TORQUE id 1|0             ENABLE: 1 = fuerza sin mover; 0 = motores sueltos (se pierde el home)
# Respuestas: EVT id DONE home|elev|emp|torque|suelto|stop, EVT id FAULT <motivo>, y cada 0.2 s:
#   TWR elev_mm emp_mm homeE homeP fc1 fc2 fc3 fc4 en      (elev_mm y emp_mm = -1 sin home; fcN = 1 presionado o cable roto)
STEP_E, DIR_E, STEP_P, DIR_P, EN_PASOS = 25, 26, 27, 14, 13
FC1, FC2, FC3, FC4 = 18, 19, 23, 35
DIR_SUBIR, DIR_ADELANTE = 1, 1           # qué nivel de DIR sube el elevador / adelanta el empujador: se calibra (Etapa 12)
PASOS_MM_E = 3200 / 2.0                  # 1/16 de paso y husillo TR8 de 1 entrada (2 mm/vuelta, a verificar): 1600 pasos/mm
PASOS_MM_P = 3200 / (math.pi * 30.0)     # piñón m1.5 de 20 dientes, Ø 30 mm: 33.95 pasos/mm
H_HOME_MM, H_MAX_MM = 383.5, 823.5       # FC1/FC2 hacen clic a 38.35 cm; lo más alto que se trabaja, 82.35 cm (guía 3.48)
EMP_MAX_MM, EMP_HOME_TOL_MM = 250.0, 5.0
V_E_MAX, V_E, A_E = 12.0, 12.0, 20.0     # mm/s: 12 V y husillo de 2 mm conservan margen ×2 con 6 fixtures (modelo, 4-dic); con VMOT a 18 V, 20
V_P_MAX, V_P, A_P = 80.0, 80.0, 300.0     # 80 mm/s: lo de la guía
V_HOME_E, V_LENTO_E, V_HOME_P, V_LENTO_P = 10.0, 2.0, 40.0, 5.0
DISPAREJO_MM = 2.0                       # si un final del elevador entra y el otro no en 2 mm: los husillos no van parejos
RECORRIDO_E_MM, RECORRIDO_P_MM = 480.0, 300.0
TOL_FINAL_MM = 1.5                       # ir al home (0) pisa su final a propósito: solo es falla si lo pisa más arriba/afuera
ORDENES_TORRE = ("HOME", "ELEV", "EMP", "TORQUE")


class TorreFw:
    def __init__(self, fw):
        self.fw = fw

    def setup(self, t):
        e = self.fw.e
        e.pin_mode(EN_PASOS, "O", t)
        e.digital_write(EN_PASOS, 1, t)                    # sueltos hasta que se pida
        for g in (FC1, FC2, FC3):
            e.pin_mode(g, "U", t)                          # NC con COM a GND: libre 0, presionado o cable roto 1
        e.pin_mode(FC4, "I", t)                            # pull-up externo de 10 kΩ (el GPIO 35 no tiene)
        self.ge = e.stepper(STEP_E, DIR_E, t, invertir_dir=DIR_SUBIR == 0)
        self.gp = e.stepper(STEP_P, DIR_P, t, invertir_dir=DIR_ADELANTE == 0)
        self.home_e = self.home_p = False
        self.te = self.tp = None                           # tarea del elevador y del empujador
        self.en = False
        self.t_twr = t

    # ------------------------------------------------------------ utilidades
    def fc(self, g):
        return self.fw.e.digital_read(g) == 1

    def fuerza(self, si):
        self.en = si
        self.fw.e.digital_write(EN_PASOS, 0 if si else 1, self.fw.sim.t)

    def h_mm(self):
        return H_HOME_MM + self.ge.pos / PASOS_MM_E

    def p_mm(self):
        return self.gp.pos / PASOS_MM_P

    def fin(self, eje, evento):
        tarea = self.te if eje == "E" else self.tp
        if eje == "E":
            self.te = None
        else:
            self.tp = None
        if tarea:
            if tarea.get("luego") and evento.startswith("DONE"):
                return self.empezar_home_e(tarea["id"])     # HOME TODO: el empujador ya está; sigue el elevador
            self.fw.usb(f"EVT {tarea['id']} {evento}")

    def parar(self, evento="DONE stop"):
        for g, tarea in ((self.ge, self.te), (self.gp, self.tp)):
            if tarea and tarea["tipo"] == "home":
                g.parar_ya()
                tarea["luego"] = False
            else:
                g.parar()
        for eje in ("E", "P"):
            self.fin(eje, evento)

    def falla_paro(self):
        """Paro: sin pulsos, ENABLE en 1, home perdido (los pasos ya no se pueden confiar). Solo REARME + HOME lo arregla."""
        self.ge.parar_ya()
        self.gp.parar_ya()
        self.fuerza(False)
        self.home_e = self.home_p = False
        for tarea in (self.te, self.tp):
            if tarea:
                tarea["luego"] = False
        for eje in ("E", "P"):
            self.fin(eje, "FAULT paro")

    # ------------------------------------------------------------ órdenes
    def orden(self, p):
        fw = self.fw
        try:
            ident = int(p[1])
        except (IndexError, ValueError):
            return
        if fw.falla:
            return fw.usb(f"EVT {ident} FAULT falla_paro")
        c = p[0]
        if c == "TORQUE":
            if len(p) > 2 and p[2] == "1":
                self.fuerza(True)
                return fw.usb(f"EVT {ident} DONE torque")
            self.parar()
            self.fuerza(False)
            self.home_e = self.home_p = False
            return fw.usb(f"EVT {ident} DONE suelto")
        if c == "HOME":
            eje = p[2] if len(p) > 2 else "TODO"
            if eje in ("EMP", "TODO"):
                if self.tp or self.te:
                    return fw.usb(f"EVT {ident} FAULT ocupado")
                self.fuerza(True)
                self.home_p = False
                self.tp = {"id": ident, "tipo": "home", "fase": "inicio", "luego": eje == "TODO"}
                return None
            if eje == "ELEV":
                if self.te or self.tp:
                    return fw.usb(f"EVT {ident} FAULT ocupado")
                if not self.home_p or self.p_mm() > EMP_HOME_TOL_MM:
                    return fw.usb(f"EVT {ident} FAULT empujador_fuera")
                return self.empezar_home_e(ident)
            return fw.usb(f"EVT {ident} FAULT eje_desconocido")
        try:
            n = [float(x) for x in p[2:]]
        except ValueError:
            return None
        if not n:
            return None
        if c == "ELEV":
            mm, v = n[0] * 1000, min(V_E_MAX, n[1] * 1000 if len(n) > 1 and n[1] > 0 else V_E)
            if self.te:
                return fw.usb(f"EVT {ident} FAULT ocupado")
            if not self.home_e:
                return fw.usb(f"EVT {ident} FAULT sin_home")
            if not self.home_p or self.p_mm() > EMP_HOME_TOL_MM or self.tp:
                return fw.usb(f"EVT {ident} FAULT empujador_fuera")     # la placa del empujador chocaría con la pila
            if not H_HOME_MM <= mm <= H_MAX_MM:
                return fw.usb(f"EVT {ident} FAULT fuera_de_rango")
            if mm > self.h_mm() and self.fc(FC4):
                return fw.usb(f"EVT {ident} FAULT tope")
            self.fuerza(True)
            self.ge.mover_a((mm - H_HOME_MM) * PASOS_MM_E, v * PASOS_MM_E, A_E * PASOS_MM_E)
            self.te = {"id": ident, "tipo": "mover"}
        elif c == "EMP":
            mm, v = n[0] * 1000, min(V_P_MAX, n[1] * 1000 if len(n) > 1 and n[1] > 0 else V_P)
            if self.tp:
                return fw.usb(f"EVT {ident} FAULT ocupado")
            if not self.home_p:
                return fw.usb(f"EVT {ident} FAULT sin_home")
            if self.te:
                return fw.usb(f"EVT {ident} FAULT elevador_moviendose")
            if not 0 <= mm <= EMP_MAX_MM:
                return fw.usb(f"EVT {ident} FAULT fuera_de_rango")
            self.fuerza(True)
            self.gp.mover_a(mm * PASOS_MM_P, v * PASOS_MM_P, A_P * PASOS_MM_P)
            self.tp = {"id": ident, "tipo": "mover"}
        return None

    def empezar_home_e(self, ident):
        self.fuerza(True)
        self.home_e = False
        self.te = {"id": ident, "tipo": "home", "fase": "inicio"}

    # ------------------------------------------------------------ cada milisegundo
    def ciclo(self, t):
        f1, f2, f3, f4 = self.fc(FC1), self.fc(FC2), self.fc(FC3), self.fc(FC4)
        ge, gp = self.ge, self.gp
        # protecciones: un final presionado lejos de su home detiene el eje (un cable roto se lee igual, a propósito)
        if self.te and self.te["tipo"] == "mover":
            if ge.v > 0 and f4:
                ge.parar_ya()
                self.home_e = False
                self.fin("E", "FAULT tope")
            elif ge.v < 0 and (f1 or f2) and self.h_mm() - H_HOME_MM > TOL_FINAL_MM:
                ge.parar_ya()
                self.home_e = False
                self.fin("E", "FAULT final_elev")
            elif not ge.corriendo:
                self.fin("E", "DONE elev")
        if self.tp and self.tp["tipo"] == "mover":
            if gp.v < 0 and f3 and self.p_mm() > TOL_FINAL_MM:
                gp.parar_ya()
                self.home_p = False
                self.fin("P", "FAULT final_emp")
            elif not gp.corriendo:
                self.fin("P", "DONE emp")
        if self.tp and self.tp["tipo"] == "home":
            self._home(self.tp, gp, (f3,), PASOS_MM_P, V_HOME_P, V_LENTO_P, A_P, RECORRIDO_P_MM, "P")
        if self.te and self.te["tipo"] == "home":
            if f4 and ge.v > 0:
                ge.parar_ya()
                self.fin("E", "FAULT tope")
            else:
                self._home(self.te, ge, (f1, f2), PASOS_MM_E, V_HOME_E, V_LENTO_E, A_E, RECORRIDO_E_MM, "E")
        if t - self.t_twr >= 0.2:
            self.t_twr = t
            em = f"{self.h_mm():.1f}" if self.home_e else "-1"
            pm = f"{self.p_mm():.1f}" if self.home_p else "-1"
            self.fw.usb(f"TWR {em} {pm} {int(self.home_e)} {int(self.home_p)} {int(f1)} {int(f2)} {int(f3)} {int(f4)} {int(self.en)}")

    def _home(self, tarea, g, finales, ppm, v_rapido, v_lento, acel, recorrido, eje):
        """Despegar del final si ya estaba presionado → bajar/regresar hasta los finales → retirarse 3 mm → acercarse lento."""
        alguno, todos = any(finales), all(finales)
        fase = tarea["fase"]
        if fase == "inicio":
            g.fijar_pos(0)
            if alguno:
                tarea["fase"] = "despegar"
                g.mover_a(5 * ppm, v_rapido * ppm, acel * ppm * 4)
            else:
                tarea.update(fase="buscar", desde=0.0, primero=None)
                g.correr(-1, v_rapido * ppm, acel * ppm * 4)
        elif fase == "despegar" and not g.corriendo:
            if alguno:
                return self.fin(eje, "FAULT final_trabado")      # sigue presionado tras 5 mm: final pegado o cable roto
            tarea.update(fase="buscar", desde=g.pos, primero=None)
            g.correr(-1, v_rapido * ppm, acel * ppm * 4)
        elif fase in ("buscar", "acercar"):
            if alguno and tarea["primero"] is None:
                tarea["primero"] = g.pos
            if todos:
                g.parar_ya()
                if fase == "buscar":
                    tarea["fase"] = "retirar"
                    g.mover_a(g.pos + 3 * ppm, v_lento * 2 * ppm, acel * ppm)
                else:
                    g.fijar_pos(0)
                    if eje == "E":
                        self.home_e = True
                    else:
                        self.home_p = True
                    self.fin(eje, "DONE home")
            elif tarea["primero"] is not None and tarea["primero"] - g.pos > DISPAREJO_MM * ppm:
                g.parar_ya()
                self.fin(eje, "FAULT elevador_disparejo" if eje == "E" else "FAULT final_emp")
            elif tarea["desde"] - g.pos > recorrido * ppm:
                g.parar_ya()
                self.fin(eje, "FAULT home_no_encontrado")    # motor sin fuerza, desconectado o final que nunca entra
        elif fase == "retirar" and not g.corriendo:
            if alguno:
                return self.fin(eje, "FAULT final_trabado")
            tarea.update(fase="acercar", desde=g.pos, primero=None)
            g.correr(-1, v_lento * ppm, acel * ppm * 4)
        return None
