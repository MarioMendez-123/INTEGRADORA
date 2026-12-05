# Conexiones del carrito: lo verificado y lo que falta (3-dic-2026)

Dibujos: `herramientas/diagramas_carrito.html` (3 diagramas: verificado, lo que falta con los motores a pasos, y cómo
energizar la Jetson con la pila). Datos de diseño: netlist rev. 3.29 (`Aether_auditoria_electrica_rev3.29.zip`) y
`referencia/conexiones_3.21.md`. Detalle de cada prueba: `ESTADO.md`.

**COMPROBADO** = se vio en una salida real o lo midió Mario y lo dijo por escrito (se indica quién).

## Verificado y funcionando

| # | Conexión | Cómo quedó | Evidencia |
|---|---|---|---|
| 1 | Pila + → fusible 5 A → KCD1 → XL4005 IN+ | Rama de lógica | El ESP32 enciende solo con el fusible de 5 A y el KCD1 (Mario, 3-dic); apagar con el KCD1 lo apaga |
| 2 | XL4005 OUT+/OUT− → J2 +5V / GND | XL4005 ajustado a 5.0–5.1 V | J2 a 5.08 V (18-nov). El OUT− estaba en el 3.er pin de J2 y se corrigió |
| 3 | J2 +12V AUX | **Desconectado a propósito** | Con él puesto entraban 12 V a la lógica (27-nov). Sin él: 3V3 = 0.11 V sin ESP32 |
| 4 | XL4005 IN+ → paro (NC) → bobina del relé (DC+); DC− a tierra | Paro corta la bobina | Paro apretado = motores sin 18 V y sin respuesta (3-dic). La salida del fusible de 10 A estuvo en el COM verde (control, es GND): era un corto y se quitó |
| 5 | Pila + → fusible 10 A → relé COM → NO → step-up IN+ | Rama de motores (plano: 15 A) | Paro suelto = 18 V a los motores; apretado = 0 |
| 6 | Step-up OUT → M0601 izquierdo y derecho (rojo pin 1 = +18 V, negro pin 2 = GND) | Step-up a 18 V (módulo de 4 borneras, no el de 400 W del plano) | Los dos motores contestan y giran (3-dic) |
| 7 | Tierra común: pila −, step-up IN−, XL4005 IN−, relé DC−, J2 GND | | Continuidad pila − ↔ J2 GND pita (Mario, 3-dic) |
| 8 | ESP32 38 pines (MAC 38:3e:51:53:39:ec) **de cabeza** en el zócalo | Firmware `motor_control` con `SIGNO_DER = -1` | "ESP32 listo", ODO/MOT/RNG/PWR limpios (3-dic 15:26) |
| 9 | ESP32 micro-USB → Jetson (cable de **datos sin 5 V**, C21) | `/dev/ttyUSB0`, 115200 8N1 | Datos 100 % legibles; el cable viejo tenía falso contacto (cambiado) |
| 10 | GPIO17 → MAX485 DI · GPIO4 → DE+RE · RO → convertidor HV1 → LV1 → GPIO16 · convertidor HV = 5 V, LV = 3V3 | MAX485 y convertidor **de cabeza** | Tramas DDSM115 con CRC correcto de ida y vuelta (3-dic) |
| 11 | MAX485 A/B → J3 → los dos M0601 (blanco = A, naranja = B, café = GND, negro sin conectar) | Bus RS485 compartido | `BUSCAR`: ID 1 e ID 2 contestan (3-dic) |
| 12 | M0601 izquierdo = **ID 2**, derecho = **ID 1** (5-dic, dicho por Mario: antes estaban anotados al revés) | ID guardado en el motor | El ID 2 sobrevive al apagado. Los dos montados "del mismo lado": se corrige en el firmware (`SIGNO_DER`) |
| 13 | J13 PARO → R3 100 kΩ → unión → R4 20 kΩ + C6 100 nF → GND; unión → GPIO34 | El hilo J13 PARO se tomó de la **entrada del step-up** (después del relé), no de K1:DC+ como dice el cable C23 | Paro suelto ≈ 2 V medido; firmware 2000–2070 mV; apretado 142 mV y `EVT 0 FAULT paro`; `REARME` funciona |
| 14 | Cámara USB → Jetson | `/dev/video0` | El modelo de visión la usó (17-nov) |
| 15 | Jetson ↔ simulador ↔ ESP32 real | `sim/servidor.py --esp32 /dev/ttyUSB0` | Joystick y programa (`adelante`, `atras`, `girar_ruedas`, `ruedas`) movieron las ruedas en el aire (3-dic) |

Notas: ModemManager quedó deshabilitado en la Jetson (trababa el USB). La Jetson **todavía se alimenta con su
cargador de pared**.

## Falta

| Qué | Dónde (plano 3.29) | Antes de conectarlo |
|---|---|---|
| Jetson a la pila | C19: XL4005 IN+ → centro del plug 5.5 × 2.5; XL4005 IN− → exterior | Pasos completos en el diagrama 3 |
| BNO055 (brújula) | J5: 3V3, GND, SDA (GPIO21), SCL (GPIO22); dirección 0x28 | Sin ella no funcionan `avanzar`, `girar`, `ir_a`, `acoplar` ni las misiones |
| 4 VL53L0X | J5 (3V3, GND, SDA, SCL) + XSHUT en J6: frontal X0 (GPIO32), izq. X1 (GPIO33), der. X2 (GPIO15); el de la pila sin XSHUT | Sin ellos no hay reflejo de 40 cm |
| Medición de batería | J2 +12V AUX → 100 kΩ / 20 kΩ → GPIO39 | Revisar primero por qué entraron 12 V a la lógica el 27-nov |
| Voltímetro | C24: XL4005 IN+ / IN− | |
| Torre: 3 A4988 + 3 NEMA 17 | J1 (12 V del relé NO) → VMOT; J7, J8, J9 → NEMA; GPIO 25/26/27/14/13 | Vref, capacitores de 100 µF, firmware nuevo (Etapa 8 de `PLAN.md`, no existe) |
| Finales de carrera | J4: FC1 (GPIO18), FC2 (GPIO19), FC3 (GPIO23); J13: FC4 (GPIO35) | Siempre contacto NC |
| Servo MG90S de la uña | J11: GND, +5V, SIG (GPIO5) | Con su capacitor de 100 µF |
| (Opcional) J13 PARO desde K1:DC+ | Cable C23 del plano | Hoy funciona tomado del step-up; el plano lo toma de la bobina |
