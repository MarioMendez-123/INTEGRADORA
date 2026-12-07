# Guion de la demo: Aether Vivo (7-dic-2026)

Solo ruedas: la torre quedó fuera (drivers quemados). Lo que se muestra: un carrito que ve, entiende, recuerda y se
mueve solo, con Lumina visible en cualquier teléfono. Duración del show: 6–8 min.

## 1. Antes (30 min antes, con el carrito en el lugar real)

**Energía y seguridad**
- Batería cargada. Paro físico probado: apretado = ruedas sin fuerza.
- Llantas al piso solo después de probar Mirar y Seguir con las llantas en el aire.

**En la Jetson (`cd ~/INTEGRADORA && git pull origin jetson-agente`), tres tmux en este orden:**

| tmux | Comando | Qué es |
|---|---|---|
| `simulador` | `backend/.venv/bin/python sim/servidor.py --esp32 /dev/ttyUSB0 --host 0.0.0.0` | Puente al ESP32 (ruedas) |
| `vivo` | `backend/.venv/bin/python edge/vivo/vivo.py --codigo 2468` | Cámara, visión, cerebro, página :8780 |
| `servidor` | `AETHER_HOME=$HOME/INTEGRADORA bash scripts/jetson/servidor-telefono.sh` | Lumina (cara y voz) en :8443 |

El agente de cámara viejo NO debe correr (`bash scripts/jetson/detener-agente.sh`): la cámara es de Vivo.

**Dispositivos** (todos en la misma red; si el Wi-Fi de la escuela falla, todos al hotspot de un teléfono):

| Dispositivo | Abre | Para qué |
|---|---|---|
| Proyector / laptop | `http://IP:8780/?proyector` | Ojo de Lumina, cámara con recuadros, memoria, mapa y QR para el público |
| Tu teléfono (control) | `http://IP:8780/?c=2468` | ALTO grande, modos, velocidad, gestos |
| Pantalla del carrito o 2.º teléfono | `https://IP:8443/robot.html` | Cara de Lumina, VOZ y órdenes habladas |
| Opcional | `http://IP:8770/control` | Joystick manual (bloquea al piloto automático) |

Solo un dispositivo con voz: Lumina (robot.html). En el proyector deja "Voz aquí" apagado.

**Preparación en la página de control**
1. "Usar ruedas reales". El chip debe decir "ruedas reales" (no "PARO apretado" ni "simulación").
2. Velocidad 0.10–0.12 m/s.
3. Con el camino libre enfrente: "Calibrar piso".
4. Si la odometría quedó calibrada: pon el carrito en su marca de salida → "Aquí es el inicio" → manéjalo con el
   joystick a 2–3 lugares → "Guardar estación" en cada uno → regrésalo a la marca → "Aquí es el inicio" otra vez.
5. Prueba rápida: ALTO de la página, STOP del joystick y paro físico. Los tres deben detenerlo.

## 2. El show

| # | Tú haces / dices | Lo que pasa | Por qué impresiona |
|---|---|---|---|
| 1 | "Lumina" | Lumina despierta y saluda | Personalidad |
| 2 | "Escaneen el QR" | El público ve en su teléfono lo que ve el carrito, en vivo | Varios dispositivos |
| 3 | Pasa frente a la cámara con objetos del laboratorio | Recuadros con nombre; Lumina: "Veo un multímetro" | Visión con vocabulario abierto, sin entrenar |
| 4 | "Lumina, ¿qué ves?" | "Veo 2 personas, una silla y un osciloscopio." | Entiende la escena |
| 5 | Saluda con la mano | "¡Hola! Soy Lumina." y el ojo te sigue | Se siente viva |
| 6 | Levanta una mano 1 s (gestos activados) | "¡Te sigo!" y te sigue por el salón a ~1 m | Pose + seguimiento |
| 7 | Levanta las dos manos | "Me detengo." | Control con el cuerpo, seguro |
| 8 | "Lumina, ¿dónde está el multímetro?" | "Vi un multímetro hace 2 minutos, a 1.5 metros a mi izquierda." | Memoria de objetos |
| 9 | Modo Explorar 20 s, con una caja enfrente | Avanza, frena ante la caja y gira hacia el lado libre | Seguridad sin sensores (profundidad) |
| 10 | "Lumina, inicia la ronda" (si hay estaciones) | Va a cada estación y narra lo que ve | Recorrido autónomo |
| 11 | Señala el mapa en el proyector | Su recorrido y los objetos que recuerda, en su lugar | Sabe dónde está |
| 12 | "Lumina, quieta" | Se queda quieta | Cierre |

Órdenes de voz (siempre empiezan con "Lumina"): sígueme · mírame · explora · inicia la ronda · quieta · detente ·
¿qué ves? · ¿dónde está el …?

## 3. Si algo falla

| Síntoma | Haz esto |
|---|---|
| No se mueve y el chip dice "control manual" | Tocaste el joystick o el STOP del teléfono: elige otra vez el modo en la página de control |
| Chip "PARO apretado" o "simulación" | Suelta el paro; "Usar ruedas reales" |
| Se va hacia otra persona al seguir | Dos manos (alto) y vuelve a levantar una mano tú |
| Va muy lento siempre ("sin profundidad") | La profundidad no cargó: sigue la demo sin Explorar |
| Frena sin nada enfrente | "Calibrar piso" otra vez con el camino libre |
| Se traba la imagen (fps bajo) | En tmux `vivo`: Ctrl-C y `... vivo.py --codigo 2468 --cada-lab 5 --cada-prof 3` |
| La voz no suena | Lumina debe estar en "escuchando"; si no, activa "Voz aquí" en el proyector |
| El Wi-Fi se cae | Todos al hotspot de un teléfono; la IP de la Jetson cambia (`hostname -I`) |
| Cualquier cosa rara | ALTO en la página o el paro físico. Primero se para, luego se piensa |
