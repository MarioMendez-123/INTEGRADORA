"""La torre (3 NEMA 17 con A4988, rev. eléctrica 3.29) contra el firmware de referencia y las órdenes PROPUESTAS."""
from firmware_ref import FirmwareRef
from nucleo import torre as T
from nucleo.simulacion import Simulacion
from servidor import Servidor


def preparar(sim=None, cerca=True):
    """Simulación con el ESP32 de referencia. cerca: los ejes empiezan a pocos mm de su home (pruebas rápidas)."""
    sim = sim or Simulacion()
    sal = []
    fw = FirmwareRef(sim, lambda b: sal.append(b.decode()))
    sim.gancho = fw.paso
    if cerca:
        for ident, x in (("M3", T.H_HOME + 0.004), ("M4", T.H_HOME + 0.004), ("M5", 0.010)):
            m = sim.torre.motores[ident]
            m.x = m.xe = x
    sim.circuito.kcd1 = True
    sim.circuito.evaluar()
    sim.paso(0.3)
    return sim, fw, sal


def mandar(sim, linea):
    sim.esp32.usb_rx += (linea + "\n").encode()


def esperar(sim, sal, ident, maximo):
    """Corre hasta el EVT de esa orden; regresa la línea (o None)."""
    t0 = sim.t
    while sim.t - t0 < maximo:
        sim.paso(0.05)
        for ln in "".join(sal).splitlines():
            if ln.startswith(f"EVT {ident} "):
                return ln
    return None


def con_home(sim=None):
    sim, fw, sal = preparar(sim)
    mandar(sim, "HOME 1 TODO")
    assert esperar(sim, sal, 1, 30) == "EVT 1 DONE home"
    return sim, fw, sal


def test_home_y_subir_sin_perder_pasos():
    sim, fw, sal = con_home()
    e = sim.estado()["torre"]
    assert abs(e["elevador"]["plataforma_cm"] - 38.35) < 0.02 and abs(e["empujador_cm"]) < 0.05
    assert sim.circuito.finales_torre >= {"FC1", "FC2", "FC3"}                 # en home los tres finales están presionados
    mandar(sim, "ELEV 2 0.4035")                                              # 2 cm arriba
    assert esperar(sim, sal, 2, 10) == "EVT 2 DONE elev"
    e = sim.estado()["torre"]
    assert abs(e["elevador"]["izq_cm"] - 40.35) < 0.01 and abs(e["elevador"]["der_cm"] - 40.35) < 0.01
    assert all(m["perdidos"] == 0 for m in e["motores"]) and not e["elevador"]["trabada"]
    assert {"FC1", "FC2"}.isdisjoint(sim.circuito.finales_torre)
    twr = [ln for ln in "".join(sal).splitlines() if ln.startswith("TWR")][-1].split()
    assert twr[1] == "403.5" and twr[3:5] == ["1", "1"] and twr[-1] == "1"
    mandar(sim, "ELEV 3 0.3835")                                              # regresar al home pisa FC1/FC2 a propósito
    assert esperar(sim, sal, 3, 10) == "EVT 3 DONE elev"
    mandar(sim, "ELEV 4 0.4135")
    assert esperar(sim, sal, 4, 10) == "EVT 4 DONE elev"
    mandar(sim, "ELEV 5 0.3835")
    sim.paso(1.0)
    sim.circuito.finales_presionados.add("FC1")                                # cable de FC1 roto a media bajada
    sim.circuito.evaluar()
    assert esperar(sim, sal, 5, 1) == "EVT 5 FAULT final_elev"


def test_empujador_y_reglas_de_seguridad():
    sim, fw, sal = con_home()
    mandar(sim, "EMP 2 0.05")
    assert esperar(sim, sal, 2, 5) == "EVT 2 DONE emp"
    assert abs(sim.estado()["torre"]["empujador_cm"] - 5.0) < 0.05
    mandar(sim, "ELEV 3 0.45")                                                # la placa del empujador está afuera
    assert esperar(sim, sal, 3, 1) == "EVT 3 FAULT empujador_fuera"
    mandar(sim, "EMP 4 0.30")
    assert esperar(sim, sal, 4, 1) == "EVT 4 FAULT fuera_de_rango"
    mandar(sim, "EMP 5 0")
    assert esperar(sim, sal, 5, 5) == "EVT 5 DONE emp"
    mandar(sim, "ELEV 6 0.90")
    assert esperar(sim, sal, 6, 1) == "EVT 6 FAULT fuera_de_rango"


def test_sin_home_no_se_mueve():
    sim, fw, sal = preparar()
    mandar(sim, "ELEV 1 0.45")
    assert esperar(sim, sal, 1, 1) == "EVT 1 FAULT sin_home"
    mandar(sim, "EMP 2 0.05")
    assert esperar(sim, sal, 2, 1) == "EVT 2 FAULT sin_home"


def test_paro_corta_y_pierde_el_home():
    sim, fw, sal = con_home()
    mandar(sim, "ELEV 2 0.45")
    sim.paso(1.0)
    sim.circuito.paro_presionado = True
    sim.circuito.evaluar()
    assert esperar(sim, sal, 2, 1) == "EVT 2 FAULT paro"
    e = sim.estado()["torre"]
    assert not any(m["fuerza"] for m in e["motores"]) and "VMOT" in e["drivers"][0]["motivo"]
    sim.circuito.paro_presionado = False
    sim.circuito.evaluar()
    sim.paso(0.1)
    mandar(sim, "REARME")
    sim.paso(0.2)
    mandar(sim, "ELEV 3 0.40")
    assert esperar(sim, sal, 3, 1) == "EVT 3 FAULT sin_home"


def test_demasiado_rapido_se_atasca():
    sim, fw, sal = con_home()
    fw.torre.fuerza(True)
    fw.torre.ge.mover_a(10 * 1600, 30 * 1600, 400 * 1600)                    # 10 mm a 30 mm/s: 3× lo que aguanta
    sim.paso(2.0)
    e = sim.estado()["torre"]
    assert any(m["atascado"] or m["perdidos"] > 100 for m in e["motores"][:2])
    assert e["elevador"]["plataforma_cm"] < 38.35 + 0.9                    # no llegó a los 10 mm


def test_bobina_al_reves_traba_la_plataforma():
    s = Servidor(None)
    sim, fw, sal = con_home(s.sim)
    s.falla_torre("bobina_m4")
    sim.circuito.evaluar()
    mandar(sim, "ELEV 2 0.40")
    esperar(sim, sal, 2, 15)                       # el firmware no se entera (lazo abierto): contesta DONE igual
    e = sim.estado()["torre"]
    assert e["elevador"]["trabada"] and e["motores"][1]["sentido"] < 0


def test_motor_en_caliente_quema_el_driver_y_con_paro_no():
    sim, fw, sal = con_home()
    c = sim.circuito
    for k in ("h68", "h69", "h70", "h71"):        # los 4 hilos de M5 (empujador) en J9
        c.cortar(k)
    c.evaluar()
    sim.paso(0.05)
    assert "A3" in c.danos
    sim2, fw2, sal2 = con_home()
    c2 = sim2.circuito
    c2.paro_presionado = True
    c2.evaluar()
    sim2.paso(0.05)
    for k in ("h68", "h69", "h70", "h71"):
        c2.cortar(k)
    c2.evaluar()
    sim2.paso(0.05)
    assert "A3" not in c2.danos


def test_plan_b_sin_fuerza_se_cae_y_con_fuerza_no():
    sim, fw, sal = con_home()
    sim.torre.poner_avance(0.008)
    mandar(sim, "TORQUE 2 1")
    sim.paso(1.0)
    alto = sim.estado()["torre"]["elevador"]["plataforma_cm"]
    sim.torre.fixtures = 4
    sim.paso(1.0)
    assert abs(sim.estado()["torre"]["elevador"]["plataforma_cm"] - alto) < 0.05
    mandar(sim, "TORQUE 3 0")
    sim.paso(2.0)
    assert sim.estado()["torre"]["elevador"]["plataforma_cm"] < alto - 0.2


def test_fallas_de_un_toque_y_reiniciar_cableado():
    s = Servidor(None)
    sim = s.sim
    sim.circuito.kcd1 = True
    sim.circuito.evaluar()
    sim.paso(0.1)
    s.falla_torre("puente_ms")
    sim.circuito.evaluar()
    sim.paso(0.05)
    assert sim.estado()["torre"]["drivers"][0]["micro"] == 1
    s.accion({"accion": "reiniciar_cableado"})
    sim.paso(0.05)
    assert sim.estado()["torre"]["drivers"][0]["micro"] == 16
    for cual in Servidor.FALLAS_TORRE:
        s.falla_torre(cual)
        s.accion({"accion": "reiniciar_cableado"})
    sim.paso(0.05)
    assert not sim.circuito.danos                   # volver a la guía no cuenta como desconectar en caliente
