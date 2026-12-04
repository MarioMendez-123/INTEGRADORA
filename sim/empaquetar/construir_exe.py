"""Empaqueta el simulador en un solo ejecutable con PyInstaller (AetherSimulador.exe en Windows).

    python -m pip install pyinstaller websockets pyserial
    python sim/empaquetar/construir_exe.py            # deja el ejecutable en dist/

GitHub lo hace solo en cada push (.github/workflows/simulador-exe.yml) y lo publica en Releases.
El ejecutable lleva Python, websockets, pyserial, el simulador (sim/), el modelo 3D y la librería de programas
(edge/navigation). Si falta sim/generado/ lo arma con sim/modelo_desde_repo.py.
"""
import pathlib
import shutil
import subprocess
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ETAPA = RAIZ / "build" / "aether_etapa"
NOMBRE = "AetherSimulador"
IGNORAR = shutil.ignore_patterns("__pycache__", "*.pyc", "pruebas", "empaquetar")


def main():
    if not (RAIZ / "sim" / "generado" / "carrito_3d.html").exists():
        subprocess.run([sys.executable, str(RAIZ / "sim" / "modelo_desde_repo.py")], check=True)
    shutil.rmtree(ETAPA, ignore_errors=True)
    shutil.copytree(RAIZ / "sim", ETAPA / "sim", ignore=IGNORAR)
    nav = ETAPA / "edge" / "navigation"
    nav.mkdir(parents=True)
    for f in ("carrito.py", "mision.py", "correr_programa.py"):
        shutil.copy2(RAIZ / "edge" / "navigation" / f, nav / f)
    shutil.copytree(RAIZ / "edge" / "navigation" / "programas", nav / "programas", ignore=IGNORAR)
    sep = ";" if sys.platform == "win32" else ":"
    orden = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--console", "--name", NOMBRE,
             "--distpath", str(RAIZ / "dist"), "--workpath", str(RAIZ / "build" / "pyinstaller"), "--specpath", str(RAIZ / "build"),
             "--add-data", f"{ETAPA / 'sim'}{sep}sim", "--add-data", f"{ETAPA / 'edge'}{sep}edge",
             "--hidden-import", "serial.tools.list_ports", "--hidden-import", "serial.urlhandler.protocol_socket",
             str(RAIZ / "sim" / "abrir_simulador.py")]
    subprocess.run(orden, check=True)
    print("Listo:", next((RAIZ / "dist").glob(NOMBRE + "*")))


if __name__ == "__main__":
    main()
