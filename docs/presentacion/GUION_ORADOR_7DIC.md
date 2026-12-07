# Qué decir: pitch de Aether + demo en vivo (7-dic-2026)

Unos 5 minutos de láminas + 2–3 minutos de demo + preguntas. Los números salen de `dashboard/pitch.js` (Excel de costos del
equipo); los que son estimación se dicen como estimación. Habla tú; Lumina abre y la demo cierra.

## Antes de empezar
- PC: `Aether_Pitch_Portatil.exe` abierto (pantalla negra). Jetson con Vivo corriendo (`GUION_DEMO_VIVO.md`).
- Teléfono con el control de Vivo (`http://10.4.5.159:8780/?c=2468`) en la mano y el paro físico a tu alcance.
- Cómo se avanza: cuando Lumina espera algo, puedes decirlo o tocar **→ / Espacio / Enter**. En las láminas, **→** avanza.

## 0. Apertura con Lumina (~40 s)
| Tú | Lumina / pantalla |
|---|---|
| "Lumina." | Aparece, abre la cámara y cuenta a la gente: *"Buenas tardes. Soy Lumina, de Aether. Veo a N personas frente a mí. Las cuento con la misma visión que utiliza nuestro carrito para detectar y contar piezas. Hoy les mostraremos cómo una tarea industrial que depende del trabajo manual puede automatizarse."* |
| "Lumina, muéstrales quién eres." (o →) | *"Soy el carrito. Así estoy armada."* → el carrito en 3D |
| "Lumina, muéstrales el interior." (o →) | *"Te muestro el interior, capa por capa."* |
| "Lumina, empecemos." (o →) | *"Con gusto. Que comience Aether."* → láminas |

## 1. Portada (~25 s)
"Somos Aether. Hicimos un carrito autónomo que mueve, cuenta y registra cada pieza, sin depender del turno. Somos seis:
yo, Mario, en software y visión; Isaac en diseño mecánico; David en ensamble y electrónica; Pedro en neumática; Uriel en
comunicación con PLC y Emmanuel en la interfaz HMI."

## 2. El problema (~40 s)
"En las PyMEs y proveedores Tier 2 y 3 de autopartes de Chihuahua, alguien camina todo el turno moviendo material entre
estaciones y contándolo a mano. Solo eso cuesta unos **$16,200 al mes** por operador —sueldo más carga social—, casi
**$194,000 al año**, por un turno. Y el conteo a mano acumula errores que nadie ve hasta el inventario."

## 3. La solución (~45 s)
"Aether lleva el material, lo cuenta con visión y deja cada viaje en una bitácora que no se sobrescribe. Esta es la
estructura real, ya armada. El diseño lleva una torre de apilado para 6 fixtures por viaje y unas 2.4 horas de batería
—eso es cálculo, no medición—."
**Sé honesto si lo preguntan:** la torre está en integración (se quemaron sus drivers esta semana); hoy se demuestra la parte
que sí funciona: ver, entender, recordar y moverse.

## 3b. Lo que ya hace (~40 s) — lámina nueva
"Esto no es un dibujo: ya funciona. En la Jetson del carrito corren 4 redes neuronales a la vez, a 11–12 cuadros por segundo y
sin internet. Juzga cada pieza con un modelo que entrenamos con fotos de nuestra banda; nombra objetos del laboratorio sin
reentrenar; mide distancias con una sola cámara —calibrada con cinta: a un metro marca 1.00—; obedece gestos; sigue a una
persona; recuerda dónde vio cada cosa, y Lumina le da voz. Y todos pueden verlo desde su teléfono."

## 3c. Lumina (~30 s) — lámina nueva
"Lumina es la voz del carrito: despierta con su nombre, el reconocimiento de voz corre en el propio equipo, los contó al entrar,
les enseñó el carrito en 3D y, como van a ver, le manda órdenes al carrito y les dice lo que ve."

## 3d. Por dentro (~30 s) — lámina nueva
"El cerebro es una Jetson Orin Nano Super, que hoy corre la visión a 16 cuadros por segundo. Una sola cámara le da objetos,
personas, gestos y distancia. El ESP32 maneja las ruedas M0601 en tiempo real por RS485. La torre lleva 6 fixtures por viaje,
tiene paro de emergencia físico y frena si pierde la cámara o la conexión, y cada viaje queda registrado."

## 3e. Demo en vivo (~2 min) — lámina nueva, con QR
"Escaneen el QR: ven lo que ve el carrito." Luego, en voz alta:
1. **"Lumina, activa Vivo"** → Lumina abre la cámara de la Jetson; "Te voy a mirar".
2. **"Lumina, ¿qué ves?"** → describe a la gente y los objetos.
3. Saluda con la mano → "¡Hola! Soy Lumina."
4. **"Lumina, sígueme"** (o levanta una mano 1 s) → "Te sigo"; camina a un lado: el letrero dice hacia dónde giraría.
5. Levanta las dos manos 2–3 s → "Me detengo".
6. **"Lumina, ¿dónde está el extintor?"** → responde con su memoria.
7. **"Lumina, apaga Vivo"** → se cierra la cámara. Sigue con **→** a Competencia.
Si no hay ruedas, dilo: "hoy el carrito no se mueve; lo que ven es la orden que recibirían las ruedas."

## 4. Competencia (~35 s)
"Un robot comercial cuesta de 15 a 80 mil dólares. El carrito autónomo más barato que encontramos anda en **$180,000 pesos**.
Aether se vende en **$119,000**: es **1.5 veces más barato** que el más barato, y además cuenta lo que lleva, cosa que esos
normalmente no hacen. La seguridad hoy es paro de emergencia y detección reactiva de obstáculos; la certificación con escáner
está dentro de lo que pedimos. Y el servicio es local, en pesos."

## 5. Mercado (~30 s)
"Nuestro cliente es la PyME manufacturera o el proveedor Tier 2–3 de 20 a 200 empleados en Chihuahua y Juárez. Llegamos con
demo en su propia planta, por los clústeres de la región y con integradores locales. Meta del primer año —estimación—:
**5 pilotos y 10 carritos vendidos**, alrededor de **$1.16 millones** de ingreso."

## 6. Números (~35 s)
"Contando todo —materiales reales del Excel, armado, instalación, desarrollo repartido y garantía— cada carrito cuesta
**$63,220** y se vende en **$119,000**: **~47 % de margen bruto**. Para el cliente, se paga en unos **7 meses** del costo de un
operador."

## 7. Lo que pedimos (~30 s)
"Pedimos **$355,000 a cambio del 15 % de Aether**: $215,000 para 5 carritos piloto instalados, $80,000 para el escáner de
seguridad y la certificación, y $60,000 para ventas y demos. Valuación de $2.37 millones después de la inversión."

## 8. (La demo ya va en la lámina 3c; aquí solo si no se hizo)
"Antes de cerrar, véanlo funcionando." (Si Lumina sigue escuchando, todo es por voz; si no, usa el control del teléfono.)
1. "Escaneen el QR": en sus teléfonos ven lo que ve el carrito, con nombres y recuadros.
2. "Lumina, ¿qué ves?" → dice personas y objetos.
3. Saluda con la mano → "¡Hola!". Levanta una mano → "¡Te sigo!" y camina; dos manos → "Me detengo".
4. "Lumina, ¿dónde está el multímetro?" (enséñaselo antes) → contesta cuándo y dónde lo vio.
5. Si las ruedas funcionan: una caja enfrente en Explorar → frena y busca otro camino.

**Si no hay ruedas:** la demo es igual sin moverse (ver, nombrar, gestos, memoria, el público en su teléfono). Dilo así:
"Hoy el carrito no se mueve porque cambiamos una tarjeta de control; lo que ven es el cerebro que lo guía."

## 9. Cierre (~15 s)
"Transporte autónomo con inventario incluido, por menos que el robot más barato. Hecho en Chihuahua. Sea nuestro socio:
$355,000 por el 15 % de Aether. ¿Preguntas?"

## Preguntas probables (respuestas cortas y honestas)
| Pregunta | Respuesta |
|---|---|
| ¿Ya funciona la torre? | En integración: se quemaron los drivers esta semana. La visión, el conteo y el movimiento ya los vieron. |
| ¿Cómo sabe dónde está? | Odometría de las ruedas y brújula; en planta se suman marcadores ArUco para localización. |
| ¿Es seguro? | Paro de emergencia físico, frena solo si pierde la cámara o la conexión, y detección reactiva con profundidad. La certificación con escáner está en el pedido. |
| ¿Por qué tan barato? | Componentes comerciales, visión propia y equipo local; el margen ya incluye garantía y desarrollo. |
| ¿Qué reconoce? | Lo que se le enseñe: objetos comunes, una lista del laboratorio sin reentrenar, y piezas del cliente con su propio modelo (buena/scrap). |
| ¿Y si se cae la red? | El carrito se detiene solo; el control y la visión corren en el carrito. |
