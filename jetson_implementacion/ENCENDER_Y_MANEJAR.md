# Encender el carrito y manejar las ruedas desde el teléfono o la PC (en tiempo real)

Probado el 2026-12-03: desde el teléfono, en modo "Simulación + ruedas reales", las dos ruedas giraron hacia adelante
(visto por Mario, llantas en el aire). El simulador corre en la **Jetson**. El teléfono y la PC solo abren su página por Wi-Fi.
El ESP32 real recibe las mismas órdenes que el carrito virtual, al mismo tiempo.

## 0. Que arranque sola (una sola vez)

En la Jetson, con internet, la cámara y una bocina conectadas (USB o monitor HDMI con audio: la Jetson no trae bocina):

```bash
cd ~/INTEGRADORA && git pull
bash jetson_implementacion/herramientas/autoarranque.sh instalar
```

Pide la contraseña de `sudo` y el código de 4 dígitos para mover el carrito (Enter deja el de siempre). Desde entonces, al encender la Jetson arrancan solos el
simulador con el joystick, Vivo y el servidor de Lumina, y la bocina dice **"Aether activado. Todo está encendido y el sistema está listo."**
Si algo no responde, dice qué falta. No hace falta entrar al escritorio ni volver a bajar el repo: basta con darle corriente. Ninguna rueda se mueve al encender: hay que tocar SÍGUEME o elegir las ruedas reales.

| Comando (`autoarranque.sh ...`) | Para qué |
|---|---|
| `estado` | Qué corre, qué falta y las direcciones |
| `voz` | Probar la bocina |
| `reiniciar` | Arrancar todo otra vez, con anuncio |
| `parar` | Apagarlo hasta el siguiente encendido |
| `quitar` | Que ya no arranque solo |

Direcciones fijas en la misma red: `http://mario-desktop.local:8780/?c=CÓDIGO` (Vivo; sin `?c=` solo se mira), `http://mario-desktop.local:8770/control` (joystick) y
`https://mario-desktop.local:8443/robot.html` (Lumina). La celda de la Raspberry Pi es otro equipo y no se enciende con esto.

**Si `.local` no abre** (pasa en la red de la universidad y en algunos hotspots): al terminar de encender, la bocina dice la IP dos veces, cifra
por cifra. Escríbela en lugar de `mario-desktop.local`; lo demás de la dirección queda igual.

**NO COMPROBADO en la Jetson** (10-dic): se probó en la PC la lógica del anuncio, no el arranque real. Los pasos de abajo siguen sirviendo a mano.

## 1. Encender (en este orden)

1. Carrito **levantado** (llantas en el aire) y el **paro apretado**.
2. Cable USB **de datos sin 5 V**: ESP32 → Jetson.
3. Fusibles puestos: 5 A (lógica) y 10 A (motores).
4. **KCD1 encendido.** El ESP32 enciende con él (el LED rojo debe quedar fijo, no parpadeando).
5. En la Jetson, comprueba que se ve el ESP32: `ls /dev/ttyUSB*` debe mostrar `/dev/ttyUSB0`.
   Si no aparece y el kernel da errores `-110` o `-71`: el hub USB de la Jetson se trabó (pasó el 3-dic).
   Reinícialo o reinicia la Jetson. ModemManager quedó deshabilitado a propósito: no lo vuelvas a activar.

## 2. Arrancar el simulador en la Jetson, abierto a la Wi-Fi

```bash
cd ~/INTEGRADORA
backend/.venv/bin/python sim/servidor.py --esp32 /dev/ttyUSB0 --host 0.0.0.0
```

(o `backend/.venv/bin/python sim/abrir_simulador.py --telefono`, que busca el ESP32 solo; esta forma **no se ha probado**).
Debe decir `ESP32 real conectado en /dev/ttyUSB0`. Abrir el puerto **reinicia el ESP32** y lo deja en VMAX 0.35 m/s.

Saca la IP de la Jetson con `hostname -I`: es el primer número (el 3-dic era `172.20.10.2`, en el hotspot del teléfono).
El teléfono, la PC y la Jetson tienen que estar **en la misma Wi-Fi**.

## 3a. Desde el teléfono

Abre `http://IP-DE-LA-JETSON:8770/control`.

1. Toca **Simulación + ruedas reales** y confirma (carrito levantado, paro en la mano).
2. Suelta el paro y toca **REARME**. En la lista de abajo debe aparecer `EVT 0 REARMADO`.
3. Deja el dedo en el joystick: arriba avanza, abajo retrocede, a los lados gira. Al **soltar** se para. El botón rojo **STOP** también.
   La velocidad empieza en 0.10 m/s. El servidor no deja pasar del valor de la barra (máximo 0.35).

## 3b. Desde la PC (el simulador completo, en 3D)

Abre en Chrome `http://IP-DE-LA-JETSON:8770` (sin `/control`).

1. **Antes que nada, baja la barra de velocidad a 0.10.** Esta página no manda VMAX hasta que mueves la barra, y el ESP32 arranca en 0.35.
2. Pestaña *Resumen*: elige **Simulación + ESP32 real**.
3. Pestaña *Monitor*: manda `REARME` (con el paro suelto). Debe salir `[ESP32 real] EVT 0 REARMADO`.
4. Pestaña *Misión*: joystick con el mouse o con las flechas del teclado. El carrito virtual y el real se mueven a la vez.
   La página compara los dos. La posición del real no se calcula sin la BNO055, pero sí se ven sus velocidades y el paro.

Desde la PC y el teléfono **no** se pueden guardar ni correr programas ni misiones, porque corren código en la Jetson.
Eso se hace en la propia Jetson (`http://localhost:8770`).

Puedes tener el teléfono y la PC abiertos a la vez: los dos mandan al mismo carrito.
Cualquiera en esa Wi-Fi puede abrir la página: úsalo solo en una red tuya.

## Si algo falla

- **Las ruedas no se mueven y sale `EVT 0 FAULT falla_paro`:** falta el REARME. Hazlo con el paro suelto.
- **"ESP32 real no conectado":** el servidor lo vuelve a buscar cada segundo. Revisa el cable y `ls /dev/ttyUSB*`.
  Cuando vuelva, elige otra vez el modo con ruedas reales.
- **Algo se mueve distinto de lo esperado:** aprieta el paro y no repitas sin entender la causa.

## 4. Apagar (en este orden)

1. **STOP** en la página y **aprieta el paro**.
2. En la terminal del servidor: `Ctrl+C`. Si quedó en segundo plano: `pkill -f "sim/servidor.py"`.
3. **KCD1 apagado.** Después saca los fusibles (primero el de 10 A de motores, luego el de 5 A).
4. Desconecta el USB del ESP32 (con el KCD1 apagado).
5. Jetson: `sudo shutdown now` y espera a que se apague antes de quitarle la corriente.
