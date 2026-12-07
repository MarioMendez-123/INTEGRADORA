# Abrir la presentación en OTRA PC (7-dic-2026): pitch en una pantalla, simulación en la otra

Instrucciones para la Claude de la PC de la presentación (Windows). Mario te pasa este archivo: **síguelo de principio a fin sin
preguntar y deja abiertas las dos cosas**: la presentación (pitch con Lumina) en la pantalla principal y el video de simulación en
la otra. Háblale en español. No hagas commit ni push desde esa PC.

**Red (11:40):** la Jetson está en el hotspot "Redmi Note 13 Pro+ 5G" con IP **10.56.219.164**. Esta PC tiene que conectarse a ese mismo Wi-Fi.

## 0. El repo
- La rama es **`jetson-agente`** (no `main`). Si el clon está en otra rama: `git fetch origin && git checkout jetson-agente && git pull`.
- Confirma con `git log -1 --oneline` que estás en el commit de este archivo o uno más nuevo.

## 1. Python y librerías (una sola vez, ~10 min)
1. Python 3.11 o 3.12: `py -3.11 --version` (o `python --version`). Si no hay, instálalo con `winget install Python.Python.3.11` (di antes qué instalas).
2. En la raíz del repo:
   ```
   py -3.11 -m venv backend\.venv
   backend\.venv\Scripts\python.exe -m pip install --upgrade pip
   backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-voice.txt segno
   ```
   (ultralytics baja torch de CPU: son varios cientos de MB.)

## 2. Modelo de voz (una sola vez, ~40 MB)
Descarga `https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip` y descomprímelo para que quede
`C:\aether-voz\vosk-model-small-es-0.42\` (con las carpetas `am`, `conf`, `graph`… directamente adentro).

## 3. `backend\.env` (NUNCA se sube al repo)
Crea `backend\.env` con exactamente esto:
```
ELEVENLABS_VOICE_ID=U9TSK9KHMlMU2qkeXlQP
AETHER_VOICE_MODEL=C:\aether-voz\vosk-model-small-es-0.42
VIVO_HOST=10.56.219.164
VIVO_CODIGO=2468
```
- El ID de voz hace que Lumina use las frases ya grabadas en `backend\tts_cache\` (sin internet ni clave).
- Las frases que no estén grabadas (por ejemplo la respuesta a "¿qué ves?") necesitan `ELEVENLABS_API_KEY`: si Mario quiere,
  que la escriba él a mano en ese `.env`. Nunca la pegues en el chat ni en un archivo del repo.
- `VIVO_HOST` es la IP de la Jetson. Esta PC tiene que estar en la **misma red** que la Jetson. Compruébalo:
  `curl -s -m 4 http://10.56.219.164:8780/estado.json` debe devolver un JSON con `"tipo": "estado"`. Si no contesta, pídele a
  Mario la IP actual de la Jetson (`hostname -I` en la Jetson) y cámbiala en `VIVO_HOST`.

## 4. Abrir las dos pantallas
Con la segunda pantalla (o proyector) ya conectada y en modo **Extender** (Win+P → Extender):
```
powershell -ExecutionPolicy Bypass -File scripts\lanzador\abrir_dos_pantallas.ps1
```
- Abre el video de simulación (`dashboard/assets/funcionamiento.mp4`, en bucle y a pantalla completa) en la pantalla que no es la
  principal, y luego `Aether_Pitch.exe`: servidor, servicio de voz (ventana minimizada) y Edge a pantalla completa en la principal.
- Si el video cae en la pantalla equivocada: dile a Mario que en Configuración → Pantalla marque como principal la de la
  presentación y vuelve a correr el script.

## 5. QR público (para que el público vea la cámara del carrito desde cualquier red)
En otra ventana de PowerShell, **minimizada y abierta todo el tiempo**:
```
powershell -ExecutionPolicy Bypass -File scripts\lanzador\tunel_vivo.ps1
```
Espera la línea verde "QR listo: https://….trycloudflare.com". La lámina "Demo en vivo" toma ese QR sola (recárgala si ya estaba).
Por el túnel solo se mira: Vivo rechaza control y órdenes que lleguen por ahí.

## 6. Comprueba y deja todo abierto
- `curl -s http://127.0.0.1:8000/vivo/estado` → `"disponible": true` (la presentación ve a la Jetson).
- En la pantalla principal: pantalla negra de la intro. Mario hace clic o → para empezar.
- En la otra: el video de simulación corriendo.
- **No cierres** ninguna ventana (Edge del pitch, Edge del video, "Aether · Voz", el túnel). Dile a Mario que todo está listo.

## Guion corto para Mario
**Ojo (11:00):** la Jetson ya corre Vivo con las ruedas reales a 0.12 m/s: "sígueme" y el gesto de una mano **mueven el carrito de verdad**. Dile a Mario que tenga a alguien con la mano en el paro durante la demo y espacio libre alrededor del carrito.

"Lumina" → saluda y cuenta al público · → (o "muéstrales quién eres") carrito en 3D · → interior · → (o "Lumina, empecemos") láminas ·
en la lámina "Demo en vivo": "Lumina, activa Vivo" (la visión a pantalla completa), "¿qué ves?", "sígueme", dos manos 2–3 s = alto,
"Lumina, apaga Vivo" o el botón "✕ Volver a la presentación" (clic o Esc) · → sigue con las láminas.
Detalle completo: `docs/presentacion/GUION_ORADOR_7DIC.md`.
