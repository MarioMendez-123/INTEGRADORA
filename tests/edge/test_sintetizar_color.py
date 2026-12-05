"""La copia sintética cambia el tono de la pieza, no el del fondo, y cae en el mismo reparto que su original."""
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "edge" / "perception"))
import sintetizar_color as sc  # noqa: E402
from train_parts import split_for  # noqa: E402


def test_pieza_blanca_en_banda_negra_queda_oscura():
    imagen = np.full((100, 100, 3), 20, np.uint8)  # banda negra
    imagen[30:70, 30:70] = 240  # pieza blanca
    salida = sc.recolorear(imagen, [[0.5, 0.5, 0.6, 0.6]], "1")
    assert salida[50, 50].max() < 100  # la pieza se oscureció
    assert salida[5, 5].max() == 20  # fuera de la caja no se toca
    assert salida[22, 22].max() <= 25  # la banda dentro de la caja tampoco


def test_pieza_negra_en_escritorio_queda_clara():
    imagen = np.full((100, 100, 3), 220, np.uint8)
    imagen[30:70, 30:70] = 30
    salida = sc.recolorear(imagen, [[0.5, 0.5, 0.6, 0.6]], "0")
    assert salida[50, 50].min() > 180


def test_mismo_reparto():
    for stem in ("1794915240079", "1791313127717", "abc"):
        assert split_for(sc.nombre_mismo_reparto(stem)) == split_for(stem)
