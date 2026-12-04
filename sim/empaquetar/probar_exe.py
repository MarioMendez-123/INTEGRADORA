"""Prueba el ejecutable empaquetado: lo abre sin navegador ni ESP32, pide la página y el modelo 3D,
enciende el carrito simulado y corre un programa con las funciones sin brújula hasta "programa terminado".

    python sim/empaquetar/probar_exe.py dist/AetherSimulador.exe
Necesita `websockets`. Usa los puertos 8770, 7700 y 7701: cierra antes cualquier simulador abierto.
"""
import asyncio
import json
import subprocess
import sys
import time
import urllib.request

import websockets

PROGRAMA = 'atras(0.60, avisar=False)          # acoplado en la banda: 0.6 m para salir de las guías antes de girar\ngirar_ruedas(90)\nadelante(0.20)\ndecir("prueba del exe: ok")\n'


def http(ruta):
    with urllib.request.urlopen(f"http://127.0.0.1:8770{ruta}", timeout=5) as r:
        return r.status, len(r.read())


async def programa():
    async with websockets.connect("ws://127.0.0.1:8770/", max_size=2 ** 24) as ws:
        await ws.send(json.dumps({"accion": "kcd1", "valor": True}))
        await asyncio.sleep(2)
        await ws.send(json.dumps({"accion": "prog_guardar", "nombre": "prueba_exe", "codigo": PROGRAMA}))
        await ws.send(json.dumps({"accion": "prog_ejecutar", "nombre": "prueba_exe"}))
        t0 = time.time()
        salida = []
        while time.time() - t0 < 120:
            d = json.loads(await asyncio.wait_for(ws.recv(), 10))
            if d.get("tipo") == "estado":
                salida = d["prog"]["salida"]
                if any("terminó con código" in s or "programa terminado" in s for s in salida) and not d["prog"]["corriendo"]:
                    break
        return salida


def main():
    exe = sys.argv[1]
    p = subprocess.Popen([exe, "--sin-navegador", "--sin-esp32"])
    try:
        for _ in range(150):
            try:
                http("/")
                break
            except OSError:
                time.sleep(0.2)
        print("página:", http("/"), " modelo 3D:", http("/generado/carrito_3d.html"))
        salida = asyncio.run(programa())
        print("\n".join(salida))
        if not any("programa terminado" in s for s in salida):
            sys.exit("FALLÓ: el programa no terminó bien")
        print("PRUEBA OK")
    finally:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()


if __name__ == "__main__":
    main()
