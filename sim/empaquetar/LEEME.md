# Simulador Aether en un solo archivo (AetherSimulador.exe)

Un doble clic abre el simulador del carrito en el navegador, sin instalar Python ni nada más. Si el ESP32 está conectado
por USB, lo encuentra solo y puedes usar **Simulación + ESP32 real** (el joystick y los programas mueven las ruedas de verdad).

## Instalar en Windows (laptop)

1. Descarga el archivo:
   **https://github.com/MarioMendez-123/INTEGRADORA/releases/download/simulador/AetherSimulador.exe**
   (o entra a la página del repo → *Releases* → **Simulador Aether (Windows)** → `AetherSimulador.exe`).
2. Crea una carpeta, por ejemplo `C:\Aether`, y mueve ahí el `.exe`. Ahí mismo se va a crear `programas_aether\`,
   donde se guardan los programas que escribas en la pestaña **Programar**.
3. Doble clic en `AetherSimulador.exe`.
   - La primera vez Windows puede decir **"Windows protegió su PC"** (el archivo no está firmado): *Más información* → **Ejecutar de todas formas**.
   - Si el Firewall pregunta, puedes darle **Cancelar**: el simulador solo escucha dentro de la misma computadora (127.0.0.1).
4. Se abre una ventana negra (el servidor) y, a los pocos segundos, el navegador en **http://localhost:8770**.
   **No cierres la ventana negra** mientras uses el simulador; para salir, ciérrala.

### Con el ESP32 real
- Conecta el ESP32 por USB **antes o después** de abrir: el simulador lo busca cada segundo.
- Si Windows no le asigna un puerto COM, instala el driver **CP210x** de Silicon Labs (el chip USB del ESP32).
- En la página: **Simulación + ESP32 real** → barra **Velocidad máxima** en 0.10 → pestaña **Monitor** → `REARME` + Enter.
- Llantas en el aire y la mano en el paro la primera vez.

### Opciones (desde una terminal, en la carpeta del .exe)
| Comando | Qué hace |
|---|---|
| `AetherSimulador.exe --sin-esp32` | Solo simulación, no busca el ESP32 |
| `AetherSimulador.exe --esp32 COM5` | Usa ese puerto en lugar de buscarlo |
| `AetherSimulador.exe --sin-navegador` | No abre el navegador (ábrelo tú en http://localhost:8770) |

## En la Jetson
El `.exe` es solo para Windows. En la Jetson se abre igual desde el repo:

    cd ~/INTEGRADORA && backend/.venv/bin/python sim/abrir_simulador.py

o con el icono **Aether Simulador** del escritorio (`jetson_implementacion/herramientas/instalar_icono_simulador.sh` lo crea).

## Cómo se construye
GitHub lo compila solo en cada `git push` que toque `sim/`, `edge/navigation/` o la guía 3D
(`.github/workflows/simulador-exe.yml`): arma el modelo 3D (`sim/modelo_desde_repo.py`), empaqueta con PyInstaller
(`sim/empaquetar/construir_exe.py`), lo prueba abriendo la página y corriendo un programa (`sim/empaquetar/probar_exe.py`)
y lo sube a *Releases* con la etiqueta `simulador` (siempre el mismo enlace de descarga).

Para construirlo a mano en Windows:

    python -m pip install pyinstaller websockets pyserial
    python sim/empaquetar/construir_exe.py        # queda en dist\AetherSimulador.exe

Lo que va dentro: Python, websockets, pyserial, `sim/` (servidor, firmware de referencia, página, modelo 3D) y
`edge/navigation/` (librería `carrito.py`, `mision.py`, `correr_programa.py` y los programas de ejemplo).
Lo que dice el simulador es una estimación, no una prueba del carrito real.
