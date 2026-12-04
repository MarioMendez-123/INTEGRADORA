"""Funciones de carrito.py que mueven el carrito sin la BNO055 (orden MAN), contra el firmware de referencia."""
import math

import pytest

from test_carrito import lib, nuevo


def sin_bno():
    sim, c = nuevo()
    sim.esp32.bno_ok = lambda: False           # como el carrito real hoy: el ESP32 manda rumbo "nan"
    c.esperar(0.5)
    return sim, c


def test_avanzar_sin_brujula_da_error_claro():
    sim, c = sin_bno()
    assert c.imu is False
    with pytest.raises(lib.ErrorCarrito, match="sin brújula"):
        c.avanzar(0.5)


def test_atras_gira_y_adelante_miden_con_las_ruedas():
    sim, c = sin_bno()
    c.atras(0.5)
    assert abs(sim.carrito.x - -0.5) < 0.04, sim.carrito.x
    th0 = math.degrees(sim.carrito.th)
    c.girar_ruedas(90)
    giro = (math.degrees(sim.carrito.th) - th0 + 180) % 360 - 180
    assert abs(giro - 90) < 8, giro
    y0 = sim.carrito.y
    c.adelante(0.5, v=0.2)
    assert abs((sim.carrito.y - y0) - 0.5) < 0.05, sim.carrito.y - y0
    x, y, th = c.pose()                         # la pose de la librería sale de las ruedas
    assert abs(th - 90) < 8 and abs(y - sim.carrito.y) < 0.06, (x, y, th)


def test_ruedas_por_tiempo_y_limites():
    sim, c = sin_bno()
    c.ruedas(0.1, 0.1, 1.0)                    # acoplado en la banda: el reflejo de 40 cm no deja avanzar
    assert abs(sim.carrito.x) < 0.01, sim.carrito.x
    c.ruedas(-0.1, -0.1, 2.0)                  # 2 s hacia atrás a 0.1 m/s
    assert -0.28 < sim.carrito.x < -0.12, sim.carrito.x
    with pytest.raises(lib.ErrorCarrito, match="0.6"):
        c.atras(0.8)
    with pytest.raises(lib.ErrorCarrito, match="0.6"):
        c.ruedas(-0.3, -0.3, 3)


def test_paro_detiene_las_ruedas():
    sim, c = sin_bno()
    sim.circuito.paro_presionado = True
    sim.circuito.evaluar()
    with pytest.raises(lib.ErrorCarrito):
        c.adelante(0.5)
