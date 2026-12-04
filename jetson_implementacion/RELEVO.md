# Relevo para el siguiente Claude (2026-11-27)

> **Nota 2026-12-04:** este relevo es del 27-nov y ya quedó atrás: el 3-dic se movieron las dos ruedas (ESP32 de 38 pines, IDs 1 y 2, paro en J13, SIGNO_DER) y se manejaron desde el teléfono. El estado vigente está en `ESTADO.md`; la guía de uso, en `ENCENDER_Y_MANEJAR.md`.


Lee también: `/home/mario/INTEGRADORA/CLAUDE.md`, `CLAUDE.md`, `COORDINACION.md`, `ESTADO.md`, `PLAN.md` (esta carpeta).
Detalle completo de la sesión anterior (solo en la Jetson):
`/home/mario/.claude/projects/-home-mario-INTEGRADORA/d6edc789-a7d1-4aef-b3fe-8c7ef5049e89.jsonl`

## Objetivo
Mover HOY las **2 llantas** (M0601) desde el simulador, con el ESP32 conectado a la Jetson Orin Nano.

## Cómo trabajar con Mario
- Español sencillo. Cable por cable, nombrando el pin o tornillo exacto (di CUÁL "COM", cuál "GND").
- Dale todos los pasos desde donde va, no uno suelto.
- No repitas verificaciones que ya hizo; pide solo datos nuevos.
- **No mandar nada que mueva o escriba a un motor hasta que Mario escriba "listo"** (ruedas en el aire, paro en la mano).
- **Avisar antes de hacer push.**
- Si un voltaje sale fuera de rango, decir "para" de inmediato (en la sesión anterior se dejó pasar un 3V3 de 4.28 V).

## Dónde estamos
Mario dice (2026-11-27) que ya cableó el ESP32 nuevo de 30 pines por fuera de la placa. **NO se ha probado ni energizado.**
Al escribir esto: no hay `/dev/ttyUSB*` ni simulador corriendo.

## Cableado del ESP32 de 30 pines (no cabe en el zócalo de 38)
Dibujo: `herramientas/cableado_esp32_30pines.html`. Zócalo visto desde arriba, USB abajo, A4988 a la derecha; posiciones contadas de abajo hacia arriba.

| # | ESP32 | Zócalo |
|---|---|---|
| 1 | GND (lado VIN) | Izq. 13 |
| 2 | GND (lado 3V3) | Izq. 19 |
| 3 | D4 (DE) | Izq. 7 |
| 4 | RX2 (GPIO16) | Izq. 8 |
| 5 | TX2 (GPIO17) | Izq. 9 |
| 6 | 3V3 | Der. 19 |
| 7 | VIN (5 V) | Der. 1 |
| después | D34 (paro) | Der. 15 |

En este ESP32, VIN (abajo izquierda) y 3V3 (abajo derecha) quedan frente a frente: confundirlos lo quema.
La masa de la placa tiene 3 grupos que solo se unen a través del ESP32 (por eso van los dos GND, más el GNDL de drivers que hoy no se usa).

## Siguiente: primera prueba (en este orden)
1. Fusibles fuera, USB fuera. Continuidad: VIN-3V3 y VIN-GND no deben quedar pitando. Dupont sin tocarse.
2. USB **de solo datos** a la Jetson. Meter SOLO el fusible de 5 A.
3. Medir 3V3 ≈ 3.3 V y VIN ≈ 5 V. Tocar el ESP32. Si algo no cuadra o quema: sacar el fusible.
4. Detectar: `ls -l /dev/ttyUSB* /dev/ttyACM*; lsusb | grep -i -E "cp210|ch34|silicon|espressif"`
5. Ver si es el ESP32 que ya tiene firmware (MAC `20:9b:a9:89:0f:34`). No está confirmado que sea el mismo.
   Comando sugerido (no probado): `/home/mario/.pio-venv/bin/platformio pkg exec -p tool-esptoolpy -- esptool.py --port /dev/ttyUSB0 read_mac`
6. Si hace falta cargarlo (probado; a la velocidad por omisión falla):
   `cd /home/mario/INTEGRADORA/firmware/motor_control && PLATFORMIO_UPLOAD_SPEED=115200 /home/mario/.pio-venv/bin/platformio run -e esp32dev -t upload --upload-port /dev/ttyUSB0`
7. Leer 115200: deben llegar `ODO`, `MOT`, `RNG`, `PWR`. Abrir en modo raw, descartar lo primero (`TCSAFLUSH`).
   `RNG` y la batería de `PWR` no son reales. Sin D34 conectado, la lectura del paro tampoco.

## Lo que falló antes (importante)
- Entraron 12 V a la lógica de la placa: 3V3 llegó a 4.2 V y hasta 8-9 V sin ESP32. El ESP32 viejo se da por dañado.
- Venía por **J2 +12V AUX o por J13**; no se supo cuál. Con ambos desconectados quedó bien (5 V correcto, 3V3 0.11 V).
- Hoy en J2 solo van +5V y GND. J2 +12V AUX se queda desconectado (solo mide batería). J1 suelto.
- La salida del fusible de 10 A estaba en el COM verde del relé (es GND): fue un corto. El COM verde va VACÍO.
- Antes, un OUT− del XL4005 estaba en el 3er pin de J2 (ya corregido).

## Potencia (diseño acordado; falta revisar que esté así)
- Pila BR-1224, 12 V 24 Ah plomo sellada. Fusibles solo en el +: 5 A lógica, 10 A motores.
- Negativo común: borne IN− del step-up (pila −, XL4005 IN−, step-up, GND del relé).
- Lógica: pila + → fusible 5 A → XL4005 IN+. XL4005 OUT+ → J2 +5V; OUT− → J2 GND.
- Bobina: XL4005 IN+ → paro (par NC, buscarlo por continuidad) → relé DC+ (VCC, bornera naranja). DC− → GND.
  Puente VCC → IN1 e IN2 (bornera verde). Jumpers S1/S2 en H. COM verde vacío.
- Motores: pila + → fusible 10 A → COM de la bornera negra grande; NO del mismo grupo → step-up IN+.
- Step-up: ajustar a **18.0 V SIN motor conectado**. Es un módulo nuevo (4 borneras, posible LM2577, sin confirmar; Mario dice 6 A).
  Si es un LM2577, su corriente puede quedarse corta para 2 motores: verificarlo.
- El fusible de 10 A se queda FUERA hasta terminar la lógica y el ajuste de 18 V.

## Paro en J13 (pendiente, con cuidado)
Sin él, el firmware ve el paro activado (<1000 mV en GPIO34) y no mueve nada. **No puentearlo para saltárselo.**
J13 tiene FC4, GND4, PARO. PARO es el tornillo con ~100 kΩ al hueco de GPIO34; el que pita directo con GPIO35 es FC4 (mal).
Prueba segura: con el ESP32 desconectado, puente temporal hueco Izq. 19 → J2 GND; conectar relé VCC → tornillo PARO;
esperar ≈2 V en el hueco GPIO34 (Der. 15) y ≈0 en el de 3V3. Solo entonces poner D34.

## Motores (aún sin conectar)
- Potencia (2 pines): pin 1 ROJO = 18 V, pin 2 NEGRO = GND.
- Señal (4 pines): 1 café GND, 2 blanco A, 3 naranja B, 4 negro NO se conecta. Van a J3 A, B, GND.
- Pinout en el zip `/home/mario/Downloads/Aether_auditoria_electrica_rev3.29.zip` (`09_evidencia/pinouts/M1-M2_M0601_conectores.png`).
- IDs: 1 = izquierda, 2 = derecha. **No existe herramienta para ponerlos**: hay que escribir un sketch chico para el ESP32,
  con UN solo motor en el bus: `AA 55 53 ID 00 00 00 00 00 00` (sin respuesta). Modo velocidad: `ID A0 00 00 00 00 00 00 00 02`.
  Las tramas salen de `sim/nucleo/m0601.py` y `PLAN.md`; que M0601 = DDSM115 no está verificado. Comparar con hoja/etiqueta.
  Después volver a cargar el firmware normal.

## Protocolo Jetson → ESP32 (115200)
`HB`, `STOP`, `VMAX v`, `MAN vIzq vDer` (dura 0.3 s, reenviar cada ~0.1 s), `RES`, `REARME`, `DRV`, `TRN`, `APR`.
Respuestas: `ODO`, `MOT`, `RNG`, `PWR`, `EVT`.

## Después, hasta el simulador
1. Prueba de ruedas desde la Jetson (tras "listo"): `VMAX 0.10`, `MAN` chico, `STOP`.
2. Simulador: `cd /home/mario/INTEGRADORA && backend/.venv/bin/python sim/servidor.py` → `localhost:8770`.
   Con ESP32 real: opción `--esp32 /dev/ttyUSB0` (**nunca probado con hardware real**). `sim/puente_real.py` es solo lectura.
   Usar solo joystick (MAN): la placa real no tiene BNO055 ni VL53 funcionando.

## Pedidos de COORDINACION.md
- Visión: PARCIAL. El modelo detecta las dos piezas pero da falsos positivos con confianza alta; no sirve aún para decidir PASS/FAIL.
- Simulador de la laptop: leer OK; mandar orden y misión bloqueados.

## Estado del repositorio
Rama `jetson-agente`. **Sin commit ni push**: `COORDINACION.md`, `ESTADO.md`, `herramientas/cableado_esp32_30pines.html`
y este archivo. Falta configurar la identidad de git. Si el otro Claude está en otra máquina, no verá este archivo
hasta que Mario autorice el push (o se lo copie a mano).
