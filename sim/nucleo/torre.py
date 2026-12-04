"""Torre del carrito: elevador (2 NEMA 17 con husillo TR8), empujador (NEMA 17 con piñón y cremallera), sus 3 A4988 y
los 4 finales de carrera. Datos: guía de armado 3.48 (alturas, ya 8.5 mm más abajo por la cinta real a 82.15 cm) y planos
eléctricos rev. 3.29 (pines, drivers, borneras J7–J9, finales).

Qué simula:
- A4988: VMOT (8–35 V; llega del relé por J1, así que el paro le corta la potencia), VDD (3.3 V del ESP32), ENABLE
  (0 = con fuerza; pull-up de 10 kΩ: sueltos al arrancar), RESET unido a SLEEP, micropasos por MS1–MS3, nivel lógico
  de STEP/DIR contra VDD (con VDD a 5 V no entiende los 3.3 V del ESP32), corriente por Vref (I = Vref / (8 · Rs)),
  temperatura con apagado térmico, y el daño al conectar o desconectar un motor con el driver con potencia.
- NEMA 17HS4401 (hoja: 1.7 A, 1.5 Ω, 2.8 mH, 0.40 N·m, 54 g·cm²): par disponible que cae con la velocidad (la fuerza
  contraelectromotriz y la inductancia no dejan subir la corriente) y pérdida de pasos si la carga pide más de lo que hay.
  Hilos por bobina: una bobina al revés invierte el giro; bobinas cruzadas o un hilo suelto: vibra sin girar.
- Elevador: 2 husillos con STEP y DIR compartidos. Si un lado se atrasa la plataforma se ladea y a los 3 mm se traba.
  Husillo de 1 entrada (2 mm/vuelta, autobloqueante: sin fuerza no baja) o el plan B de 4 entradas (8 mm/vuelta: baja solo).
- Empujador: piñón m1.5 de 20 dientes (Ø 30 mm primitivo), carrera de 25 cm y topes mecánicos.
- Finales NC: FC1/FC2 (home del elevador izq./der. a 38.35 cm), FC3 (home del empujador), FC4 (tope superior, solo lado
  derecho: abre a 83.15 cm). Los pisa la propia torre; los de "a mano" del circuito siguen sirviendo para simular un cable roto.
- VL53L0X de la pila: distancia del sensor (colgado del marco de arriba) a lo más alto de la pila.

Qué NO simula: el servo de la uña, los fixtures moviéndose con el empujador o la banda, resonancias del motor a pasos, la
vibración real al perder pasos ni los picos que absorben los capacitores de 100 µF. Los pulsos se entregan por milisegundo.
Lo marcado con ~ es estimado: se ajusta al medir el carrito (Etapa 12 de la guía).
"""
from __future__ import annotations

import math

from .electrico import DRIVERS, NEMAS

G = 9.81
# ------------------------------------------------------------------ NEMA 17HS4401 y A4988
PASOS_VUELTA = 200
KT = 0.40 / 1.7                 # N·m por A (0.40 N·m a 1.7 A, las dos fases)
R_FASE, L_FASE = 1.5, 2.8e-3
J_ROTOR = 54e-7                 # kg·m²
POLOS = 50                      # pares de polos: un ciclo eléctrico = 4 pasos completos
RDS_ON = 0.75                   # Ω por puente del A4988 (0.32 + 0.43)
R_TERMICA, TAU_TERMICA, T_AMB = 70.0, 20.0, 25.0     # ~ placa Pololu sin disipador: ~1 A sin calentarse de más
T_APAGADO, T_REGRESO = 165.0, 150.0                   # apagado térmico del A4988 y su histéresis
W_ENGANCHE = 2 * math.pi * 1.0  # ~ rad/s: por debajo de ~1 vuelta/s el rotor vuelve a engancharse tras perder pasos
MICROPASOS = {(0, 0, 0): 1, (1, 0, 0): 2, (0, 1, 0): 4, (1, 1, 0): 8, (1, 1, 1): 16}
# ------------------------------------------------------------------ elevador (alturas = cara de arriba de la plataforma)
H_HOME = 0.3835                 # FC1 y FC2 hacen clic (guía 3.48)
H_TOPE_ABAJO = H_HOME - 0.004   # ~ la palanca del final ya no cede: tope mecánico
H_FC4 = 0.8315                  # FC4 abre (lo pisa la cara de arriba del brazo derecho)
H_TOPE_ARRIBA = 0.8355          # ~ tope mecánico arriba
H_TRABAJO_MAX = 0.8235          # descarga con 1 fixture: lo más alto que se usa
H_CARGA0 = 0.8185               # para cargar con la pila vacía (3 mm bajo la cinta)
PASO_PILA = 0.070
HUSILLO_DM = 0.007              # ~ diámetro medio del TR8
MU_HUSILLO = 0.20               # ~ tuerca de latón con grasa
M_PLATAFORMA = 0.6              # ~ kg, plataforma impresa con tuercas y baleros
M_FIXTURE = 1.0                 # ~ kg, fixture con ECU
F_ROCE_ELEV = 3.0               # ~ N por lado (varillas y SC8UU)
J_HUSILLO = 1.9e-6              # kg·m², TR8 de 60 cm de acero
LADEO_MAX = 0.003               # m de diferencia entre lados a la que la plataforma se traba en las varillas
SEP_HUSILLOS = 0.330            # m entre husillos (z = ±0.165)
V_CAIDA = 0.03                  # ~ m/s a la que baja sola con un husillo que no se autobloquea
# ------------------------------------------------------------------ empujador
R_PINON = 0.015
CARRERA = 0.250
P_TOPE_ATRAS, P_TOPE_ADELANTE = -0.004, 0.262        # ~ topes mecánicos (FC3 hace clic en 0)
M_CARRO = 0.5                   # ~ kg
F_ROCE_EMP = 3.0                # ~ N
# ------------------------------------------------------------------ VL53L0X de la pila
Y_VL_PILA = 1.030               # ~ m, cuelga del larguero de arriba mirando hacia abajo
P0_GUIA, LOAD0_GUIA = 0.008, 0.8185                   # referencias del modelo 3D (D.P0 y D.LOAD0 de la guía)


class Driver:
    """Un A4988 en su zócalo: lee sus pines en el circuito, se calienta y se puede dañar."""

    def __init__(self, n: int, nombre: str):
        self.n, self.id, self.nombre = n, DRIVERS[n - 1], nombre
        self.vref, self.rs = 0.80, 0.100           # guía: 0.80 V con R100 (0.54 V con R068) → 1.0 A
        self.temp = T_AMB
        self.apagado_termico = False
        self.firma = None
        self.e: dict = {}
        self._visto = None                          # (c.v, c.redes, …) de la última lectura: si no cambió, no se relee

    @property
    def i_lim(self) -> float:
        return self.vref / (8 * self.rs)

    def leer(self, c) -> dict:
        v = self._visto
        if v and v[0] is c.v and v[1] is c.redes and v[2] == len(c.danos) and v[3] == self.apagado_termico:
            return self.e                           # el circuito no se reevaluó: los pines dicen lo mismo
        self._visto = (c.v, c.redes, len(c.danos), self.apagado_termico)
        p = self.id
        vdd, vmot = c.dif(f"{p}.VDD", f"{p}.LGND"), c.dif(f"{p}.VMOT", f"{p}.PGND")
        logica = 3.0 <= vdd <= 5.5 and p not in c.danos and c.red(f"{p}.LGND") == c.red("BAT.-")

        def nivel(pin):
            v = c.volt(f"{p}.{pin}")
            if v is None or not logica:
                return None
            v -= c.volt(f"{p}.LGND") or 0.0
            return 1 if v >= 0.7 * vdd else 0 if v <= 0.3 * vdd else None

        motivo = ""
        ms = tuple(nivel(f"MS{k}") or 0 for k in (1, 2, 3))        # MS1–MS3 traen pull-down adentro
        micro = MICROPASOS.get(ms)
        if micro is None:
            micro = MICROPASOS[(ms[0], ms[1], 0)]                    # combinación que la hoja no documenta (NO COMPROBADO)
        rst_ok = c.unidos(f"{p}.RST", f"{p}.SLP") or nivel("RST") == 1
        despierto = rst_ok and nivel("SLP") != 0                    # SLEEP tiene pull-up de 10 kΩ en la placa Pololu
        en = nivel("EN")
        habilitado = en != 1                                          # al aire: se toma como habilitado (NO COMPROBADO)
        sentido = nivel("DIR")
        if p in c.danos:
            motivo = c.danos[p]
        elif vdd < 3.0:
            motivo = "sin 3.3 V en VDD: no entiende ninguna señal"
        elif vdd > 5.5:
            motivo = f"VDD a {vdd:.1f} V: fuera de rango"
        elif not logica:
            motivo = "su tierra de lógica no llega a la tierra común"
        elif vmot < 8.0:
            motivo = "sin 12 V en VMOT (¿relé abierto por el paro, J1 o el fusible de motores?)"
        elif not rst_ok:
            motivo = "RESET al aire: falta el puente RESET–SLEEP"
        elif not despierto:
            motivo = "SLEEP en 0: el driver está dormido"
        elif self.apagado_termico:
            motivo = f"apagado por temperatura ({self.temp:.0f} °C): Vref muy alto o sin disipador"
        elif not habilitado:
            motivo = "ENABLE en 1: motor suelto, sin fuerza"
        energia = motivo == ""
        # un STEP de 3.3 V solo se entiende si VDD no pasa de 3.3 / 0.7 = 4.7 V
        self.e = {"logica": logica, "vdd": round(vdd, 2), "vmot": round(vmot, 1), "micro": micro, "ms": ms,
                  "habilitado": habilitado, "despierto": despierto, "dir": sentido, "energia": energia,
                  "potencia": logica and vmot >= 8.0 and p not in c.danos, "step_ok": logica and 3.3 >= 0.7 * vdd,
                  "motivo": motivo or ("listo, con fuerza" + ("" if micro == 16 else f" (OJO: micropaso 1/{micro}, se esperaba 1/16)"))}
        return self.e

    def calentar(self, h: float):
        p = self.i_lim ** 2 * RDS_ON if self.e.get("energia") else 0.0      # el chopper mantiene la corriente aunque no gire
        self.temp += (T_AMB + p * R_TERMICA - self.temp) * h / TAU_TERMICA
        if self.temp >= T_APAGADO:
            self.apagado_termico = True
        elif self.temp <= T_REGRESO:
            self.apagado_termico = False


class Motor:
    """Un NEMA 17 visto desde su eje: posición lineal de lo que mueve (m) y la posición que le mandan los pulsos."""

    def __init__(self, ident: str, k: float, x0: float):
        self.id, self.nombre = ident, NEMAS[ident]
        self.k = k                      # m por radián del eje (husillo: avance / 2π; piñón: radio)
        self.x = x0                     # posición real
        self.xe = x0                    # posición que manda el driver (electrica, en m)
        self.desfase = 0.0              # xe − x cuando está enganchado (múltiplo de un ciclo eléctrico)
        self.enganchado = False
        self.atascado = False
        self.v = 0.0
        self.driver: Driver | None = None
        self.bobinas = "sin conectar"
        self.signo = 0
        self.zumba = False
        self.con_fuerza = False
        self.dxe = 0.0
        self.potencia = 0.0             # W mecánicos (para la corriente de 12 V)

    @property
    def ciclo(self) -> float:
        return self.k * 2 * math.pi / POLOS

    @property
    def perdidos(self) -> float:
        """Pasos completos de diferencia entre lo que mandaron los pulsos y donde quedó el eje."""
        return round(self.desfase / (self.k * 2 * math.pi / PASOS_VUELTA), 1)


def par_disponible(i_lim: float, vmot: float, w: float) -> float:
    """Par que el motor puede dar girando a w rad/s con el chopper del A4988 a i_lim."""
    w = abs(w)
    z = math.hypot(R_FASE, POLOS * w * L_FASE)
    return KT * min(i_lim, max(0.0, (vmot - KT * w) / z))


def par_tornillo(f_axial: float, avance: float) -> float:
    """Par para mover la tuerca contra una fuerza axial (positiva = se opone al movimiento). Negativo: el husillo gira solo."""
    tan_l = avance / (math.pi * HUSILLO_DM)
    if f_axial >= 0:
        return f_axial * HUSILLO_DM / 2 * (MU_HUSILLO + tan_l) / (1 - MU_HUSILLO * tan_l)
    return -f_axial * HUSILLO_DM / 2 * (MU_HUSILLO - tan_l) / (1 + MU_HUSILLO * tan_l)


class Torre:
    def __init__(self, circuito, esp32):
        self.c, self.esp = circuito, esp32
        self.drivers = [Driver(1, "elevador izquierdo"), Driver(2, "elevador derecho"), Driver(3, "empujador")]
        self.avance = 0.002                          # m por vuelta del husillo (1 entrada; plan B: 0.008)
        self.fixtures = 0                            # fixtures en la pila
        self.pasos_step = {"A1": None, "A2": None, "A3": None}
        k = self.avance / (2 * math.pi)
        self.motores = {"M3": Motor("M3", k, 0.55), "M4": Motor("M4", k, 0.55), "M5": Motor("M5", R_PINON, 0.06)}
        self._redes = None
        self._gens: tuple = ()
        self._mapa: dict[str, tuple] = {}
        self.avisos: list[str] = []

    # ------------------------------------------------------------ ajustes desde la página
    def poner_avance(self, avance: float):
        """Cambia el husillo (2 mm de 1 entrada u 8 mm del plan B) sin mover la plataforma."""
        self.avance = avance
        for m in (self.motores["M3"], self.motores["M4"]):
            m.k = avance / (2 * math.pi)
            m.enganchado = False

    def olvidar_cableado(self):
        """Tras reiniciar el cableado o cambiar piezas: no cuenta como conectar un motor en caliente."""
        for d in self.drivers:
            d.firma = None

    def reparar(self):
        for d in self.drivers:
            d.temp, d.apagado_termico = T_AMB, False
        self.olvidar_cableado()

    # ------------------------------------------------------------ cableado de las bobinas
    def _bobinas(self, m: str):
        """(driver, estado, signo) del motor m según a qué salidas de driver llega cada uno de sus 4 hilos."""
        c = self.c
        sal = {}
        for w in ("A+", "A-", "B+", "B-"):
            sal[w] = [(d, o) for d in DRIVERS for o in ("1A", "1B", "2A", "2B") if c.unidos(f"{m}.{w}", f"{d}.{o}")]
        drv = {d for hs in sal.values() for d, _ in hs}
        if not drv:
            return None, "sin conectar", 0
        if len(drv) > 1 or any(len(h) > 1 for h in sal.values()):
            return sorted(drv)[0], "hilos en corto o en dos drivers", 0
        d = drv.pop()
        if any(not h for h in sal.values()):
            return d, "un hilo suelto: la bobina queda abierta", 0
        o = {w: sal[w][0][1] for w in sal}
        if len({o["A+"][0], o["A-"][0]}) != 1 or len({o["B+"][0], o["B-"][0]}) != 1:
            return d, "bobinas cruzadas (un hilo de cada bobina en el mismo par)", 0
        s_a = 1 if o["A+"][1] == "A" else -1
        s_b = 1 if o["B+"][1] == "A" else -1
        cambio = -1 if o["A+"][0] == "2" else 1          # bobinas A y B intercambiadas: también invierte el giro
        return d, "ok", s_a * s_b * cambio

    def _cableado(self):
        gens = tuple(self.esp.pasos)
        if self.c.redes is self._redes and gens == self._gens:
            return
        self._redes, self._gens = self.c.redes, gens
        self._mapa = {m: self._bobinas(m) for m in self.motores}
        for d in self.drivers:
            d_step = [g for g in self.esp.pasos if self.c.unidos(f"E.{g}", f"{d.id}.STEP")]
            self.pasos_step[d.id] = d_step

    # ------------------------------------------------------------ cada milisegundo
    def paso(self, h: float, t: float):
        c = self.c
        self.avisos = []
        pulsos = self.esp.avanzar_pasos(h, t)
        self._cableado()
        por_driver = {}
        for d in self.drivers:
            d.leer(c)
            d.calentar(h)
            n = sum(pulsos.get(g, 0.0) for g in (self.pasos_step[d.id] or ())) if d.e["step_ok"] else 0.0
            por_driver[d.id] = n
        # conectar o desconectar un motor con el driver con potencia lo quema (regla de la guía)
        for d in self.drivers:
            firma = tuple(sorted((m, est, s) for m, (dd, est, s) in self._mapa.items() if dd == d.id))
            if d.firma is not None and firma != d.firma and d.e["potencia"] and d.id not in c.danos:
                c.danos[d.id] = (f"A4988 #{d.n}: se conectó o desconectó un motor con el driver encendido "
                                 "(el pico de la bobina lo quema). Hazlo solo con el paro apretado.")
            d.firma = firma
        i_12v = 0.0
        for ident, m in self.motores.items():
            dd, est, s = self._mapa[ident]
            m.driver = next((d for d in self.drivers if d.id == dd), None)
            m.bobinas, m.signo = est, s
            d = m.driver
            m.dxe = 0.0
            m.con_fuerza = bool(d and d.e["energia"] and est == "ok")
            m.zumba = bool(d and d.e["energia"] and est != "ok" and est != "sin conectar")
            if d and m.con_fuerza and por_driver[d.id]:
                sentido = 1 if d.e["dir"] == 1 else -1
                m.dxe = por_driver[d.id] * (2 * math.pi / PASOS_VUELTA) / d.e["micro"] * sentido * s * m.k
            if d and d.e["energia"]:
                i_12v += (d.i_lim ** 2 * (R_FASE + RDS_ON) + abs(m.potencia)) / max(d.e["vmot"], 8.0) / 0.9
        c.i_pasos = i_12v
        self._elevador(h)
        self._empujador(h)
        self._finales()

    # ------------------------------------------------------------ mecánica
    def _mover(self, m: Motor, h: float, par_carga, lim_bajo: float, lim_alto: float, j_eff: float):
        """Avanza un motor: lo sigue si el par alcanza, si no se atasca (pierde pasos). par_carga(sentido) en N·m."""
        x0 = m.x
        d = m.driver
        if not m.con_fuerza:
            m.enganchado = False
            m.atascado = m.zumba
            m.v = 0.0
            m.potencia = 0.0
            return
        if not m.enganchado:                       # al dar fuerza el rotor salta al polo más cercano (± 2 pasos)
            m.desfase = round((m.xe - m.x) / m.ciclo) * m.ciclo
            m.enganchado, m.atascado = True, False
        m.xe += m.dxe
        objetivo = m.xe - m.desfase if not m.atascado else m.x
        v_obj = (objetivo - x0) / h
        w = v_obj / m.k
        alfa = (v_obj - m.v) / h / m.k
        sentido = 1 if v_obj > 0 else -1 if v_obj < 0 else 0
        req = j_eff * abs(alfa) + max(0.0, par_carga(sentido))
        disp = par_disponible(d.i_lim, d.e["vmot"], w)
        if m.atascado:
            w_cmd = abs(m.dxe / h / m.k)
            if w_cmd < W_ENGANCHE and max(0.0, par_carga(0)) <= par_disponible(d.i_lim, d.e["vmot"], 0.0):
                m.desfase = round((m.xe - m.x) / m.ciclo) * m.ciclo       # se vuelve a enganchar: los pasos perdidos quedan
                m.atascado = False
            m.v, m.potencia = 0.0, 0.0
            return
        if objetivo < lim_bajo or objetivo > lim_alto or req > disp:
            m.atascado = True                      # se queda donde está: los pulsos siguen y el rotor ya no los sigue
            m.x = min(max(m.x, lim_bajo), lim_alto)
            m.desfase = m.xe - m.x
            m.v, m.potencia = 0.0, 0.0
            return
        m.x, m.v = objetivo, v_obj
        m.potencia = req * abs(w)

    def _elevador(self, h: float):
        iz, de = self.motores["M3"], self.motores["M4"]
        antes = (iz.x, de.x)
        w_lado = (M_PLATAFORMA + self.fixtures * M_FIXTURE) * G / 2
        j_eff = J_ROTOR + J_HUSILLO + (M_PLATAFORMA + self.fixtures * M_FIXTURE) / 2 * iz.k ** 2

        def carga(sentido):          # par en el eje de un motor del elevador: subir (+1), bajar (−1) o sostenerse (0)
            if sentido > 0:
                return par_tornillo(w_lado + F_ROCE_ELEV, self.avance)
            if sentido < 0:
                return par_tornillo(F_ROCE_ELEV - w_lado, self.avance)
            return -par_tornillo(-w_lado, self.avance)        # para no bajar solo (≤ 0 si el husillo se autobloquea)

        for m in (iz, de):
            self._mover(m, h, carga, H_TOPE_ABAJO, H_TOPE_ARRIBA, j_eff)
            if not m.con_fuerza and par_tornillo(-w_lado, self.avance) < 0 and m.x > H_TOPE_ABAJO:
                m.x = max(H_TOPE_ABAJO, m.x - V_CAIDA * h)      # husillo de 4 entradas sin fuerza: la plataforma baja sola
            elif m.con_fuerza and not m.atascado and carga(0) > par_disponible(m.driver.i_lim, m.driver.e["vmot"], 0.0):
                m.atascado = True                              # el motor no alcanza a sostenerla
        # la plataforma es rígida: si un lado se adelanta más de 3 mm se traba en las varillas
        d_antes, d_ahora = antes[1] - antes[0], de.x - iz.x
        if abs(d_ahora) > LADEO_MAX and abs(d_ahora) > abs(d_antes):
            crece = 1 if d_ahora > 0 else -1
            for m, x0, s in ((de, antes[1], 1), (iz, antes[0], -1)):
                if (m.x - x0) * s * crece > 0:
                    m.x = x0
                    if m.con_fuerza:
                        m.atascado = True
                        m.desfase = m.xe - m.x
            self.avisos.append("La plataforma se ladeó más de 3 mm y se trabó: un lado del elevador no siguió al otro")

    def _empujador(self, h: float):
        m = self.motores["M5"]
        j_eff = J_ROTOR + M_CARRO * R_PINON ** 2

        def carga(sentido):
            return F_ROCE_EMP * R_PINON if sentido else 0.0

        self._mover(m, h, carga, P_TOPE_ATRAS, P_TOPE_ADELANTE, j_eff)

    def _finales(self):
        iz, de, em = self.motores["M3"].x, self.motores["M4"].x, self.motores["M5"].x
        f = set()
        if iz <= H_HOME:
            f.add("FC1")
        if de <= H_HOME:
            f.add("FC2")
        if em <= 0.0:
            f.add("FC3")
        if de >= H_FC4:
            f.add("FC4")
        if f != self.c.finales_torre:
            self.c.finales_torre = f
            self.c.evaluar(rapido=True)

    # ------------------------------------------------------------ lecturas
    def plataforma(self) -> float:
        return (self.motores["M3"].x + self.motores["M4"].x) / 2

    def vl_pila_mm(self) -> int:
        tope = self.plataforma() + self.fixtures * PASO_PILA
        return max(30, int((Y_VL_PILA - tope) * 1000))

    def estado(self) -> dict:
        iz, de, em = self.motores["M3"], self.motores["M4"], self.motores["M5"]
        plat = self.plataforma()
        return {
            "elevador": {"izq_cm": round(iz.x * 100, 2), "der_cm": round(de.x * 100, 2), "plataforma_cm": round(plat * 100, 2),
                         "ladeo_mm": round((de.x - iz.x) * 1000, 2), "avance_mm": round(self.avance * 1000, 1),
                         "trabada": abs(de.x - iz.x) >= LADEO_MAX - 1e-6},
            "empujador_cm": round(em.x * 100, 2),
            "fixtures": self.fixtures, "vl_pila_mm": self.vl_pila_mm(),
            "motores": [{"id": m.id, "nombre": m.nombre, "driver": m.driver.id if m.driver else None, "bobinas": m.bobinas,
                         "sentido": m.signo, "fuerza": m.con_fuerza, "atascado": m.atascado, "perdidos": m.perdidos,
                         "rpm": round(m.v / m.k * 60 / (2 * math.pi), 1)} for m in (iz, de, em)],
            "drivers": [{"id": d.id, "n": d.n, "nombre": d.nombre, "energia": d.e.get("energia", False), "motivo": d.e.get("motivo", ""),
                         "micro": d.e.get("micro"), "vmot": d.e.get("vmot"), "i": round(d.i_lim, 2), "vref": d.vref,
                         "temp": round(d.temp, 1)} for d in self.drivers],
            "i_12v": round(self.c.i_pasos, 2),
            "avisos": list(self.avisos),
            # para el modelo 3D de la guía (A.setMech): misma convención que mountMatrix
            "mech": {"plat": round(plat, 5), "tilt": round(-math.asin(max(-1.0, min(1.0, (de.x - iz.x) / SEP_HUSILLOS))), 6),
                     "push": round(P0_GUIA + em.x, 5),
                     # la guía gira los husillos (plat − 0.6) · 900 rad; aquí se suma lo que cada lado va adelante o atrás
                     "screwX": round((de.x - plat) * 900, 4), "screwL": round((iz.x - de.x) * 900, 4)},
        }
