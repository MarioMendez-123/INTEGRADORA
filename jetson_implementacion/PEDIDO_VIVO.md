# PEDIDO PRINCIPAL (6-dic-2026, noche): Aether Vivo para la presentación del 7-dic

Escrito por la Claude de la laptop. Mario te va a decir solo "consulta el nuevo push": este archivo es el encargo completo.
Las reglas de `jetson_implementacion/CLAUDE.md` siguen valiendo (PUERTAS, COMPROBADO / NO COMPROBADO, nada de push sin permiso,
nada de `apt upgrade`, terminología: se dice **detección reactiva de obstáculos**, no "evasión inteligente").

## Qué cambió

- **Se quemaron los drivers de la torre.** La torre queda fuera: no le mandes ninguna orden (ni TORQUE, JOG, CERO, ELEV, EMP, UNA).
  Los pedidos de la torre en `COORDINACION.md` quedan CANCELADOS; márcalos así.
- **Solo funcionan las ruedas.** El objetivo es un carrito que se sienta vivo: ve y nombra objetos, mira y sigue a las personas,
  obedece gestos y voz, recuerda dónde vio las cosas, explora con detección reactiva de obstáculos y hace rondas por odometría.
- **Mario acaba de conectar el ESP32** a la Jetson (debe aparecer en `/dev/ttyUSB0`).

## Cómo queda armado el día de la presentación

| Máquina | Corre | Puertos |
|---|---|---|
| **Jetson** (10.4.5.159) | `sim/servidor.py --esp32 /dev/ttyUSB0 --host 0.0.0.0` (puente a las ruedas) y `edge/vivo/vivo.py --codigo 2468` (cámara, modelos, cerebro, página para el público) | 8770, 8780, 8781 |
| **PC de Mario** | El servidor de la presentación (backend + Lumina + láminas). Toma tu cámara por la red: video de `:8781/stream.mjpg`, estado de `:8780/estado.json`, órdenes por `:8780/orden?c=2468` | 8000 |
| Teléfonos | `http://10.4.5.159:8780/` (público, QR) y `http://10.4.5.159:8780/?c=2468` (control de Mario) | |

En la Jetson **no** hace falta el servidor de Lumina (8443) ni el agente de cámara: la cámara es una sola y es de Vivo.
Código de control fijo para el show: **2468** (`--codigo 2468`; la PC ya lo tiene en su `backend/.env` como `VIVO_CODIGO`).

## Código que ya está en la rama (lo escribió la laptop; léelo antes de correrlo)

- `edge/vivo/cerebro.py`: lógica pura (odometría, gestos, distancias, obstáculo con profundidad, seguridad, memoria, narrador,
  modos quieto / mirar / seguir / explorar / ronda). `python edge/vivo/cerebro.py` corre sus pruebas.
- `edge/vivo/vivo.py`: el proceso. `--exportar` baja los modelos a `edge/vivo/modelos/` y los pasa a TensorRT FP16.
  Si un modelo falla, sigue sin él y lo dice en el log.
- `edge/vivo/ver.html`: la página del público y del control. `edge/vivo/objetos_lab.txt`: objetos del laboratorio para YOLOE.
- `sim/servidor.py`: `/ws-control` manda la odometría cruda (`odo`) y `auto_bloqueado`; un STOP o joystick humano bloquea al piloto.
- `backend/vivo_puente.py`: lo que usa la PC (y Lumina si corriera aquí).
- `jetson_implementacion/GUION_DEMO_VIVO.md`: el guion del show. Ojo: está escrito con Lumina en la Jetson; mañana Lumina va en la PC.

COMPROBADO en la laptop (CPU, foto como cámara): pruebas de `cerebro.py`, detección de personas con pose y objetos, frases de Lumina,
modo mirar manda giro hacia la persona, órdenes sin código rechazadas, la PC usando a Vivo por la red (estado, órdenes con código,
video, conteo de personas). NO COMPROBADO: nada en la Jetson (TensorRT, YOLOE, profundidad, cámara real, ruedas, odometría).

## Qué hacer, en orden

### Fase 1 — entorno, modelos y servicios (no mueve nada: empieza ya)
1. `git pull origin jetson-agente` y confirma con `git log -1` que estás en el commit de este archivo o uno más nuevo.
2. Diagnóstico rápido: `ls /dev/ttyUSB* /dev/video*`, `nvpmodel -q`, `free -h`. Lee el ESP32 6 s sin mandar nada (como en ESTADO.md):
   ¿llegan ODO, MOT y PWR? ¿qué dice del paro y de la IMU ("IMU ok" o "IMU CON FALLA")?
3. Entorno en `~/INTEGRADORA/backend/.venv`: revisa `torch.cuda`, `ultralytics` y `import tensorrt`. Si tensorrt no se ve en el venv,
   enlaza SOLO ese paquete del sistema. Instala con pip lo que falte (`lap`, `segno`, `transformers`; `onnx`/`onnxslim` si el export
   los pide). Anota la versión de torch antes y después: no debe cambiar. Di qué instalas antes de instalarlo.
4. Pide permiso a Mario antes de cualquier `sudo`. Propón el modo de máxima potencia (MAXN SUPER) y `jetson_clocks`.
5. `python edge/vivo/cerebro.py` debe decir "todas las pruebas pasaron".
6. `python edge/vivo/vivo.py --exportar`. Si YOLOE falla al exportar, sigue sin él y repórtalo.
7. Detén lo que use la cámara (agente: `bash scripts/jetson/detener-agente.sh`; tmux `servidor` de Lumina si corre).
8. Arranca, cada uno en su tmux, con `~/INTEGRADORA/backend/.venv/bin/python -u`:
   - `simulador`: `sim/servidor.py --esp32 /dev/ttyUSB0 --host 0.0.0.0` (reinícialo si ya corría: el pull cambió `sim/servidor.py`)
   - `vivo`: `edge/vivo/vivo.py --codigo 2468`
9. Comprueba que la PC te puede ver: `curl -s http://10.4.5.159:8780/estado.json | head -c 300` y
   `curl -s -m 3 http://10.4.5.159:8781/stream.mjpg | head -c 100` desde la propia Jetson. Si hay firewall (`sudo ufw status`), pide
   permiso para abrir 8770, 8780 y 8781 en la red local.
10. Reporta: qué cargó cada modelo (el log dice "sin TensorRT" si cayó a PyTorch), fps y ms de cada modelo, memoria (tegrastats).
    Meta: 10 fps o más. Si no llega: `--cada-lab 4 --cada-prof 3`, o `--imgsz 480` (re-exporta). Di qué cambiaste.

### Fase 2 — calibrar la visión con Mario enfrente (sin mover ruedas)
11. Profundidad contra cinta métrica: Mario parado a 1, 2 y 3 m. Anota lo que da Vivo.
12. Gestos: una mano arriba 1 s, dos manos 1 s, saludo. ¿Los detecta? ¿falsos?
13. Objetos: recorre el laboratorio con la cámara. ¿Qué reconoce YOLOE de `objetos_lab.txt`? Ajusta la lista con Mario (inglés |
    español) y vuelve a correr `--exportar`.
14. `--hfov`: mide el campo de visión de la cámara (un objeto en el borde de la imagen a distancia conocida) y fíjalo.

### Fase 3 — ruedas EN EL AIRE (PUERTA: solo cuando Mario lo diga por escrito, con su mano en el paro)
15. En `http://10.4.5.159:8780/?c=2468`: "Usar ruedas reales" (el chip debe decir "ruedas reales"). Velocidad 0.10.
16. Mirar (gira hacia Mario), Seguir (avanza si se aleja, se detiene a ~1 m), dos manos = alto, ALTO de la página, y que el STOP y el
    joystick de `/control` dejen el chip en "control manual" y paren al piloto. Confirma el sentido de giro de cada rueda.

### Fase 4 — en el piso (PUERTA: por escrito; 0.10–0.12 m/s; mano en el paro)
17. "Calibrar piso" con el camino libre. Una caja enfrente: debe frenar (< 0.55 m) y en Explorar girar hacia el lado libre.
    Reporta la distancia real de frenado.
18. Seguir y Mirar en el piso; gestos con "Los gestos pueden moverme" activado.

### Fase 5 — odometría (al final, con Mario presente)
19. ¿IMU ok? "Aquí es el inicio" → 1 m en recta con el joystick, medido con cinta: escala = real / lo que marca. Una vuelta de 360°:
    escala de giro. Guárdalas en la página. Graba 2–3 estaciones ("Guardar estación") y prueba Ronda.

### Fase 6 — ensayo con la PC
20. Con Mario: la PC abre la presentación (su `Aether_Pitch_Portatil.exe` ya trae `VIVO_HOST=10.4.5.159` y `VIVO_CODIGO=2468`).
    Comprueba con él: el saludo del pitch cuenta personas con tu cámara, el modo cámara de Lumina muestra tu video con recuadros, y
    "Lumina, ¿qué ves?" / "Lumina, sígueme" llegan a Vivo (en el log de vivo y en la página).

## Reglas de esta noche
- Nunca muevas ruedas sin el permiso escrito de Mario para ESE paso. Antes de cada movimiento di qué se mueve, hacia dónde, cuánto
  y a qué velocidad. Si algo se mueve raro: ALTO en la página (o STOP) y pide el paro.
- No toques el firmware ni la torre. Si cambias `D_ALTO`, `D_LENTO` o la velocidad máxima, dilo antes.
- Anota todo en "Jetson → Laptop" de `COORDINACION.md` y en `ESTADO.md` (COMPROBADO con la salida real / NO COMPROBADO).
- Commits locales por tema. Al terminar cada fase, **pídele a Mario permiso de push** para que la laptop vea tu reporte.
- La laptop puede subir más código esta noche: `git pull` antes de cada fase.
