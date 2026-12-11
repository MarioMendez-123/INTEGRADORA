"""Cerebro de Aether Vivo: la lógica pura, sin cámara, sin modelos y sin red, para probarla con
`python edge/vivo/cerebro.py` (corre las pruebas de abajo).

Piezas: odometría de las ruedas, gestos con los puntos del cuerpo, distancia a una persona, obstáculo en el
camino a partir del mapa de profundidad, seguridad sin sensores, memoria de objetos, narrador de Lumina y
los comportamientos (quieto, mirar, seguir, explorar, ronda).

Convenciones: coordenadas de imagen normalizadas 0..1 (x a la derecha, y hacia abajo). Pose del carrito en
metros y radianes; th positivo = giro a la izquierda. Velocidades de rueda en m/s (lo que recibe MAN).
"""
from __future__ import annotations

import json
import math
import unicodedata
from collections import deque

VIA = 0.259            # m entre ruedas (igual que el firmware y carrito.py)
ALTURA_PERSONA = 1.70  # m, para estimar distancia sin profundidad

# Seguridad (perillas: se calibran en la Jetson con cinta métrica)
D_ALTO = 0.55          # m: con algo más cerca que esto enfrente, no avanza
D_LENTO = 1.10         # m: entre D_ALTO y esto, avanza más lento
EDAD_MAX_CUADRO = 0.6  # s: cámara más vieja que esto = alto
EDAD_MAX_VISION = 0.9  # s: visión más vieja que esto = alto
W_MAX = 0.8            # rad/s, giro máximo en cualquier modo

COCO_ES = {
    "person": "persona", "bicycle": "bicicleta", "car": "coche", "motorcycle": "moto", "airplane": "avión", "bus": "autobús",
    "train": "tren", "truck": "camión", "boat": "barco", "traffic light": "semáforo", "fire hydrant": "hidrante",
    "stop sign": "señal de alto", "parking meter": "parquímetro", "bench": "banca", "bird": "pájaro", "cat": "gato",
    "dog": "perro", "horse": "caballo", "sheep": "oveja", "cow": "vaca", "elephant": "elefante", "bear": "oso",
    "zebra": "cebra", "giraffe": "jirafa", "backpack": "mochila", "umbrella": "paraguas", "handbag": "bolsa",
    "tie": "corbata", "suitcase": "maleta", "frisbee": "frisbee", "skis": "esquís", "snowboard": "snowboard",
    "sports ball": "pelota", "kite": "papalote", "baseball bat": "bate", "baseball glove": "guante",
    "skateboard": "patineta", "surfboard": "tabla de surf", "tennis racket": "raqueta", "bottle": "botella",
    "wine glass": "copa", "cup": "taza", "fork": "tenedor", "knife": "cuchillo", "spoon": "cuchara", "bowl": "tazón",
    "banana": "plátano", "apple": "manzana", "sandwich": "sándwich", "orange": "naranja", "broccoli": "brócoli",
    "carrot": "zanahoria", "hot dog": "hot dog", "pizza": "pizza", "donut": "dona", "cake": "pastel", "chair": "silla",
    "couch": "sillón", "potted plant": "planta", "bed": "cama", "dining table": "mesa", "toilet": "inodoro",
    "tv": "monitor", "laptop": "laptop", "mouse": "mouse", "remote": "control remoto", "keyboard": "teclado",
    "cell phone": "celular", "microwave": "microondas", "oven": "horno", "toaster": "tostador", "sink": "lavabo",
    "refrigerator": "refrigerador", "book": "libro", "clock": "reloj", "vase": "florero", "scissors": "tijeras",
    "teddy bear": "peluche", "hair drier": "secadora", "toothbrush": "cepillo de dientes",
}
# Clases de COCO que en un laboratorio casi siempre son errores: no se anuncian ni se guardan en memoria
COCO_IGNORAR = {"airplane", "bus", "train", "boat", "fire hydrant", "parking meter", "bird", "cat", "dog", "horse", "sheep",
                "cow", "elephant", "bear", "zebra", "giraffe", "frisbee", "skis", "snowboard", "kite", "baseball bat",
                "baseball glove", "surfboard", "tennis racket", "hot dog", "pizza", "donut", "cake", "broccoli", "carrot",
                "toilet", "bed", "toothbrush", "hair drier", "teddy bear"}


def ang(a: float) -> float:
    """Ángulo a (-pi, pi]."""
    return (a + math.pi) % (2 * math.pi) - math.pi


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def leer_objetos_lab(texto: str) -> list[tuple[str, str]]:
    """Líneas 'prompt en inglés | etiqueta en español'; # comenta. Devuelve [(prompt, etiqueta)]."""
    salida = []
    for ln in texto.splitlines():
        ln = ln.split("#")[0].strip()
        if not ln:
            continue
        en, _, es = ln.partition("|")
        salida.append((en.strip(), (es or en).strip()))
    return salida


def con_articulo(et: str) -> str:
    p = et.split()[0]
    if p.endswith("as"):
        return "unas " + et
    if p.endswith(("os", "es")) and len(p) > 3:
        return "unos " + et
    fem = p.endswith("a") or p in ("impresora", "fuente", "banda", "mesa", "caja", "silla", "laptop", "televisión")
    return ("una " if fem else "un ") + et


# ---------------------------------------------------------------------------------------------- odometría
class Odometria:
    """Integra las líneas ODO del ESP32 (metros acumulados de cada rueda y rumbo de la BNO055 o nan).
    Sin brújula, el giro sale de la diferencia entre ruedas (igual que carrito.py). `escala` y `escala_giro`
    son las perillas de calibración: 1 m medido con cinta y una vuelta de 360°."""

    def __init__(self, escala: float = 1.0, escala_giro: float = 1.0):
        self.escala, self.escala_giro = escala, escala_giro
        self.x = self.y = self.th = 0.0
        self._prev = None
        self.imu = None
        self.rastro: deque = deque(maxlen=600)

    def reiniciar(self, x=0.0, y=0.0, th=0.0):
        self.x, self.y, self.th, self._prev = x, y, th, None
        self.rastro.clear()

    def actualizar(self, s_izq: float, s_der: float, rumbo_grados: float | None):
        if self._prev is None:
            self._prev = (s_izq, s_der)
            if rumbo_grados is not None:
                self.th, self.imu = ang(math.radians(rumbo_grados)), True
            return
        di = (s_izq - self._prev[0]) * self.escala
        dd = (s_der - self._prev[1]) * self.escala
        self._prev = (s_izq, s_der)
        if abs(di) > 0.5 or abs(dd) > 0.5:          # salto imposible en 0.1 s: el ESP32 se reinició y su cuenta volvió a 0
            return
        self.imu = rumbo_grados is not None
        th0 = self.th
        if self.imu:
            self.th = ang(math.radians(rumbo_grados))
        else:
            self.th = ang(self.th + (dd - di) / VIA * self.escala_giro)
        ds = (di + dd) / 2
        tm = th0 + ang(self.th - th0) / 2                # rumbo medio del tramo
        self.x += ds * math.cos(tm)
        self.y += ds * math.sin(tm)
        if not self.rastro or math.hypot(self.x - self.rastro[-1][0], self.y - self.rastro[-1][1]) > 0.03:
            self.rastro.append((round(self.x, 3), round(self.y, 3)))


# ---------------------------------------------------------------------------------------------- gestos
class Gestos:
    """Con los 17 puntos COCO de una persona (x, y, confianza normalizados):
    'dos_manos' (las dos muñecas arriba de la nariz), 'una_mano' (una sola) y 'saludo' (mano arriba del hombro
    moviéndose de lado a lado). Hay que sostener el gesto `sostener` s y no se repite antes de `enfriar` s."""

    def __init__(self, sostener: float = 1.0, enfriar: float = 3.0):
        self.sostener, self.enfriar = sostener, enfriar
        self._p: dict[int, dict] = {}

    def actualizar(self, tid: int, kp, t: float) -> str | None:
        p = self._p.setdefault(tid, {"cand": None, "t0": t, "ult": -1e9, "mx": deque(maxlen=30)})
        if t - p["ult"] < self.enfriar:
            return None

        def ok(i):
            return kp[i][2] > 0.4
        nariz, hom_i, hom_d, mu_i, mu_d = 0, 5, 6, 9, 10
        arriba_i = ok(mu_i) and ok(nariz) and kp[mu_i][1] < kp[nariz][1]
        arriba_d = ok(mu_d) and ok(nariz) and kp[mu_d][1] < kp[nariz][1]
        # saludo: la muñeca más alta, arriba de su hombro, cambia de dirección 3+ veces en 1.5 s
        mano = None
        for m, h in ((mu_i, hom_i), (mu_d, hom_d)):
            if ok(m) and ok(h) and kp[m][1] < kp[h][1] and (mano is None or kp[m][1] < kp[mano][1]):
                mano = m
        if mano is not None:
            p["mx"].append((t, kp[mano][0]))
        while p["mx"] and t - p["mx"][0][0] > 1.5:
            p["mx"].popleft()
        if _cambios_direccion([x for _, x in p["mx"]], 0.025) >= 3 and not (arriba_i and arriba_d):
            p["ult"], p["cand"] = t, None
            p["mx"].clear()
            return "saludo"
        g = "dos_manos" if arriba_i and arriba_d else "una_mano" if arriba_i or arriba_d else None
        if g != p["cand"]:
            p["cand"], p["t0"] = g, t
            return None
        if g and t - p["t0"] >= self.sostener:
            p["ult"], p["cand"] = t, None
            return g
        return None

    def olvidar(self, vivos: set[int]):
        for tid in list(self._p):
            if tid not in vivos:
                del self._p[tid]


def _cambios_direccion(xs: list[float], umbral: float) -> int:
    cambios, sentido, ancla = 0, 0, xs[0] if xs else 0.0
    for x in xs[1:]:
        d = x - ancla
        if abs(d) < umbral:
            continue
        s = 1 if d > 0 else -1
        if sentido and s != sentido:
            cambios += 1
        sentido, ancla = s, x
    return cambios


# ---------------------------------------------------------------------------------------------- distancias
def distancia_persona(caja, vfov_rad: float, prof_m: float | None = None) -> float:
    """Distancia a una persona: la profundidad si hay; si no, por la altura de su caja.
    Una caja cortada abajo (persona muy cerca) sale por altura más lejos de lo real: se da por cercana."""
    if prof_m is not None:
        return prof_m
    x1, y1, x2, y2 = caja
    if y2 > 0.97 and y1 < 0.05:
        return 0.5
    h = max(y2 - y1, 0.02)
    d = ALTURA_PERSONA / (2 * math.tan(vfov_rad / 2) * h)
    return min(d, 0.8) if y2 > 0.97 else d


def rumbo_en_imagen(cx: float, hfov_rad: float) -> float:
    """Ángulo (rad, positivo a la izquierda) de un punto con x normalizada cx."""
    return -math.atan((cx - 0.5) * 2 * math.tan(hfov_rad / 2))


def obstaculo_en_camino(prof, ref_piso=None):
    """prof: mapa de profundidad en metros (numpy HxW). Mira el pasillo por donde avanzaría el carrito
    (columnas 30-70 %). Con referencia del piso (mediana por renglón tomada con el camino libre), es obstáculo
    lo que está bastante más cerca que el piso; sin referencia, solo mira la franja media (30-60 % de alto).
    Devuelve (distancia_m o None si libre, lado_libre: +1 izquierda / -1 derecha)."""
    import numpy as np
    h, w = prof.shape
    c0, c1 = int(w * 0.30), int(w * 0.70)
    izq = float(np.median(prof[int(h * 0.3):int(h * 0.7), : w // 3]))
    der = float(np.median(prof[int(h * 0.3):int(h * 0.7), 2 * w // 3:]))
    lado = 1 if izq >= der else -1
    if ref_piso is not None and len(ref_piso) == h:
        r0 = int(h * 0.35)
        zona = prof[r0:int(h * 0.95), c0:c1]
        ref = np.asarray(ref_piso, dtype=float)[r0:int(h * 0.95), None]
        mascara = (zona < ref * 0.75) & (zona < 2.0)
    else:
        zona = prof[int(h * 0.30):int(h * 0.60), c0:c1]
        mascara = zona < 2.0
    if mascara.mean() < 0.03:
        return None, lado
    return float(np.percentile(zona[mascara], 10)), lado


def corregir_profundidad(prof, a: float, b: float, tope: float = 10.0):
    """Pasa la profundidad del modelo a metros reales de ESTA cámara: real = b / (1/prof - a).
    a y b salen de medir contra cinta (6-dic: 1 m -> 2.58, 2 m -> 3.77, 3 m -> 4.38 dieron a=0.1472, b=0.24).
    Lo que el modelo pone a 1/a o más lejos sale como `tope`. a=0 y b=1 dejan el mapa igual."""
    import numpy as np
    d = np.asarray(prof, dtype=np.float32)
    inv = 1.0 / np.maximum(d, 1e-3) - a
    return np.where(inv > b / tope, b / np.maximum(inv, 1e-6), tope).astype(np.float32)


def referencia_piso(prof):
    """Mediana por renglón del pasillo: se toma con el camino libre (botón 'calibrar piso')."""
    import numpy as np
    h, w = prof.shape
    return [round(float(v), 3) for v in np.median(prof[:, int(w * 0.30):int(w * 0.70)], axis=1)]


# ---------------------------------------------------------------------------------------------- seguridad
def seguridad(edad_cuadro: float, edad_vision: float, tiene_prof: bool, obst_m: float | None,
              persona_m: float | None, d_alto: float = D_ALTO, d_lento: float = D_LENTO) -> tuple[float, str]:
    """Factor 0..1 para la velocidad de AVANCE (girar en su lugar sigue permitido si la cámara está viva) y el motivo.
    Factor -1 = alto total, ni girar."""
    if edad_cuadro > EDAD_MAX_CUADRO or edad_vision > EDAD_MAX_VISION:
        return -1.0, "cámara o visión congelada: alto"
    f, motivo = 1.0, "camino libre"
    if not tiene_prof:
        f, motivo = 0.5, "sin profundidad: voy lento"
    for d, que in ((obst_m, "obstáculo"), (persona_m, "persona")):
        if d is None:
            continue
        if d < d_alto:
            return 0.0, f"{que} a {d:.2f} m: alto"
        if d < d_lento:
            g = 0.25 + 0.75 * (d - d_alto) / (d_lento - d_alto)
            if g < f:
                f, motivo = g, f"{que} a {d:.2f} m: despacio"
    return f, motivo


def a_ruedas(v: float, w: float, vmax: float) -> tuple[float, float]:
    """(v m/s, w rad/s) -> (izq, der) m/s con ninguna rueda arriba de vmax (escala las dos igual)."""
    izq, der = v - w * VIA / 2, v + w * VIA / 2
    m = max(abs(izq), abs(der))
    if m > vmax:
        izq, der = izq * vmax / m, der * vmax / m
    return round(izq, 3), round(der, 3)


# ---------------------------------------------------------------------------------------------- memoria
class Memoria:
    """Qué objetos ha visto, cuándo, cuántos distintos (por número de seguimiento) y dónde (si hay odometría)."""

    def __init__(self):
        self.o: dict[str, dict] = {}

    def ver(self, etiqueta: str, tid: int | None, t: float, conf: float, pose=None, rumbo: float = 0.0,
            dist: float | None = None):
        e = self.o.setdefault(etiqueta, {"primera": t, "ultima": t, "ids": [], "conf": 0.0, "x": None, "y": None, "veces": 0})
        e["ultima"], e["veces"] = t, e["veces"] + 1
        e["conf"] = round(max(e["conf"] * 0.98, conf), 2)
        if tid is not None and tid not in e["ids"]:
            e["ids"] = (e["ids"] + [tid])[-50:]
        if pose is not None and dist is not None and 0.2 < dist < 6:
            x = pose[0] + dist * math.cos(pose[2] + rumbo)
            y = pose[1] + dist * math.sin(pose[2] + rumbo)
            if e["x"] is None:
                e["x"], e["y"] = round(x, 2), round(y, 2)
            else:
                e["x"], e["y"] = round(0.8 * e["x"] + 0.2 * x, 2), round(0.8 * e["y"] + 0.2 * y, 2)

    def buscar(self, texto: str) -> str | None:
        q = sin_acentos(texto)
        for et in sorted(self.o, key=len, reverse=True):
            if sin_acentos(et) in q:
                return et
        return None

    def describir(self, etiqueta: str, t: float, pose=None) -> str:
        e = self.o.get(etiqueta)
        if not e:
            return f"No he visto {etiqueta}."
        hace = _hace(t - e["ultima"])
        frase = f"Vi {con_articulo(etiqueta)} {hace}"
        if e["x"] is not None and pose is not None:
            dx, dy = e["x"] - pose[0], e["y"] - pose[1]
            d = math.hypot(dx, dy)
            rel = ang(math.atan2(dy, dx) - pose[2])
            lado = "enfrente" if abs(rel) < 0.5 else "detrás de mí" if abs(rel) > 2.6 else "a mi izquierda" if rel > 0 else "a mi derecha"
            frase += f", a {d:.1f} metros {lado}"
        return frase + "."

    def resumen(self, t: float) -> list[dict]:
        return [{"et": k, "hace_s": round(t - v["ultima"]), "n": max(1, len(v["ids"])), "conf": v["conf"], "x": v["x"], "y": v["y"]}
                for k, v in sorted(self.o.items(), key=lambda kv: -kv[1]["ultima"])]

    def a_json(self) -> str:
        return json.dumps(self.o, ensure_ascii=False)

    def de_json(self, texto: str):
        """Los tiempos son de reloj de pared (time.time()): la memoria sobrevive a reinicios."""
        self.o = json.loads(texto)


def _hace(s: float) -> str:
    if s < 5:
        return "ahorita"
    if s < 60:
        return f"hace {int(s)} segundos"
    if s < 3600:
        m = int(s // 60)
        return f"hace {m} minuto{'s' if m > 1 else ''}"
    return f"hace {int(s // 3600)} h"


# ---------------------------------------------------------------------------------------------- narrador
class Narrador:
    """Frases de Lumina con tope de frecuencia: cada clave tiene su espera y hay una pausa mínima entre frases."""

    def __init__(self, pausa: float = 2.5):
        self.pausa, self._ult = pausa, {}
        self._t_ult = -1e9
        self.n = 0
        self.frases: deque = deque(maxlen=20)

    def decir(self, t: float, texto: str, clave: str | None = None, espera: float = 0.0, urgente: bool = False) -> bool:
        clave = clave or texto
        if t - self._ult.get(clave, -1e9) < espera:
            return False
        if not urgente and t - self._t_ult < self.pausa:
            return False
        self._ult[clave], self._t_ult = t, t
        self.n += 1
        self.frases.append({"id": self.n, "texto": texto, "t": t})
        return True


# ---------------------------------------------------------------------------------------------- comportamientos
MODOS = ("quieto", "mirar", "seguir", "explorar", "ronda", "programa")

# Programas autónomos (se arman en la página de Vivo). Un paso es un dict con "t" (tipo) y su valor:
#   avanzar m | retroceder m (sin sensor trasero: máx. RETRO_MAX) | girar g (grados, + = izquierda) | esperar s
#   decir x (texto) | seguir s (seguir a la persona s segundos) | estacion n (ir a la estación n de la ruta grabada)
PASOS = ("avanzar", "retroceder", "girar", "esperar", "decir", "seguir", "estacion")
RETRO_MAX = 0.6        # m por paso de reversa (no hay sensor atrás)
V_RETRO = 0.08         # m/s en reversa
T_PASO_MAX = 90.0      # s: un paso que tarda más se cancela (algo lo detiene)
MAX_PASOS = 40


def validar_programa(pasos) -> list[dict]:
    """Revisa y recorta un programa que llega de la página. Lanza ValueError si algo no tiene sentido."""
    if not isinstance(pasos, list) or not pasos:
        raise ValueError("el programa está vacío")
    if len(pasos) > MAX_PASOS:
        raise ValueError(f"máximo {MAX_PASOS} pasos")
    lim = {"avanzar": (0.05, 5.0), "retroceder": (0.05, RETRO_MAX), "girar": (-360.0, 360.0), "esperar": (0.5, 120.0),
           "seguir": (2.0, 300.0), "estacion": (1, 50)}
    out = []
    for i, p in enumerate(pasos, 1):
        t = p.get("t") if isinstance(p, dict) else None
        if t not in PASOS:
            raise ValueError(f"paso {i}: tipo desconocido")
        if t == "decir":
            x = str(p.get("v", "")).strip()[:200]
            if not x:
                raise ValueError(f"paso {i}: falta el texto")
            out.append({"t": t, "v": x})
            continue
        try:
            v = float(p.get("v"))
        except (TypeError, ValueError):
            raise ValueError(f"paso {i}: falta el número") from None
        lo, hi = lim[t]
        if not lo <= v <= hi or (t == "girar" and abs(v) < 2):
            raise ValueError(f"paso {i}: {t} va de {lo} a {hi}")
        out.append({"t": t, "v": int(v) if t == "estacion" else round(v, 2)})
    return out


class Comportamiento:
    """Un paso cada ~0.1 s. Entra lo que se ve; sale (izq, der) en m/s para MAN. Nunca pasa de vmax."""

    def __init__(self, narrador: Narrador, vmax: float = 0.15):
        self.n, self.vmax = narrador, vmax
        self.modo = "quieto"
        self.objetivo: int | None = None
        self._ult: tuple[float, float] | None = None     # (cx, h) de la última vez que se vio al objetivo
        self._t_visto = 0.0
        self._girando = 0
        self.ruta: list[tuple[float, float]] = []
        self.i_ruta = 0
        self._t_estacion = None
        self._t_bloq = None
        self.d_seguir = 1.1            # m: al seguir, se acerca hasta aquí
        self.prog: list[dict] = []
        self.prog_nombre = ""
        self.prog_repetir = False
        self.i_prog = 0
        self._ini = None               # (t, pose) al empezar el paso actual

    def programa(self, pasos: list[dict], t: float, nombre: str = "", repetir: bool = False):
        self.prog, self.prog_nombre, self.prog_repetir = validar_programa(pasos), nombre, repetir
        self.cambiar("programa", t)

    def cambiar(self, modo: str, t: float, objetivo: int | None = None):
        if modo not in MODOS:
            raise ValueError("modo desconocido")
        self.modo, self.objetivo, self._t_visto, self._girando, self._ult = modo, objetivo, t, 0, None
        self._t_estacion = self._t_bloq = None
        if modo == "ronda":
            self.i_ruta = 0
        self.i_prog, self._ini = 0, None

    def paso(self, t: float, personas: list[dict], seg: tuple[float, str], obst_m, lado_libre: int,
             tiene_prof: bool, pose, vistos_ahora: list[str]) -> tuple[float, float]:
        f, motivo = seg
        if f < 0 or self.modo == "quieto":
            return 0.0, 0.0
        v = w = 0.0
        if self.modo in ("mirar", "seguir"):
            p = self._elegir(personas, t)
            if p is None:
                if t - self._t_visto > 1.5 and self.objetivo is not None:
                    self.n.decir(t, "Te perdí de vista. Levanta una mano para que te encuentre.", "perdi", 8)
                    self.objetivo = None
                return 0.0, 0.0
            err = p["cx"] - 0.5
            if abs(err) > 0.08:
                w = max(-W_MAX, min(W_MAX, -2.2 * err))
            if self.modo == "seguir":
                d = p["dist"]
                v = min(self.vmax, 0.45 * (d - self.d_seguir)) if d > self.d_seguir else 0.0
                if abs(err) > 0.3:
                    v *= 0.3
        elif self.modo == "explorar":
            if not tiene_prof:
                self.n.decir(t, "Sin profundidad no puedo explorar sola.", "sinprof", 15)
                return 0.0, 0.0
            if obst_m is not None and obst_m < 1.0 and not self._girando:
                self._girando = lado_libre or 1
                self.n.decir(t, "Algo enfrente. Busco otro camino.", "busco", 6)
            if self._girando:
                if obst_m is None or obst_m > 1.5:
                    self._girando = 0
                else:
                    return a_ruedas(0.0, 0.6 * self._girando, self.vmax)
            v = self.vmax
            w = 0.25 * math.sin(t / 2.5)
        elif self.modo == "ronda":
            v, w = self._ronda(t, pose, f, vistos_ahora)
        elif self.modo == "programa":
            r = self._programa(t, personas, pose, f, vistos_ahora)
            if r is None:
                return 0.0, 0.0
            v, w = r
            if v < 0:                                  # reversa: la cámara no ve atrás, el factor no aplica; va lenta
                return a_ruedas(max(v, -V_RETRO), w, self.vmax)
        v *= max(f, 0.0)
        if f == 0.0 and self.modo in ("ronda", "explorar", "programa"):
            if self._t_bloq is None:
                self._t_bloq = t
            elif t - self._t_bloq > 2:
                self.n.decir(t, "Hay algo en mi camino. Espero a que se quite.", "espero", 10)
        else:
            self._t_bloq = None
        return a_ruedas(v, w, self.vmax)

    def _programa(self, t, personas, pose, f, vistos_ahora):
        """(v, w) del paso actual, o None si el programa terminó o se canceló (entonces el modo queda en quieto)."""
        if self.i_prog >= len(self.prog):
            if self.prog_repetir and self.prog:
                self.i_prog, self._ini = 0, None
            else:
                self.n.decir(t, "Terminé el programa.", urgente=True)
                self.cambiar("quieto", t)
                return None
        p = self.prog[self.i_prog]
        tipo, val = p["t"], p["v"]
        if tipo in ("avanzar", "retroceder", "girar", "estacion") and pose is None:
            self.n.decir(t, "Sin odometría no puedo hacer el programa.", urgente=True)
            self.cambiar("quieto", t)
            return None
        if self._ini is None:
            self._ini = (t, pose)
            if tipo == "decir":
                self.n.decir(t, val, urgente=True)
        t0, p0 = self._ini
        if t - t0 > max(T_PASO_MAX, val + 5 if tipo in ("esperar", "seguir") else 0):
            self.n.decir(t, f"El paso {self.i_prog + 1} tardó demasiado. Cancelo el programa.", urgente=True)
            self.cambiar("quieto", t)
            return None
        hecho = False
        v = w = 0.0
        if tipo == "decir":
            hecho = True
        elif tipo == "esperar":
            hecho = t - t0 >= val
        elif tipo == "seguir":
            hecho = t - t0 >= val
            if not hecho:
                q = self._elegir(personas, t)
                if q is not None:
                    err = q["cx"] - 0.5
                    if abs(err) > 0.08:
                        w = max(-W_MAX, min(W_MAX, -2.2 * err))
                    d = q["dist"]
                    v = min(self.vmax, 0.45 * (d - self.d_seguir)) if d > self.d_seguir else 0.0
                    if abs(err) > 0.3:
                        v *= 0.3
        elif tipo in ("avanzar", "retroceder"):
            recorrido = math.hypot(pose[0] - p0[0], pose[1] - p0[1])
            resto = val - recorrido
            if resto <= 0.02:
                hecho = True
            else:
                sig = 1.0 if tipo == "avanzar" else -1.0
                v = sig * min(self.vmax, 0.5 * resto + 0.04)
                w = max(-0.5, min(0.5, 1.5 * ang(p0[2] - pose[2])))      # mantener el rumbo del inicio del paso
        elif tipo == "girar":
            e = ang(p0[2] + math.radians(val) - pose[2]) if abs(val) <= 180 else None
            if e is None:                                              # vueltas de más de 180°: en dos mitades
                self.prog[self.i_prog:self.i_prog + 1] = [{"t": "girar", "v": val / 2}, {"t": "girar", "v": val / 2}]
                self._ini = None
                return 0.0, 0.0
            if abs(e) < 0.05:
                hecho = True
            else:
                w = max(-W_MAX, min(W_MAX, 1.5 * e))
                w = math.copysign(max(abs(w), 0.25), w)
        elif tipo == "estacion":
            if not self.ruta or val > len(self.ruta):
                self.n.decir(t, f"No tengo la estación {val}. Cancelo el programa.", urgente=True)
                self.cambiar("quieto", t)
                return None
            gx, gy = self.ruta[val - 1]
            dx, dy = gx - pose[0], gy - pose[1]
            d = math.hypot(dx, dy)
            if d < 0.12:
                hecho = True
                cosas = ", ".join(dict.fromkeys(vistos_ahora)) or "nada nuevo"
                self.n.decir(t, f"Estación {val}. Veo: {cosas}.", urgente=True)
            else:
                e = ang(math.atan2(dy, dx) - pose[2])
                if abs(e) > 0.35:
                    v, w = 0.0, max(-W_MAX, min(W_MAX, 1.5 * e))
                else:
                    v, w = min(self.vmax, 0.5 * d + 0.05), 1.5 * e
        if hecho:
            self.i_prog += 1
            self._ini = None
            return 0.0, 0.0
        return v, w

    def _elegir(self, personas, t):
        if not personas:
            return None
        if self.objetivo is not None:
            p = next((q for q in personas if q["id"] == self.objetivo), None)
            if p is None and self._ult is not None:
                # ByteTrack le da otro id a la misma persona si su detección parpadea: retómala por posición y tamaño
                cx, h = self._ult
                p = min(personas, key=lambda q: abs(q["cx"] - cx) + abs(q["h"] - h))
                if abs(p["cx"] - cx) > 0.25 or abs(p["h"] - h) > 0.5 * h:
                    p = None
            if p is None:
                return None
        else:
            p = max(personas, key=lambda q: q["h"])        # la más grande = la más cercana
        self.objetivo, self._t_visto, self._ult = p["id"], t, (p["cx"], p["h"])
        return p

    def _ronda(self, t, pose, f, vistos_ahora):
        if pose is None or not self.ruta:
            self.n.decir(t, "No tengo ruta grabada.", "sinruta", 15)
            return 0.0, 0.0
        if self._t_estacion is not None:
            if t - self._t_estacion < 4:
                return 0.0, 0.0
            self._t_estacion = None
            self.i_ruta = (self.i_ruta + 1) % len(self.ruta)
        gx, gy = self.ruta[self.i_ruta]
        dx, dy = gx - pose[0], gy - pose[1]
        d = math.hypot(dx, dy)
        if d < 0.12:
            self._t_estacion = t
            cosas = ", ".join(dict.fromkeys(vistos_ahora)) or "nada nuevo"
            self.n.decir(t, f"Estación {self.i_ruta + 1}. Veo: {cosas}.", urgente=True)
            return 0.0, 0.0
        e = ang(math.atan2(dy, dx) - pose[2])
        if abs(e) > 0.35:
            return 0.0, max(-W_MAX, min(W_MAX, 1.5 * e))
        return min(self.vmax, 0.5 * d + 0.05), 1.5 * e


# ---------------------------------------------------------------------------------------------- pruebas
def _pruebas():
    import numpy as np

    # odometría sin brújula: recta de 1 m y giro de 90° a la izquierda
    o = Odometria()
    o.actualizar(0, 0, None)
    for i in range(1, 11):
        o.actualizar(i * 0.1, i * 0.1, None)
    assert abs(o.x - 1.0) < 1e-6 and abs(o.y) < 1e-6
    arco = math.pi / 2 * VIA / 2
    o.actualizar(1.0 - arco, 1.0 + arco, None)
    assert abs(o.th - math.pi / 2) < 1e-6, o.th
    o.actualizar(1.0 - arco + 0.5, 1.0 + arco + 0.5, None)
    assert abs(o.x - 1.0) < 1e-6 and abs(o.y - 0.5) < 1e-6, (o.x, o.y)
    o.actualizar(0, 0, None)                    # reinicio del ESP32: no salta
    assert abs(o.y - 0.5) < 1e-6
    o2 = Odometria()
    o2.actualizar(0, 0, 90.0)
    o2.actualizar(0.2, 0.2, 90.0)
    assert abs(o2.y - 0.2) < 1e-6 and o2.imu

    # gestos
    def cuerpo(mi_y, md_y, mi_x=0.4):
        kp = [[0.5, 0.5, 0.0]] * 17
        kp = [list(k) for k in kp]
        kp[0] = [0.5, 0.3, 0.9]
        kp[5] = [0.4, 0.45, 0.9]
        kp[6] = [0.6, 0.45, 0.9]
        kp[9] = [mi_x, mi_y, 0.9]
        kp[10] = [0.6, md_y, 0.9]
        return kp
    g = Gestos()
    assert g.actualizar(1, cuerpo(0.2, 0.2), 0.0) is None
    assert g.actualizar(1, cuerpo(0.2, 0.2), 0.5) is None
    assert g.actualizar(1, cuerpo(0.2, 0.2), 1.1) == "dos_manos"
    assert g.actualizar(1, cuerpo(0.2, 0.2), 2.5) is None              # enfriando
    assert g.actualizar(2, cuerpo(0.2, 0.7), 0.0) is None
    assert g.actualizar(2, cuerpo(0.2, 0.7), 1.2) == "una_mano"
    g3, r = Gestos(), None
    for i in range(12):
        r = g3.actualizar(3, cuerpo(0.4, 0.7, mi_x=0.35 + (0.06 if i % 2 else 0)), i * 0.12) or r
    assert r == "saludo", r

    # distancias
    vfov = math.radians(45)
    d = distancia_persona((0.4, 0.1, 0.6, 0.9), vfov)
    assert 2.0 < d < 2.6, d
    assert distancia_persona((0.3, 0.0, 0.7, 1.0), vfov) == 0.5
    assert distancia_persona((0.4, 0.5, 0.6, 0.99), vfov) <= 0.8
    assert distancia_persona((0, 0, 1, 1), vfov, prof_m=1.7) == 1.7
    assert abs(rumbo_en_imagen(0.5, 1.2)) < 1e-9 and rumbo_en_imagen(0.1, 1.2) > 0

    # obstáculo con y sin referencia del piso
    piso = np.tile(np.linspace(4.0, 0.6, 60)[:, None], (1, 80))
    ref = referencia_piso(piso)
    assert obstaculo_en_camino(piso, ref)[0] is None
    con_caja = piso.copy()
    con_caja[25:55, 35:45] = 0.7
    dist, _ = obstaculo_en_camino(con_caja, ref)
    assert dist is not None and abs(dist - 0.7) < 0.05, dist
    lejos = np.full((60, 80), 3.0)
    assert obstaculo_en_camino(lejos)[0] is None
    lejos[20:40, 30:50] = 0.8
    assert abs(obstaculo_en_camino(lejos)[0] - 0.8) < 0.05

    # seguridad
    assert seguridad(1.0, 0.1, True, None, None)[0] == -1
    assert seguridad(0.1, 0.1, True, None, None) == (1.0, "camino libre")
    assert seguridad(0.1, 0.1, True, 0.4, None)[0] == 0.0
    assert 0.25 <= seguridad(0.1, 0.1, True, None, 0.8)[0] < 1
    assert seguridad(0.1, 0.1, False, None, None)[0] == 0.5
    izq, der = a_ruedas(0.3, 2.0, 0.15)
    assert max(abs(izq), abs(der)) <= 0.15 + 1e-9 and der > izq

    # memoria
    m = Memoria()
    m.ver("osciloscopio", 4, 10.0, 0.7, pose=(0, 0, 0), rumbo=math.pi / 2, dist=2.0)
    m.ver("osciloscopio", 9, 70.0, 0.6, pose=(0, 0, 0), rumbo=math.pi / 2, dist=2.0)
    assert m.buscar("¿Dónde está el OSCILOSCOPIO?") == "osciloscopio"
    frase = m.describir("osciloscopio", 130.0, pose=(0, 0, 0))
    assert "hace 1 minuto" in frase and "izquierda" in frase and "2.0" in frase, frase
    assert m.resumen(130.0)[0]["n"] == 2
    m2 = Memoria()
    m2.de_json(m.a_json())
    assert m2.o["osciloscopio"]["ultima"] == 70.0

    # narrador
    n = Narrador()
    assert n.decir(0, "hola", espera=10)
    assert not n.decir(1, "otra")                      # pausa mínima
    assert not n.decir(5, "hola", espera=10)           # misma clave
    assert n.decir(5, "otra")

    # comportamientos
    c = Comportamiento(Narrador(), vmax=0.15)
    libre = (1.0, "camino libre")
    persona_izq = [{"id": 7, "cx": 0.2, "h": 0.6, "dist": 2.5}]
    c.cambiar("mirar", 0)
    izq, der = c.paso(0.1, persona_izq, libre, None, 1, True, None, [])
    assert der > 0 > izq, (izq, der)                   # gira a la izquierda, sin avanzar
    c.cambiar("seguir", 0)
    izq, der = c.paso(0.1, [{"id": 7, "cx": 0.5, "h": 0.4, "dist": 2.5}], libre, None, 1, True, None, [])
    assert izq == der and izq > 0
    izq, der = c.paso(0.2, [{"id": 7, "cx": 0.5, "h": 0.8, "dist": 0.8}], libre, None, 1, True, None, [])
    assert izq == der == 0                             # muy cerca: se detiene
    otra = {"id": 3, "cx": 0.9, "h": 0.3, "dist": 3.0}
    c.paso(0.25, [{"id": 12, "cx": 0.52, "h": 0.78, "dist": 0.8}, otra], libre, None, 1, True, None, [])
    assert c.objetivo == 12                            # mismo lugar con otro id: es la misma persona
    c.paso(0.27, [otra], libre, None, 1, True, None, [])
    assert c.objetivo == 12                            # no salta a otra persona lejos de donde estaba
    assert c.paso(0.3, [{"id": 7, "cx": 0.5, "h": 0.4, "dist": 2.5}], (0.0, "x"), None, 1, True, None, []) == (0.0, 0.0)
    assert c.paso(0.3, [{"id": 7, "cx": 0.2, "h": 0.4, "dist": 2.5}], (-1.0, "x"), None, 1, True, None, []) == (0.0, 0.0)
    c.cambiar("explorar", 0)
    izq, der = c.paso(1.0, [], libre, 0.8, -1, True, None, [])
    assert izq > 0 > der                               # gira a la derecha, al lado libre
    c.cambiar("ronda", 0)
    c.ruta = [(1.0, 0.0), (1.0, 1.0)]
    izq, der = c.paso(0.1, [], libre, None, 1, True, (0.0, 0.0, 0.0), [])
    assert izq == der > 0
    izq, der = c.paso(0.2, [], libre, None, 1, True, (0.0, 0.0, math.pi / 2), [])
    assert izq > 0 > der                               # mira a la izquierda del destino: gira a la derecha
    assert c.paso(0.3, [], libre, None, 1, True, (0.95, 0.0, 0.0), ["silla"]) == (0.0, 0.0)
    assert "Estación 1" in c.n.frases[-1]["texto"]
    assert c.paso(5.0, [], libre, None, 1, True, (0.95, 0.0, 0.0), []) != (0.0, 0.0) or c.i_ruta == 1

    assert con_articulo("pinzas") == "unas pinzas" and con_articulo("silla") == "una silla" and con_articulo("multímetro") == "un multímetro"
    assert leer_objetos_lab("oscilloscope | osciloscopio  # x\n\n# nada\ndrill") == [("oscilloscope", "osciloscopio"), ("drill", "drill")]
    import numpy as np
    r = corregir_profundidad(np.array([[2.58, 3.77, 4.38, 7.0, 50.0]]), 0.1472, 0.24)[0]
    assert abs(r[0] - 1.0) < 0.05 and abs(r[1] - 2.0) < 0.1 and abs(r[2] - 3.0) < 0.1 and r[3] == r[4] == 10.0
    assert np.allclose(corregir_profundidad(np.array([[1.0, 3.0]]), 0.0, 1.0), [[1.0, 3.0]], atol=1e-5)
    # programa: avanzar 0.5 m, girar 90°, decir, retroceder 0.3 m, con un carrito ideal
    try:
        validar_programa([{"t": "retroceder", "v": 2}])
        raise AssertionError("la reversa larga debió rechazarse")
    except ValueError:
        pass
    c = Comportamiento(Narrador(pausa=0), vmax=0.15)
    c.programa([{"t": "avanzar", "v": 0.5}, {"t": "girar", "v": 90}, {"t": "decir", "v": "listo"}, {"t": "retroceder", "v": 0.3}], 0.0)
    x = y = th = 0.0
    tt = 0.0
    while c.modo == "programa" and tt < 60:
        tt += 0.1
        izq, der = c.paso(tt, [], libre, None, 1, True, (x, y, th), [])
        v, w = (izq + der) / 2, (der - izq) / VIA
        th += w * 0.1
        x += v * math.cos(th) * 0.1
        y += v * math.sin(th) * 0.1
        assert max(abs(izq), abs(der)) <= 0.15 + 1e-9
    assert c.modo == "quieto", c.modo
    assert abs(th - math.pi / 2) < 0.08, th
    assert abs(x - 0.5) < 0.06 and abs(y - (-0.3)) < 0.06, (x, y)
    assert any(f["texto"] == "listo" for f in c.n.frases)
    # con algo enfrente (factor 0) no avanza
    c.programa([{"t": "avanzar", "v": 1.0}], 0.0)
    assert c.paso(0.1, [], (0.0, "obstáculo a 0.40 m: alto"), 0.4, 1, True, (0.0, 0.0, 0.0), []) == (0.0, 0.0)
    print("cerebro: todas las pruebas pasaron")


if __name__ == "__main__":
    _pruebas()
