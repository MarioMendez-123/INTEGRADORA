"""Rompe el sesgo de fondo del dataset de piezas.

Todas las piezas negras (pieza_scrap) se fotografiaron en un escritorio y todas
las blancas (pieza_buena) sobre la banda: el modelo aprendió "banda = buena" y
daba PASS a una pieza negra puesta en la banda. Este script crea, por cada foto
de images/inbox, una copia con la pieza del color contrario y la clase
contraria: las blancas de la banda se oscurecen (scrap sobre banda) y las negras
del escritorio se aclaran (buena sobre escritorio). Así el color es lo único que
separa las clases.

La copia cae en el mismo reparto train/val que su original (no se filtra la
misma escena a validación).

Uso, desde edge/perception:  python sintetizar_color.py   y luego   python train_parts.py
"""

from pathlib import Path

import cv2
import numpy as np

from train_parts import PARTS_DIR, split_for

PREFIJO = "sint_"
CLASE_CONTRARIA = {"0": "1", "1": "0"}
# ponytail: tono fijo del plástico negro bajo luz de taller; si la cámara real ve otro gris, ajustar aquí.
GRIS_NEGRA = 0.30  # la pieza blanca queda al 30 % de su brillo (255 -> 76)
GRIS_BLANCA = 0.30  # la negra se aclara hasta que su "oscuridad" quede al 30 %


def nombre_mismo_reparto(stem: str) -> str:
    for n in range(100):
        candidato = f"{PREFIJO}{stem}_{n}"
        if split_for(candidato) == split_for(stem):
            return candidato
    raise RuntimeError(stem)


def recolorear(imagen: np.ndarray, cajas: list[list[float]], clase: str) -> np.ndarray:
    """Dentro de cada caja separa la pieza del fondo con Otsu y le cambia el tono."""
    salida = imagen.astype(np.float32)
    alto, ancho = imagen.shape[:2]
    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
    for cx, cy, w, h in cajas:
        x1, y1 = max(0, int((cx - w / 2) * ancho)), max(0, int((cy - h / 2) * alto))
        x2, y2 = min(ancho, int((cx + w / 2) * ancho)), min(alto, int((cy + h / 2) * alto))
        if x2 - x1 < 4 or y2 - y1 < 4:
            continue
        _, mascara = cv2.threshold(gris[y1:y2, x1:x2], 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if clase == "0":  # la pieza es la parte oscura
            mascara = 255 - mascara
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        mascara = cv2.GaussianBlur(mascara, (7, 7), 0)[..., None] / 255.0
        trozo = salida[y1:y2, x1:x2]
        # gris neutro: el plástico de las dos piezas no tiene color
        neutro = trozo.mean(axis=2, keepdims=True).repeat(3, axis=2)
        nuevo = neutro * GRIS_NEGRA if clase == "1" else 255 - (255 - neutro) * GRIS_BLANCA
        salida[y1:y2, x1:x2] = trozo * (1 - mascara) + nuevo * mascara
    return np.clip(salida, 0, 255).astype(np.uint8)


def main() -> int:
    imagenes, etiquetas = PARTS_DIR / "images" / "inbox", PARTS_DIR / "labels" / "inbox"
    for vieja in list(imagenes.glob(f"{PREFIJO}*")) + list(etiquetas.glob(f"{PREFIJO}*")):
        vieja.unlink()
    hechas = 0
    for foto in sorted(imagenes.glob("*.jpg")):
        etiqueta = etiquetas / f"{foto.stem}.txt"
        if not etiqueta.is_file():
            continue
        filas = [l.split() for l in etiqueta.read_text().splitlines() if l.strip()]
        clases = {f[0] for f in filas}
        if len(clases) != 1 or not clases <= CLASE_CONTRARIA.keys():
            continue  # foto con las dos clases: no se sabe qué recolorear
        clase = clases.pop()
        nueva = recolorear(cv2.imread(str(foto)), [list(map(float, f[1:5])) for f in filas], clase)
        stem = nombre_mismo_reparto(foto.stem)
        cv2.imwrite(str(imagenes / f"{stem}.jpg"), nueva)
        (etiquetas / f"{stem}.txt").write_text(
            "".join(f"{CLASE_CONTRARIA[clase]} {' '.join(f[1:])}\n" for f in filas)
        )
        hechas += 1
    print(f"{hechas} fotos sintéticas en {imagenes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
