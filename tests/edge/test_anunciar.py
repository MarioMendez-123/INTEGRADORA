"""El anuncio de voz de la Jetson (jetson_implementacion/herramientas/anunciar.py): no dice "listo" si algo falta."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "jetson_implementacion" / "herramientas"))
import anunciar as an  # noqa: E402

BIEN = {"ms": {"pose": 20, "prof": 60}, "modelos": {"prof": "Depth"}, "cam_edad": 0.1, "carrito": {"paro_mv": 2000}}


def _falta(monkeypatch, vivo=BIEN, caidos=(), red=True):
    def pide(url):
        if any(c in url for c in caidos):
            return None
        return json.dumps(vivo).encode() if "estado.json" in url else b'{"status": "ok"}'
    monkeypatch.setattr(an, "pide", pide)
    monkeypatch.setattr(an, "mi_ip", lambda: "10.0.0.5" if red else "")
    return an.revisar()


def test_revisar_dice_que_falta(monkeypatch):
    assert _falta(monkeypatch) == []
    assert _falta(monkeypatch, red=False) == ["red"]
    assert _falta(monkeypatch, caidos=[":8780"]) == ["vision"]
    assert _falta(monkeypatch, caidos=[":8770"], vivo={**BIEN, "carrito": {"paro_mv": None}}) == ["simulador"]
    assert _falta(monkeypatch, caidos=[":8443"]) == ["servidor"]
    assert _falta(monkeypatch, vivo={**BIEN, "carrito": {"paro_mv": None}}) == ["ruedas"]
    assert _falta(monkeypatch, vivo={**BIEN, "cam_edad": None, "ms": {}}) == ["camara"]
    assert _falta(monkeypatch, vivo={**BIEN, "ms": {"pose": 20}}) == ["vision"]
    assert _falta(monkeypatch, vivo={**BIEN, "modelos": {"lab": "FALLA: memoria"}}) == ["vision"]


def _correr(monkeypatch, guion):
    """guion(segundo) -> lo que falta en ese momento. Devuelve [(segundo, lo que dijo)]."""
    reloj, dicho = [0.0], []
    monkeypatch.setattr(an, "revisar", lambda: guion(reloj[0]))
    monkeypatch.setattr(an, "decir", lambda c: dicho.append((reloj[0], list(c))))
    an.anunciar(dormir=lambda s: reloj.__setitem__(0, reloj[0] + s), reloj=lambda: reloj[0])
    return dicho


def test_anuncia_solo_cuando_todo_responde(monkeypatch):
    assert _correr(monkeypatch, lambda t: ["vision", "servidor"] if t < 120 else []) == [(120.0, ["listo"])]


def test_avisa_lo_que_falta_una_vez_y_luego_listo(monkeypatch):
    dicho = _correr(monkeypatch, lambda t: ["camara"] if t < 600 else [])
    assert [d[1] for d in dicho] == [["parcial", "camara"], ["listo"]] and 300 < dicho[0][0] < 310


def test_carrito_apagado_no_espera_cinco_minutos(monkeypatch):
    dicho = _correr(monkeypatch, lambda t: ["vision"] if t < 90 else ["ruedas"] if t < 400 else [])
    assert [d[1] for d in dicho] == [["parcial", "ruedas"], ["listo"]] and 130 < dicho[0][0] < 145


def test_cada_frase_tiene_su_grabacion():
    assert set(an.VOZ.glob("*.wav")) == {an.archivo(c) for c in an.FRASES}


def test_dice_la_ip_dos_veces(monkeypatch, tmp_path):
    monkeypatch.setattr(an, "mi_ip", lambda: "10.56.219.164")
    d = an.direccion()
    assert "".join(d) == "direccion10.56.219.164repito10.56.219.164"
    an.unir(["listo", *d], tmp_path / "a.wav")
    with an.wave.open(str(tmp_path / "a.wav")) as w:
        assert 12 < w.getnframes() / w.getframerate() < 30
    monkeypatch.setattr(an, "mi_ip", lambda: "")
    assert an.direccion() == []
