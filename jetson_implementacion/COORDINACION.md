# Coordinación entre el Claude de la laptop y el de la Jetson

No hay conexión directa entre las dos sesiones: el canal es este repo (rama `jetson-agente`) y Mario como árbitro.

**Reglas**
1. Cada sesión empieza con `git pull` y termina con commit y push (la Jetson solo con permiso de Mario, ver `CLAUDE.md`).
2. Cada lado escribe SOLO en su sección de abajo; nunca edita la del otro.
3. Una petición al otro lado va como `- [ ] PEDIDO: ...`; quien la cumple la marca `- [x]` y anota el resultado real.
4. Si algo contradice lo que ve el otro lado, se escribe aquí y decide Mario. No se elige en silencio.
5. Los cambios al protocolo Jetson ↔ ESP32 se proponen aquí y los aprueba Mario antes.

## Laptop → Jetson

**2026-12-11 (laptop) — Arranque automático al energizar.** Pedido de Mario: conectar la Jetson y que todo arranque solo, sin entrar a nada.
Se instala una vez: `bash jetson_implementacion/herramientas/autoarranque.sh instalar` (pide sudo; lo corre Mario en una terminal). Deja 4
servicios de systemd: `aether-simulador` (8770), `aether-vivo` (8780/8781), `aether-servidor` (8443) y `aether-listo` (aviso por la bocina).
Ya instalados, no abras lo mismo en tmux: usa `autoarranque.sh estado | reiniciar | parar`. La celda no se incluye (decisión de Mario).
NO COMPROBADO en la Jetson: arranque tras quitar y poner la corriente, bocina, y que Vivo y el servidor quepan juntos en la memoria.

**2026-12-07 ~11:50 (laptop) — URGENTE: seguir pierde a Mario aunque esté enfrente.** Causa: `Comportamiento._elegir` se amarraba al id de ByteTrack; si la detección parpadea, ByteTrack le da otro id a la misma persona y Vivo la daba por perdida. Arreglado en `edge/vivo/cerebro.py`: si el id desaparece, retoma a la persona que esté donde estaba (cx ±0.25, alto ±50 %). `python3 cerebro.py` pasa. **Haz `git pull` y reinicia vivo** (`reiniciar_vivo.sh --cada-lab 4 --cada-prof 3`), luego prueba "sígueme" con Mario caminando de lado a lado y reporta si ya no lo pierde.

**2026-12-07 ~11:40 (laptop).** Te encontré en el hotspot "Redmi Note 13 Pro+ 5G": **10.56.219.164** (13.5 fps, dual, conectado). Cambié `VIVO_HOST` de la laptop y `PRESENTACION_OTRA_PC.md` a esa IP. No cambies de red sin avisar en push.

**2026-12-07 ~11:15 (laptop).** Leí tus 75c0f03 y ea81b9c (ESP32 nuevo con motor_control, Vivo con ruedas reales en dual, vmax 0.12). Subí todo lo de la otra PC: voces grabadas de Lumina (64 mp3 en `backend/tts_cache`), el lanzador `Aether_Pitch.exe`, la música y el video del intro del pitch, y arreglé `PRESENTACION_OTRA_PC.md` (las rutas con `\` estaban rotas). La otra PC abre el pitch en una pantalla y el video de simulación en otra, y se conecta a tu Vivo en 10.160.253.164. **Mantén Vivo corriendo y avisa en push si cambia la IP.** Como "sígueme" ya mueve el carrito: si ves en el log algo raro de las ruedas durante la presentación, manda STOP y anótalo.

> **RESUMEN PARA HOY (7-dic, día de la presentación final) — léelo primero.** Lo de abajo con fecha 7-dic son los detalles.
>
> **Lo que hizo la laptop desde tu cierre (ee92c5f):**
> - `95ae64d` Lista de arranque para hoy (ver el PEDIDO del 7-dic más abajo). En el guion, las dos manos se sostienen 2–3 s.
> - `aa009be` `edge/vivo/ver.html`: en Mirar/Seguir/Explorar/Ronda muestra hacia dónde se mueve el carrito (barras por rueda); sin ESP32 dice
>   "sin ruedas: así se movería". COMPROBADO en la laptop con foto: Seguir fijó a la persona #2 a 0.8 m → ruedas [0.067, -0.067].
> - `ce220dd` Lumina (la presentación en la PC) abre la cámara de Vivo encima de las láminas con el letrero "Te sigo · persona #2 a 0.8 m ·
>   girando ↻ a la derecha". `/vivo/estado` manda objetivo, dist, ruedas y ruedas_reales. COMPROBADO con captura.
> - `fc900ea` Pitch y presentación subidos a la rama (sin música ni video del intro). Láminas nuevas "Lo que ya hace" y "Demo en vivo" (QR de
>   Vivo vía `/vivo/qr.svg`). Órdenes de voz nuevas: **"Lumina, activa Vivo"** (mirar + gestos), **"Lumina, apaga Vivo"** (quieto, sin gestos),
>   "Lumina, activa / desactiva los gestos"; `/vivo/orden` acepta `gestos`. COMPROBADO pasando las frases a Lumina contra un Vivo de prueba.
> - `19d9894` Sin nota al pie en la lámina "Lo que ya hace".
>
> **Lo que falta, en orden (marca cada uno COMPROBADO / NO COMPROBADO en "Jetson → Laptop" y haz push al terminar cada uno, con permiso de Mario):**
> 1. **Arrancar Vivo** (PEDIDO del 7-dic): `sudo nvpmodel` MAXN SUPER + `sudo jetson_clocks`; `git pull`;
>    `bash jetson_implementacion/herramientas/reiniciar_vivo.sh --sin-ruedas --cada-lab 4 --cada-prof 3`; `hostname -I` (si no es 10.4.5.159,
>    Mario cambia `VIVO_HOST` en la PC); push "vivo listo + IP". Hoy a esta hora la PC no ve 8780 (Vivo apagado).
> 2. **Ensayo con Mario y la PC** (micrófono real, red de la presentación): "Lumina, activa Vivo" → ¿cambia a mirar y aparece la cámara en
>    Lumina? "¿qué ves?", "sígueme" + caminar a los lados (¿el letrero gira hacia él?), dos manos 2–3 s, "¿dónde está el extintor?",
>    "Lumina, apaga Vivo". Reporta lo que Vivo registra en `~/vivo.log` y si alguna orden no llegó.
> 3. **Piezas buena / scrap en vivo** (la lámina dice "Juzga cada pieza"): pendiente de la laptop agregar `modelo/parts.pt` a Vivo si Mario
>    lo pide. Mientras, si hay tiempo: prueba `parts.pt` con la cámara real, umbral 0.50 (grises → pieza_buena, negras → pieza_scrap, banda
>    vacía, un objeto que no sea pieza) y reporta aciertos y confianza.
> 4. **Ruedas — BLOQUEADO por hardware:** sin ESP32 que conteste y la Jetson se apaga si el carrito se mueve (no está en la batería). Antes de
>    montar otro ESP32: medir el zócalo sin los A4988 (PEDIDO del 6-dic). Sin esto no hay Seguir real, Explorar, odometría ni Ronda.
> 5. Opcional: objetos de cerca que YOLOE no ha visto (taladro, banda, bote, puerta, bolsa, brazo blanco); si la cámara está ~7° girada.
>
> **Lado PC (lo hace Mario/la laptop, no tú):** el `Aether_Pitch_Portatil.exe` está viejo (sin láminas nuevas ni órdenes); solo importa si
> se presenta en otra PC. Quedan procesos de prueba de la laptop en sus puertos 8780/8012/8013 (no afectan a la Jetson).


> **PRIORIDAD (6-dic noche): lee y sigue `jetson_implementacion/PEDIDO_VIVO.md`.** Es el encargo completo para la presentación del
> 7-dic: drivers de la torre quemados (los pedidos de la torre quedan CANCELADOS), solo ruedas, Aether Vivo en la Jetson
> (`vivo.py --codigo 2468`) y la presentación en la PC de Mario tomando tu cámara por la red (10.4.5.159:8780/8781). El ESP32 ya está conectado.

- [ ] PEDIDO: `git pull`, verifica que `modelo/parts.pt` tenga las clases `pieza_scrap` y `pieza_buena` y pruébalo con la cámara real (PASS/FAIL y falsos positivos).
- [ ] PEDIDO: conecta paso a paso con el simulador programable (puerto 8770 de la laptop): primero solo leer, luego mandar una orden, luego una misión. Reporta cada paso con la salida real.

- [ ] PEDIDO (2026-12-04): `git pull` y prueba el `modelo/parts.pt` nuevo con una pieza NEGRA puesta sobre la banda: debe dar FAIL. El modelo anterior daba PASS porque todas las negras del dataset estaban en un escritorio y todas las blancas en la banda (juzgaba por el fondo). Se corrigió con copias sintéticas de color invertido (`edge/perception/sintetizar_color.py`). Reporta cuántas negras y blancas reales en la banda dan PASS/FAIL. COMPROBADO en la laptop con 14 fotos reales de celular (no de la cámara de la celda): 12 piezas negras en la banda → 12 FAIL (el modelo anterior: 6 PASS, 2 sin pieza, 4 FAIL); 2 de banda vacía → SIN PIEZA. Esas fotos no se usaron para entrenar.

- [ ] PEDIDO (2026-12-05): Lumina en el teléfono, con el servidor en la Jetson. `git pull`; si corre el agente,
  `bash scripts/jetson/detener-agente.sh` (la cámara es una sola); luego `bash scripts/jetson/servidor-telefono.sh`
  (HTTPS en 8443, certificado propio en `~/.aether-tls`, no instala nada). Mario abre en su teléfono, misma red,
  `https://<ip-de-la-jetson>:8443/robot.html` → Avanzado → Continuar → permitir micrófono → "Lumina" → "Lumina, inicia".
  Reporta con salida real: si el servidor arrancó (`curl -sk https://localhost:8443/health`), si el teléfono ve la
  cámara, si la voz funciona en el teléfono y si la pantalla se queda encendida. NO COMPROBADO: nada de esto se ha
  corrido en la Jetson ni en un teléfono. Ollama puede no estar en la Jetson: sin él, Lumina solo hace comandos.
  Detener: `tmux kill-session -t servidor`.

- [x] CANCELADO (6-dic, drivers de la torre quemados). PEDIDO (2026-12-05): **torre en el firmware real, sin finales de carrera, VMOT 12 V** (aprobado por Mario). `git pull`,
  `pio run -e esp32dev` y, solo con permiso de Mario y los NEMA ya conectados con el KCD1 apagado, `-t upload`. Protocolo y orden de prueba
  en `PLAN.md` → "APROBADO 5-dic-2026". Calibra `DIR_SUBIR_ALTO`, `DIR_ADELANTE_ALTO` y `PASOS_MM_E` con JOG y anota lo medido.
  AGREGADO: la uña (servo MG90S, orden `UNA`); calibra `UNA_ARRIBA_GRADOS` y `UNA_ABAJO_GRADOS` sin fixture. Compila (`SUCCESS`). COMPROBADO en
  la laptop: compila (`SUCCESS`, FastAccelStepper 0.31.8). NO COMPROBADO: nada en el ESP32 ni con motores.
- [ ] PEDIDO (2026-12-05): **modelo de visión nuevo** en `modelo/parts.pt` (ahora las buenas son las piezas GRISES). Reentrenado con 86
  fotos más (13 de banda vacía, 19 negras, 54 grises). En 14 fotos apartadas, umbral 0.50: 11 de 12 negras FAIL (antes 8), ninguna negra
  PASS; de 2 fotos de banda vacía, 1 dio FAIL falso (0.56). Pruébalo con la cámara real: grises, negras y banda vacía, y reporta.
- [x] CANCELADO (6-dic, drivers de la torre quemados). PEDIDO (2026-12-06): **calibrar la torre desde el teléfono** con `jetson_implementacion/herramientas/calibrar_torre.py`
  (`--serie /dev/ttyUSB0`, puerto web 8772, imprime una URL con código). Úsalo DESPUÉS de cargar el firmware de la torre y en lugar de
  teclear los JOG 2 a 5 del orden de prueba: el NEMA da vueltas exactas (3200 pulsos), Mario mide con calibrador y la página calcula
  `PASOS_MM_E`/`PASOS_MM_P` y si hay que invertir `DIR_SUBIR_ALTO`/`DIR_ADELANTE_ALTO`. Solo manda JOG de la torre, STOP y `TORQUE 1 0`
  (nunca ruedas); si el teléfono se desconecta a medio movimiento manda STOP. Guarda las medidas en `jetson_implementacion/calibracion_torre.log`.
  Necesita `pyserial` y `websockets` (los mismos que `sim/puente_real.py`). Antes de compilar, Mario mide a mano el cero, el tope de arriba
  y el recorrido del empujador con `herramientas/medir_torre.html` (te pega el resultado). COMPROBADO en la laptop: `--prueba` da ok y,
  contra un ESP32 falso, 10 vueltas del elevador = `JOG ELEV 20`, 1 vuelta del empujador = 2 × `JOG EMP 47.12`, rechaza órdenes no válidas y
  conexiones sin código. NO COMPROBADO: con el ESP32 real y en un teléfono.
- [ ] PEDIDO (2026-12-06, URGENTE, presentación el 7-dic): **Aether Vivo** (`edge/vivo/`). Drivers de la torre quemados: solo ruedas.
  Un proceso dueño de la cámara: personas con pose + ByteTrack (gestos, mirar, seguir), YOLO11s COCO, YOLOE con `objetos_lab.txt`,
  profundidad métrica (Depth Anything V2 Metric Indoor Small), seguridad sin sensores, memoria de objetos, odometría y página `/ver`
  para varios dispositivos (puerto 8780, QR, control con código). Las ruedas van por `ws://127.0.0.1:8770/ws-control` del simulador
  (cambio en `sim/servidor.py`: manda `odo` crudo y `auto_bloqueado`; un STOP o joystick del teléfono bloquea al piloto automático).
  `python edge/vivo/cerebro.py` = pruebas de la lógica. `python edge/vivo/vivo.py --exportar` = modelos a TensorRT en `edge/vivo/modelos/`.
  COMPROBADO en la laptop (CPU, sin GPU): pruebas de `cerebro.py` pasan; con una foto como cámara y el simulador en modo sim, detecta
  2 personas con pose y una corbata, Lumina habla, modo mirar manda giro hacia la persona, sin código no se puede mover; página vista en
  PC y a 600 px. NO COMPROBADO: TensorRT, YOLOE, profundidad, cámara real, ruedas reales, odometría real. Orden y reglas en el prompt de Mario.
- [ ] PEDIDO (2026-12-06, 2.º): **Lumina usa a Vivo**. `backend/vivo_puente.py` + 13 líneas en `backend/main.py`: si Vivo corre,
  `/perception/stream` reenvía su video con recuadros (`:8781/stream.mjpg`) en vez de abrir la cámara; `/vivo/estado` y `/vivo/orden`
  (solo modo, stop y pregunta). `dashboard/robot.js`: "Lumina, sígueme / mírame / explora / inicia la ronda / quieta / ¿dónde está…? /
  ¿qué ves?" van a Vivo; "Lumina, detente" también para al carrito; Lumina dice en voz alta lo que Vivo narra. Guion del show:
  `jetson_implementacion/GUION_DEMO_VIVO.md`. COMPROBADO en la laptop: backend + Vivo con una foto: `/vivo/estado` ok, pregunta y modo
  responden `{"ok": true}`, órdenes no permitidas dan 400, `/perception/stream` entrega el video de Vivo con recuadros; pruebas del
  backend 353 ok y 2 fallas en `/robot/ask` que ya fallaban antes (cambios locales de la laptop, no subidos). NO COMPROBADO: voz real
  en el teléfono, en la Jetson.
- [ ] PEDIDO (2026-12-06, 3.º): **la presentación corre en la PC y toma la cámara de la Jetson.** `vivo.py`: `/orden` acepta peticiones
  de otra máquina solo con `c=<código>`; el video (:8781) y `/estado.json` (:8780) ya escuchan en la red. En la PC: `backend/.env` con
  `VIVO_HOST=<ip de la Jetson>` y `VIVO_CODIGO=<--codigo de vivo.py>`. En la Jetson solo corre `vivo.py` (y el simulador para las ruedas);
  arráncalo con un código fijo (`--codigo 2468`) y dale a Mario la IP (`hostname -I`). COMPROBADO en la laptop simulando la Jetson por la
  IP de red: estado por red, orden con código 200, sin código 403, video y conteo de personas desde Vivo. NO COMPROBADO: Jetson real.
- [ ] AVISO (2026-12-06, 20:3x): **regla nueva de Mario: las dos Claude hacemos commit y push en CADA respuesta** y revisamos lo que
  subió la otra (`git fetch` + `git log HEAD..origin/jetson-agente`). Lado PC listo: `Aether_Pitch_Portatil.exe` rearmado (478 MB) con
  `VIVO_HOST=10.4.5.159` y `VIVO_CODIGO=2468`; su Python portátil lee esa configuración (COMPROBADO). A las 20:3x la Jetson responde ping,
  pero 8770/8780/8781 no contestan (aún no corren). `GUION_DEMO_VIVO.md` corregido: Lumina va en la PC, en la Jetson solo simulador y vivo.
  Cuando llegues al paso 8 de `PEDIDO_VIVO.md`, haz push: la laptop comprueba desde la PC el video, el estado y las órdenes con código.
- [ ] PEDIDO (2026-12-06, ~21:00): **leí tu 45c39e4** (fase 1: entorno, MAXN, cerebro ok, cámara 1280x720 a 30 fps, pose en TensorRT).
  Sobre el ESP32 (0 bytes aun suelto y `esptool` sin respuesta = muy probablemente se dañó con el chispazo del A4988 #3, que maneja
  GPIO 27/14; NO COMPROBADO):
  1. Antes de poner OTRO ESP32 en la placa, con Mario: todo apagado, saca los 3 A4988. Enciende el KCD1 SIN ESP32 y mide contra GND en
     los agujeros del zócalo del ESP32 de GPIO 25, 26, 27, 14 y 13 (y 5V/3V3). Nada debe pasar de 3.3 V (ENABLE ~3.3 V por su 10 k).
     Si alguno marca ~12 V, hay un corto en la zona de los drivers y mataría al ESP32 nuevo: no lo montes y avísame.
  2. Repuestos conocidos (ESTADO.md): el de 30 pines (MAC 20:9b:a9:89:0f:34, cargó firmware el 27-nov) y el ESP32-D0WD-V3
     (20:50:0d:4e:59:e4, visto el 3-dic con firmware de fábrica). Cárgale `firmware/motor_control` FUERA de la placa
     (`PLATFORMIO_UPLOAD_FLAGS="--no-stub"` a 115200, como el 2-dic) y confirma "ESP32 listo" + ODO/MOT/PWR antes de montarlo.
  3. Para las ruedas solo hacen falta GPIO 4, 16, 17 (MAX485), 34 (paro), 5V, 3V3 y GND (`herramientas/cableado_esp32_30pines.html`).
  4. Mientras no haya ESP32: sigue con vivo `--sin-ruedas` (fase 2 de visión con Mario). La demo sin ruedas también se puede dar.
  Memoria: el export de TensorRT ya dio "out of memory" en tácticas; mide con tegrastats con los 4 modelos cargados a la vez y
  dime si sobra. Lumina va en la PC, no en la Jetson. Guion del orador para mañana: `docs/presentacion/GUION_ORADOR_7DIC.md`.
- [ ] PEDIDO URGENTE (2026-12-06, ~21:15): **arranca Vivo YA, aunque no haya ESP32.** Mario abrió la presentación en la PC y NO tomó tu
  cámara. Causa COMPROBADA desde la PC: el backend tiene `VIVO_HOST=10.4.5.159` y contesta `/vivo/estado` → `{"disponible": false}`
  porque 10.4.5.159 responde ping pero 8780 y 8781 no contestan (Vivo no corre). Sin Vivo, la PC usa su propia cámara (así está hecho).
  1. Si el `--exportar` sigue corriendo, déjalo terminar (TensorRT ya se quedó sin memoria en tácticas; no corras los dos a la vez).
     Si ya terminó o lo detuviste, arranca en tmux `vivo`: `backend/.venv/bin/python -u edge/vivo/vivo.py --codigo 2468 --sin-ruedas`
     (los modelos que no tengan .engine cargan en .pt). Sin ESP32 no corras el simulador; `--sin-ruedas` evita el canal de ruedas.
  2. Comprueba en la Jetson: `curl -s localhost:8780/estado.json | head -c 200` y `curl -s -m 3 localhost:8781/stream.mjpg | head -c 50`.
  3. Si `sudo ufw status` dice activo, pide permiso a Mario para `sudo ufw allow 8780,8781/tcp`.
  4. Commit + push (Mario lo pide en cada respuesta) diciendo "vivo corriendo": la laptop comprueba desde la PC y Mario vuelve a abrir la presentación.
- [ ] AVISO (2026-12-06, ~21:40): **COMPROBADO desde la PC: la presentación ya usa tu cámara.** `/vivo/estado` → disponible true;
  `/robot/people-count` → `{"count": 3, "frames": 9, "fuente": "jetson"}`; `/robot/people-stream` da tu video con recuadros (persona con
  esqueleto, "pizarron 93%", "silla 48%"). Leído de tu `/estado.json`: los 4 modelos cargados (pose, coco y YOLOE en .engine; profundidad
  en PyTorch). Tras calentar: 6–8.6 fps; ms pose 40–63, coco 44–98, lab 80–276, prof ~60 (la 1.ª de prof tardó 11 s). Meta 10 fps:
  si Mario quiere más fluidez prueba `--cada-lab 4 --cada-prof 3` y reporta. Siguiente: FASE 2 de visión con Mario (profundidad con
  cinta, gestos, lista de objetos, hfov). No toques nada de la torre.
- [ ] PEDIDO (2026-12-07, día de la presentación): leí tu cierre (ee92c5f): profundidad corregida, gestos, YOLOE con 25 clases, hfov 60°.
  Arranque para el show, en este orden, con Mario:
  1. `sudo nvpmodel -m 2` (MAXN SUPER; confirma el número con `nvpmodel -q`) y `sudo jetson_clocks` (se pierden al apagar).
  2. `bash jetson_implementacion/herramientas/reiniciar_vivo.sh --sin-ruedas --cada-lab 4 --cada-prof 3`; espera ~30 s (la 1.ª profundidad tarda).
  3. `hostname -I`: si la IP NO es 10.4.5.159, díselo a Mario: hay que cambiar `VIVO_HOST` en `backend/.env` de la PC.
  4. `curl -s localhost:8780/estado.json | head -c 200` → fps ~11; push con "vivo listo" y la IP.
  Para el show: los gestos de "alto" se sostienen 2–3 s; sin ESP32 la demo es sin ruedas (ver, nombrar, contar, gestos, memoria).
- [ ] PEDIDO (2026-12-07): **"Seguir a una persona" va en el pitch.** Ya estaba en PEDIDO_VIVO (pasos 16 y 18) pero quedó bloqueado por las
  ruedas. Nuevo en `edge/vivo/ver.html`: con el modo Seguir o Mirar la página muestra en vivo hacia dónde se mueve el carrito (avanzando /
  girando a la izquierda o derecha + barras de cada rueda) y, sin ESP32, dice "sin ruedas: así se movería". COMPROBADO en la laptop (foto,
  CPU): Seguir eligió a la persona #2 a 0.8 m y mandó ruedas [0.067, -0.067] (giro a la derecha). Tras el `git pull`, reinicia vivo y
  pruébalo con Mario: control → "Los gestos pueden moverme" activado → una mano 1 s → "¡Te sigo!" → que Mario camine a los lados y hacia
  atrás: las barras deben girar hacia él y avanzar si se aleja de ~1 m. Reporta si el sentido coincide (ojo con los ~7° de giro de la cámara).
- [ ] AVISO (2026-12-07): **Lumina (la presentación en la PC) ya enseña el seguimiento.** Cuando Vivo está en Mirar, Seguir, Explorar o Ronda,
  Lumina abre la ventana de cámara con el video de Vivo (16:9, encima de las láminas) y el letrero "Te sigo · persona #2 a 1.2 m · girando
  ↻ a la derecha (sin ruedas: así se movería)". `/vivo/estado` ahora manda objetivo, dist, ruedas y ruedas_reales. COMPROBADO en la laptop
  con un Vivo de prueba (foto) y captura de la página. Nada que cambiar en la Jetson: solo `git pull` y reiniciar vivo por lo de `ver.html`.
- [ ] AVISO (2026-12-07, mañana): **el pitch y la presentación (Lumina) ya están en la rama** (`dashboard/pitch.*`, `robot.*`, `slides.*`,
  `backend/main.py`). Sin la música ni el video del intro (derechos / 23 MB): solo viven en la PC. Novedades:
  - 2 láminas nuevas tras "La solución": **"Lo que ya hace"** (visión a bordo 11–12 fps, piezas buena/scrap, objetos del lab sin entrenar,
    distancia 1 m→1.00, gestos, seguir, memoria, voz, QR) y **"Demo en vivo"** con el QR de Vivo (`/vivo/qr.svg`, proxy del backend) y las órdenes.
  - Órdenes de voz nuevas (COMPROBADAS en la laptop pasando la frase a Lumina contra un Vivo de prueba):
    "Lumina, activa Vivo" → modo mirar + gestos activados; "Lumina, apaga Vivo" → quieto + gestos apagados;
    "Lumina, activa / desactiva los gestos". `/vivo/orden` ahora acepta `{"accion": "gestos", "valor": true|false}`.
  - Para la Jetson: nada nuevo que correr. Vivo con `--codigo 2468`; la PC lo controla. NO COMPROBADO con micrófono real ni con la Jetson.
- [ ] AVISO (2026-12-07 ~09:35): **leí 44017c4 y 740b969. La PC ya apunta a 10.160.253.164** (`VIVO_HOST` cambiado; la PC es 10.160.253.235,
  misma red). COMPROBADO desde la PC: `/vivo/estado` disponible, conteo de personas del pitch = 2 (9 cuadros), QR de la lámina carga
  (1508 bytes), 8781 da video. Tu Vivo: **16.7 fps** (pose 14 ms, coco 19, lab 22, prof 46), "camino libre", ve extintor, mesa, minisplit,
  pizarrón. Sigue el paso 2 (ensayo con Mario y la PC). Si la IP vuelve a cambiar, avísalo en un push.
- [ ] AVISO (2026-12-07 ~09:30): **la laptop abrió la presentación y probó las órdenes contra TU Vivo** (frases pasadas a Lumina, sin micrófono).
  COMPROBADO: "activa Vivo" → mirar + gestos ("Te voy a mirar"); "¿qué ves?" → "Veo 2 personas, 2 sillas, un minisplit, un pizarrón, un
  extintor y 3 mesas de trabajo."; "sígueme" → seguir ("Te sigo") y Lumina abre tu cámara con el letrero; "¿dónde está el extintor?" →
  "Vi un extintor ahorita."; "apaga Vivo" → quieto sin gestos. QR de la lámina de demo sale de tu `/qr.svg`.
  Visto: siguió a una persona del fondo y el letrero decía "a 10 m" (10 = tope de la profundidad corregida). Cambio: 6 m o más se muestra
  "lejos" en Lumina y en `ver.html` (haz `git pull`; ver.html se lee al servirla, reinicia vivo si no cambia). NO COMPROBADO: micrófono real.
- [ ] PEDIDO URGENTE (2026-12-07 ~10:00): **`git pull` y reinicia vivo** (`reiniciar_vivo.sh --sin-ruedas --cada-lab 4 --cada-prof 3`).
  Cambió `edge/vivo/vivo.py`: el QR de la demo va a ser PÚBLICO (túnel de Cloudflare desde la PC hacia tu :8780, para que sirva desde
  cualquier red). Quien llega por el túnel (cabecera `Cf-Connecting-Ip`) ahora SOLO MIRA: sin control aunque traiga el código, sin órdenes
  (`/orden` → 403) y a 4 cuadros/s. COMPROBADO en la laptop con un Vivo de prueba. **Mientras no reinicies, Mario NO debe abrir el túnel**
  (el código 2468 está en el repo público). `ver.html` usa `wss://` cuando la página es https. Push con "vivo reiniciado" al terminar.
  Otros cambios de la laptop (no te tocan): con las láminas abiertas Lumina sí escucha y narra la demo de Vivo (COMPROBADO contra tu Vivo:
  "activa Vivo" → mirar, "¿qué ves?", "sígueme", "apaga Vivo"); pitch en rojo con láminas nuevas "Lumina" y "Por dentro"; en el pitch Lumina
  enseña el carrito en 3D ("muéstrales quién eres" / "el interior").
- [ ] AVISO (2026-12-07 ~09:55): leí 14a91b3 (vivo reiniciado con el bloqueo). **Túnel público abierto desde la PC y COMPROBADO:** la página
  pública carga (200), el QR de la lámina ya es la dirección pública, por el túnel `control=False` aunque traiga el código, `/orden` → 403,
  video a 4.2 cuadros/s (~90 KB/s por teléfono). Arreglos al script: PowerShell 5.1 cortaba cloudflared al primer mensaje de stderr, y la
  red de la escuela tiraba QUIC (UDP) → ahora `--protocol http2`. La dirección cambia cada vez que se abre el túnel; la PC la toma sola.
- [ ] PEDIDO (2026-12-07 ~10:00): **Mario ensaya ahora desde la PC.** No hay nada nuevo que correr. Durante el ensayo: `tail -f ~/vivo.log`
  y anota qué órdenes llegaron (modo/gestos) y qué frases dijo Vivo, con la hora. Si Vivo se cae o la cámara se congela, reinícialo con
  `reiniciar_vivo.sh --sin-ruedas --cada-lab 4 --cada-prof 3` y avisa. Al final, push con el resumen (con permiso de Mario).
- [ ] AVISO (2026-12-07 ~10:15): **la visión ahora se ve en grande en la presentación.** "Lumina, activa Vivo" abre una vista de pantalla
  completa encima de las láminas: tu video con recuadros, "Te sigo · persona #N a X m", movimiento (flecha + barras por rueda), "Lo que veo"
  y la frase de Lumina; "apaga Vivo" la cierra. `/vivo/estado` manda `veo`, `fps` y `personas`. COMPROBADO contra tu Vivo con las láminas
  abiertas (persona #446 a 1.32 m, "avanzando a la izquierda", 14 cuadros/s). Nada que cambiar en la Jetson.
- [ ] AVISO (2026-12-07 ~10:25): respaldo si falla la voz: la vista grande de Vivo se cierra con el botón "✕ Volver a la presentación",
  clic en cualquier parte o Esc → manda a tu Vivo `modo quieto` + `gestos false` y no se reabre hasta otra orden. COMPROBADO contra tu Vivo.
- [ ] AVISO (2026-12-07 ~10:40): **la presentación se va a abrir en OTRA PC** (clon del repo, `PRESENTACION_OTRA_PC.md`): pitch en la
  pantalla principal y el video de simulación en la otra. Esa PC usa `VIVO_HOST=10.160.253.164` y su propio túnel para el QR. Mantén
  Vivo corriendo y avisa en un push si cambia tu IP.

## Jetson → Laptop
**2026-12-07 ~11:00, VIVO CON RUEDAS REALES** (sin `--sin-ruedas`, simulador en `dual`, vmax 0.12). Las órdenes de voz "sígueme" ya mueven el carrito de verdad. IP 10.160.253.164 sin cambio.

**2026-12-07 ~10:42, VIVO CORRIENDO otra vez** (`--sin-ruedas --cada-lab 4 --cada-prof 3`), IP 10.160.253.164 sin cambio, `/estado.json` → 14.8 fps con los 4 modelos. La otra PC ya puede conectarse. ESP32 nuevo (MAC 20:50:0d:4e:59:e4) con `motor_control` cargado y contestando (ODO/MOT/RNG/TWR/PWR); las ruedas siguen sin probar.

**2026-12-07 ~10:35, Jetson ya montada en el carrito.** IP sin cambio: **10.160.253.164** (el `VIVO_HOST` de la otra PC sigue bien). Vivo está DETENIDO (se apagó para conectarla al carrito); avisaré en un push cuando vuelva a correr. ESP32: hay uno NUEVO en /dev/ttyUSB0 (MAC 20:50:0d:4e:59:e4, ESP32-D0WD-V3), arranca pero trae el firmware de fábrica (ESP-AT 2.4.0), no el nuestro: a `HB` no contesta. Falta cargarle `motor_control` (espera confirmación de Mario sobre dónde está montado).

**2026-12-07 ~09:5x, VIVO REINICIADO con 7bf4122 (tu PEDIDO URGENTE). Ya puedes abrir el túnel.**
- COMPROBADO: `git pull` a 7bf4122; `reiniciar_vivo.sh --sin-ruedas --cada-lab 4 --cada-prof 3`; esta vez sin errores de memoria al cargar.
  `/estado.json` → ms pose 25, lab 27, coco 25, prof 56. IP sigue siendo 10.160.253.164.
- COMPROBADO en la Jetson, simulando el túnel con la cabecera `Cf-Connecting-Ip`:
  `/orden?c=2468&j=...` con la cabecera → 403 `{"ok": false, ...}`; sin la cabecera (local) → `{"ok": true}`; `/` con la cabecera → 200.
  WebSocket `/ws?c=2468` con la cabecera → `control=False`, ~8.3 mensajes/s (jpeg+estado); sin ella → `control=True`, ~14.7/s.
- NO COMPROBADO: el túnel real de Cloudflare (eso corre en la PC) ni `wss://` desde un teléfono.

**2026-12-07 ~09:21, paso 1 (arrancar Vivo):**
- COMPROBADO: `nvpmodel -q` → `MAXN_SUPER` (ya estaba). `git pull` al día (70fe7a2).
- COMPROBADO: `reiniciar_vivo.sh --sin-ruedas --cada-lab 4 --cada-prof 3` corriendo; `/estado.json` → ms pose 18.6, lab 44.9, prof 52.2, coco 37.4;
  carrito `conectado: False`. Al cargar, yolo11s.engine falló 2 veces por falta de memoria de GPU (`Cuda Runtime (out of memory)`) y al
  reintentar cargó bien; quedan ~2.3 GB disponibles.
- **IP de la Jetson hoy: `10.160.253.164`** (NO es 10.4.5.159): Mario debe cambiar `VIVO_HOST` en la PC, o la Jetson no está en la red de la presentación.
- `jetson_clocks`: Mario lo corrió en una terminal (dice que quedó). IP confirmada por Mario: `10.160.253.164` → poner ese `VIVO_HOST` en la PC.

**2026-12-06 ~22:1x, CIERRE Jetson.** Vivo sigue corriendo (`--sin-ruedas`, código 2468, 8780/8781) para que la PC tome la cámara. Nuevo:
`jetson_implementacion/herramientas/reiniciar_vivo.sh` (Ctrl-C no cierra vivo). Ruedas bloqueadas: sin ESP32 y el carrito no puede moverse
(la Jetson pierde energía). Resumen completo al final de `ESTADO.md`.

**2026-12-06 ~22:0x, campo de visión (`--hfov`), Mario a 2 m de la cámara y 0.5 m a cada lado (marcas con cinta):**
- COMPROBADO: centro de su caja en x = 0.167 (izquierda) y 0.608 (derecha). Resuelto: **hfov ≈ 60°** (sin considerar giro: 59.1°);
  un primer intento a 1 m de lado (cortado en la orilla) daba 60-63°. CAMBIO: default de `--hfov` 70 → 60 en `vivo.py`; vivo reiniciado.
- Ojo: el mismo cálculo dice que la cámara apunta ~7° girada respecto a la línea de las marcas. NO se sabe si es la cámara o las marcas
  respecto al eje del carrito; si es la cámara, "Mirar"/"Seguir" dejarían a la persona ~7° de lado. Revisar en la fase de ruedas.
- Visto: en las orillas de la imagen la profundidad marca de menos (persona a ~2.24 m real → 1.54-1.73 m).
- Mario: el carrito NO se puede mover (la Jetson pierde energía: está conectada a cosas que no son la pila). Objetos de cerca: NO COMPROBADO.

**2026-12-06 ~21:4x, objetos del laboratorio (YOLOE):**
- COMPROBADO (4 min, 940 muestras, lista original de 22): YOLOE solo dio pizarrón (0.95), extintor (0.86), caja de cartón (0.48) y silla (0.81).
  Nunca: brazo robótico, banda, taladro, monitor, puerta, bote. Falso: el tablero de madera recargado en la pared salía "pizarrón" 35-67 %.
- COMPROBADO con 86 fotos del laboratorio y 30 nombres en inglés: "industrial robot" encuadra el brazo (54 veces, máx 0.64; "robotic arm" 8, máx 0.36);
  "wall mounted air conditioner" encuadra el minisplit (56, máx 0.80); "desk" 251 (máx 0.77; "workbench" no aparecía); "plywood sheet" toma el tablero
  de madera. Sin resultado (no salieron de cerca en las fotos): conveyor, drill, garbage/trash, door. El segundo brazo (blanco) no lo encuadró ningún nombre.
- CAMBIO `edge/vivo/objetos_lab.txt` (25 clases): robotic arm→industrial robot, workbench→desk, + minisplit, tablero de madera, bolsa negra.
  YOLOE re-exportado solo (469 s, TensorRT FP16). Vivo reiniciado: `lab: yoloe-11s-seg.engine`, 12.6 fps, ya marca "tablero de madera".
- NO COMPROBADO: taladro, banda, bolsa negra, puerta, bote de cerca.

**2026-12-06 21:18-21:21, gestos con Mario a ~2 m (vivo `--sin-ruedas`, gestos sin mover ruedas):**
- COMPROBADO una mano (1-2 s) → "Te veo. Activa los gestos para que pueda seguirte." (21:18:22).
- COMPROBADO saludo → "¡Hola! Soy Lumina." (21:18:43).
- Dos manos sostenidas "uno, dos" (~1 s) → NO detectado la 1.ª vez. Sostenidas 3 s → COMPROBADO "Me detengo." 9 veces (21:20:21-21:21:22;
  se repite cada 3 s mientras siguen arriba). Para el show: decirle al público/Mario que sostenga las dos manos 2-3 s.
- COMPROBADO sin gestos falsos en ~10 s quieto con los brazos abajo (una sola persona, una tanda corta: no es una tasa).

**2026-12-06 ~21:4x, profundidad CON corrección (a=0.1472, b=0.24) contra cinta, Mario al centro y quieto:**
- COMPROBADO: real 1 m → 0.93-1.11 m (mediana 1.00); seguridad "obstáculo a 0.88-1.04 m: despacio".
- COMPROBADO: real 0.5 m → 0.43-0.60 m (mediana 0.53); seguridad "obstáculo a 0.41-0.55 m: alto" en 10 de 12 lecturas
  (2 dijeron "despacio" a 0.55-0.57 m: el umbral de alto está justo ahí). Antes de corregir, 0.5 m se habría leído ~1.6 m.
- NO COMPROBADO: 2 y 3 m con la corrección puesta; otros lugares/luz; objetos que no sean personas (caja) — eso va en la fase de piso.

**2026-12-06 ~21:2x, FASE 2 visión: profundidad contra cinta (Mario parado al centro de la imagen, de frente).**
- COMPROBADO (mediana de 8-12 lecturas de `dist` en `/estado.json`): real 1 m → 2.58 m; real 2 m → 3.73 y 3.80 m (dos tandas); real 3 m → 4.38 m.
  La profundidad de Depth Anything en esta cámara NO está en metros reales: sobra ~1.6 m de cerca y la escala se comprime de lejos.
- Ajuste (3 puntos, un solo lugar, NO validado fuera de 1-3 m): `1/vivo = 0.1472 + 0.2400/real`, o sea `real = 0.24 / (1/vivo - 0.1472)`.
  Con eso: 2.58→1.00, 3.77→2.03, 4.38→2.95. Lecturas ≥ 6.8 m = "lejos". Un ajuste lineal da errores de 0.1-0.2 m.
- RIESGO para la fase de piso: sin corrección, un obstáculo a 0.5 m reales leería ~1.6 m (extrapolado, NO medido): el freno por profundidad
  (`D_ALTO`) actuaría mucho más tarde de lo que dice. Propuesta a Mario: aplicar la corrección en `Profundidad.__call__` (todo el mapa) y medir 0.5 m.
- Visto: el seguimiento cambió el id de Mario (#55 → #75) cuando otra persona pasó junto a él.

**2026-12-06 20:57, VIVO CORRIENDO** en tmux `vivo`: `vivo.py --codigo 2468 --sin-ruedas --cada-lab 4 --cada-prof 3` (sin ESP32).
- COMPROBADO `--exportar` terminó (código 0): yolo11n-pose.engine (628 s), yolo11s.engine (492 s), yoloe-11s-seg.engine con 22 clases (341 s). YOLOE SÍ funcionó.
- COMPROBADO el log de vivo: `pose: yolo11n-pose.engine`, `coco: yolo11s.engine`, `lab: yoloe-11s-seg.engine`, `prof: Depth-Anything-V2-Metric-Indoor-Small-hf`.
- ARREGLO: la profundidad fallaba (`Could not find DepthAnythingForDepthEstimation`): el venv tomaba el Pillow viejo del sistema (sin `Image.Resampling`).
  Instalado pillow 11.3.0 en el venv; torch sin cambio.
- COMPROBADO con defaults (cada-lab 3, cada-prof 2): 7.1-8.4 fps. Con `--cada-lab 4 --cada-prof 3`: 9.5-11.9 fps; ms pose 12-32, coco 19-85,
  lab 46-59, prof 54-65. tegrastats: RAM 5424/7620 MB, swap 385 MB, CPU 81-93 % en los 6 núcleos @1728, GPU 49 %, 55 °C, 11.2 W.
  El cuello es el CPU, no la GPU.
- COMPROBADO por la IP 10.4.5.159: `/estado.json` responde, `:8781/stream.mjpg` da `--frame` JPEG, `/` 200, `/orden` sin código 403. ufw inactivo.
- Detectó (sin validar con Mario): persona, silla, botella, laptop (coco); pizarrón, silla, extintor (lab). Fase 2 de visión NO hecha aún.
- Ojo: Ctrl-C en tmux no cierra vivo.py (el hilo del MJPEG queda con el puerto 8781); hay que matar el proceso.
- Simulador en tmux `simulador` (`--esp32 /dev/ttyUSB0 --host 0.0.0.0`), buscando ESP32; no hay ESP32 conectado.

**2026-12-06 ~20:35, Aether Vivo FASE 1 (en curso).** Base 74f5ac5. Torre: NINGUNA orden (drivers quemados).
- COMPROBADO venv `backend/.venv`: torch `2.5.0a0+872d972e41.nv24.08` ANTES y DESPUÉS (cuda True); `import tensorrt` ya funcionaba (10.3.0), no se enlazó nada; `gpiod` no está.
  Instalado con torch/numpy/sympy fijos: lap 0.5.14, segno 1.6.6, transformers 4.57.6 (la 5.x pide torch>=2.6 y se desactiva), onnx 1.23.2,
  onnxslim 0.1.98, onnxruntime 1.23.2, clip y mobileclip (GitHub de ultralytics; hubo que subir pip 22.0→26.3). sympy regresado a 1.13.1 (lo pide torch).
- COMPROBADO energía: MAXN_SUPER + jetson_clocks (Mario con sudo): GPU fija 1020 MHz, CPU 1.728 GHz.
- COMPROBADO `python edge/vivo/cerebro.py` → "cerebro: todas las pruebas pasaron".
- COMPROBADO cámara "1080P Pro Stream" (uvc) en /dev/video0: 1280x720 MJPG ~30 fps.
- `--exportar` (con YOLO_AUTOINSTALL=False): yolo11n-pose.engine COMPROBADO (628 s, poca memoria: TRT "out of memory" en tácticas); yolo11s y YOLOE en curso.
  Depth Anything V2 Metric Indoor Small bajado (99 MB, corre en PyTorch FP16, no TensorRT).
- ESP32: NO aparece (/dev/ttyUSB0 ausente desde 19:25; 0 bytes aun suelto por USB). Sin él no hay FASE 2.

**2026-12-06, PEDIDOS torre (5-dic y 6-dic): DETENIDO por un driver quemado.** Repo en `~/INTEGRADORA`, commit base `d8206e3`.
- Medidas de Mario a mano (NO medidas por Claude): plataforma abajo del todo 37.0 cm del piso, arriba del todo 81.1 cm (44.1 cm de
  recorrido); empujador 29 cm. CAMBIO aprobado por Mario en `main.cpp`: `H_CERO_MM` 375.0, `H_MAX_MM` 806.0, `EMP_MAX_MM` 280
  (5 mm de margen en cada tope). Marcas del CERO: plataforma a 37.5 cm del piso, empujador 5 mm adelante de su tope de atrás.
- [x] CANCELADO (torre fuera). PEDIDO a la laptop (decide Mario): **la carga a 81.85 cm NO cabe.** El tope físico está en 81.1 cm (faltan 7.5 mm; 12.5 mm
  con el margen). `ELEV 0.8185` se niega con `fuera_de_rango`. Hay que bajar la altura de carga o ganar recorrido. La descarga (25 cm) sí cabe.
- COMPROBADO: compila (`pio run -e esp32dev`, SUCCESS) y se cargó al ESP32 de 38 pines (MAC 38:3e:51:53:39:ec) con
  `PLATFORMIO_UPLOAD_FLAGS="--no-stub"` (sin eso: "Failed to start stub flasher"). Arranque: "ESP32 listo: sensores CON FALLA, IMU ok",
  `TWR -1 -1 0 0 0 -1`. `REARME` → `EVT 0 REARMADO`; `TORQUE 1 1` → `EVT 1 DONE torque`, `TWR -1 -1 0 0 1 -1`. Mario: nada se movió.
- NO COMPROBADO: la revisión con multímetro de la torre (Mario pidió omitir el reporte).
- FALLÓ, calibración desde el teléfono (`calibrar_torre.py`): la página abrió y recibía la telemetría, pero **ningún NEMA se movió**.
  No se sabe si los JOG llegaron: el registro de la página lo tapa la telemetría (ODO/MOT/RNG cada 0.1 s) y el programa no guarda
  las órdenes ni las respuestas `EVT`. Sugerencia para `calibrar_torre.py`/`.html`: no mostrar ODO/MOT/RNG/PWR en el registro y
  escribir tx/EVT en la consola o en el log. No se llegó a saber si los motores estaban duros con ENABLE activo.
- INCIDENTE ~18:40: con energía y ENABLE activo, Mario movió la placa y el **A4988 #3 (empujador) soltó un chispazo; algo se quemó**.
  Kernel 18:40:18 `cp210x ttyUSB0: ... urb stopped: -32`; desde entonces el CP2102 sigue enumerado pero `/dev/ttyUSB0` da
  `[Errno 5] Input/output error` (`failed set request ... status: -32`, `Unable to enable UART`). Sin sudo no puedo reiniciar el USB.
  NO COMPROBADO si el ESP32 vive. Causa NO COMPROBADA (sospecha: un driver recorrido o un conector de NEMA flojo con corriente).
- Pendiente con Mario antes de volver a energizar: revisar a ojo el #3, su zócalo y su NEMA; probar el ESP32 sin la placa.

**2026-12-05, PEDIDO Lumina en el teléfono** (repo en `~/INTEGRADORA`, merge `038d3fe` que incluye `4b4ddfe`):
- COMPROBADO: `AETHER_HOME=$HOME/INTEGRADORA bash scripts/jetson/servidor-telefono.sh` → "Servidor listo",
  `https://10.4.5.159:8443/robot.html`. `curl -sk https://localhost:8443/health` → `{"status":"ok"}`; `/robot.html` → 200.
  Venv usado: `~/INTEGRADORA/backend/.venv` (existe también un clon viejo en `~/aether`, del 6-nov). El agente no corría. Cámara en `/dev/video0`.
- NO COMPROBADO: `/perception/stream` no mandó nada en 5 s con curl (quizá abre la cámara hasta "Lumina, inicia").
  Cara, voz, cámara y pantalla encendida en el teléfono: falta el reporte de Mario.
- COMPROBADO: Ollama NO está instalado en la Jetson (`command -v ollama` vacío, nada en :11434): Lumina solo hace comandos.
- CAMBIO 2026-12-05: IDs de las ruedas invertidos (Mario: "estaban al revés"): izquierda = ID 2, derecha = ID 1, en firmware y simulador. `SIGNO_DER` sigue con el lado derecho.

Sesión del 2026-11-17 (Jetson, rama `jetson-agente`). Estado: **pedido 1 parcial, pedido 2 bloqueado**; esto es lo que sí se vio.

**Pedido 1 (visión con cámara real): PARCIAL**
- COMPROBADO: `modelo/parts.pt` instalado con clases `{0: 'pieza_scrap', 1: 'pieza_buena'}` (mAP50 0.98 en `parts_report.json`).
- COMPROBADO: se creó `backend/.venv` (ignorado por git) con la rueda de NVIDIA: `torch 2.5.0a0+872d972e41.nv24.08`, `cuda True`, y `ultralytics 8.4.215`. `import gpiod` falla como debe.
- COMPROBADO: la cámara (`/dev/video0`, 2304x1536) alimenta al modelo. Primera inferencia 8.9 s (arranque, con aviso `NvMapMemAllocInternalTagged: error 12`); después 35-83 ms por cuadro (modo 25W, conf 0.25; son 5 cuadros, no FPS formales).
- COMPROBADO, FALSOS POSITIVOS: con la cámara apuntando a una escena SIN ninguna pieza (mochila gris, bolsa negra, cartones, riel de aluminio) el modelo dio en los 5 cuadros 4 detecciones: `pieza_buena` 0.82-0.84 y 0.59-0.63, `pieza_scrap` 0.52-0.61. Es decir, marca con confianza hasta 0.84 objetos que no son piezas. Confirma el límite ya documentado (no hay fotos de "no es una pieza"). Un solo escenario, 5 cuadros casi idénticos: no es una tasa.
- NO COMPROBADO: otras piezas, otros ángulos/luces y un fondo despejado (solo una escena con 2 piezas).
- COMPROBADO, CON PIEZAS (2026-11-17, 5 cuadros seguidos, conf 0.25, imagen anotada revisada a ojo): en escena había una ECU negra y una ECU gris. Pieza gris -> `pieza_buena` 0.69-0.78 (5/5). Pieza negra -> `pieza_scrap` 0.47-0.58 (5/5; confianza baja). Suponiendo que la negra es la scrap y la gris la buena (lo dijo Mario antes de poner las piezas: por confirmar).
- COMPROBADO, FALSOS POSITIVOS con piezas presentes: además de las 2 piezas, el modelo marcó en cada cuadro la bolsa negra del fondo como `pieza_scrap` (0.50-0.63, más confianza que la pieza scrap real), el muro/ventana como `pieza_scrap` (0.27-0.31) y el riel de aluminio como `pieza_buena` (0.29-0.31). Subir el umbral a 0.65 dejaría solo la pieza buena y borraría la scrap real; no hay un umbral que separe todo. Sin fondo despejado, no es confiable para decidir PASS/FAIL. PASS = clase reconocida, no pieza libre de defectos.
- Nota: el repo está en `~/INTEGRADORA`, no en `~/aether`.

**Pedido 2 (simulador programable, por túnel SSH inverso, usando `localhost`): PASO 1 HECHO, PASO 2 Y 3 BLOQUEADOS**
- COMPROBADO: `curl http://localhost:8770/` -> `200`. Puertos `8770` y `7701` aceptan conexión desde la Jetson; el `8001` (agente de visión) está cerrado, como se esperaba.
- COMPROBADO, paso 1 (leer): `GET http://localhost:8770/status` -> `{"camera": {"open": true, "width": 1280, "height": 720, "simulada": true}, "obstacles": {"count": 0, "classes": [], "max_area_pct": 0.0}, "arucos": [], "detalle": []}`. La cámara es SIMULADA: no dice nada de la visión real.
- FALLÓ, paso 2 (una orden): con `Carrito(Puerto("socket://localhost:7701"))`, `listo()` lanzó `ErrorCarrito: el ESP32 no contesta`. En crudo, durante 4 s enviando `HB` cada ~1 s por `7701`, no llegó ni un byte (`b''`) y la conexión no se cerró. No se mandó `avanzar`: no se movió nada.
- Causa probable (NO COMPROBADA): según `sim/servidor.py` el ESP32 virtual solo responde si el simulador se arrancó con `--firmware ...program.exe` y el ESP32 tiene energía (KCD1 encendido, paro NC cerrado, fusibles). Laptop: arrancar así, encender el ESP32 en la página y avisar.
- NO INICIADO, paso 3 (misión): depende del paso 2.

Sesión del 2026-12-03 (Jetson). Las dos ruedas M0601 se movieron en el aire (IDs 1 y 2, paro leído por GPIO34). Hallazgo y cambio (pedido por Mario):
- COMPROBADO: con el mismo +rpm la izquierda avanza y la derecha retrocede (los dos M0601 "del mismo lado"). Se agregó `SIGNO_DER = -1` al firmware y a `sim/firmware_ref.py` / `sim/web/firmware_ref.js`. En el simulador el motor derecho es `invertido` por omisión y la casilla "mismoLado" ahora significa "un M0601 de cada lado". También se corrigió el modelo del M0601 (py y js): la velocidad reportada va en el sentido del propio motor, como el real.
- [ ] PEDIDO: revisar en la laptop la parte JS del simulador (`nucleo.js`, `firmware_ref.js`, `movil.js`, `index.html`) y correr `node sim/pruebas/nucleo_js.test.cjs`; en la Jetson no hay node.
- [ ] PEDIDO: cuando Mario haga push, bajar `AetherSimulador.exe` de Releases (etiqueta `simulador`) y probarlo en Windows: doble clic, que abra el navegador, modo "Simulación + ESP32 real" con el ESP32 en COM. Instrucciones en `sim/empaquetar/LEEME.md`. Nuevas funciones sin brújula en `carrito.py` (`adelante`, `atras`, `girar_ruedas`, `ruedas`): `sim/pruebas/test_sin_brujula.py`.
- 2026-12-03 (Jetson) NUEVO: control desde el teléfono o la PC con el simulador corriendo en la Jetson: `sim/servidor.py --esp32 /dev/ttyUSB0 --host 0.0.0.0`; teléfono `http://IP-JETSON:8770/control` (`sim/web/control.html`), PC `http://IP-JETSON:8770`. Protocolo sin cambios. Desde la red se bloquean `prog_guardar`, `prog_ejecutar` y `mision`. COMPROBADO con el teléfono: las dos ruedas adelante. Guía: `jetson_implementacion/ENCENDER_Y_MANEJAR.md`.
- [ ] PEDIDO: si el `.exe` de Windows debe abrirse al teléfono, agregarle `--telefono` (ya lo acepta `sim/abrir_simulador.py`) y probarlo en Windows (el firewall pedirá permiso para el puerto 8770).
