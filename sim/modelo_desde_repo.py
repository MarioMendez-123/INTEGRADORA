"""Arma sim/generado/ (el modelo 3D del carrito) con la guía de armado 3.48 que ya está en el repo (dashboard/armado48*).

    python sim/modelo_desde_repo.py

Sirve cuando no tienes el HTML original de la guía (por ejemplo en la Jetson o al compilar el .exe en GitHub).
Da el mismo resultado que se armó a mano en la Jetson el 24-nov (comprobado byte por byte el 3-dic).
Si tienes la guía original, usa `preparar_modelo.py` con ella.
"""
import importlib.util
import pathlib
import shutil
import sys
import tempfile

AQUI = pathlib.Path(__file__).resolve().parent
GUIA = AQUI.parent / "dashboard"


def main():
    h = (GUIA / "armado48.html").read_text(encoding="utf-8")
    modulo = '<script type="module" src="/armado48.js"></script>'
    if h.count(modulo) != 1:
        sys.exit("dashboard/armado48.html cambió: revisa este script")
    h = h.replace('<script src="/armado-head.js"></script>', "").replace("/armado48-data/", "data/")
    src = (GUIA / "armado48.src.js").read_text(encoding="utf-8")
    h = h.replace(modulo, '<script type="importmap">{"imports":{"three":"./vendor/three/build/three.module.js",'
                          '"three/addons/":"./vendor/three/examples/jsm/"}}</script>\n<script type="module">\n' + src + "\n</script>")
    with tempfile.TemporaryDirectory() as tmp:
        guia = pathlib.Path(tmp) / "guia"
        guia.mkdir()
        (guia / "index.html").write_text(h, encoding="utf-8")
        shutil.copytree(GUIA / "armado48-data", guia / "data")
        spec = importlib.util.spec_from_file_location("preparar_modelo", AQUI / "preparar_modelo.py")
        pm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pm)
        sys.argv = [sys.argv[0], str(guia)]
        pm.main()
    shutil.copytree(GUIA / "vendor" / "three", AQUI / "generado" / "vendor" / "three", dirs_exist_ok=True)


if __name__ == "__main__":
    main()
