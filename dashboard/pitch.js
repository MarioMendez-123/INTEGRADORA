// Pitch para inversionistas: 8 láminas, 5 minutos. /pitch.html?lang=es|en, o dentro de
// Lumina con /robot.html?intro=1&deck=pitch. El motor (flechas, música, doble clic final)
// es el de slides.js; aquí solo va la baraja. Lo estimado se rotula en la propia lámina.
// El producto es el CARRITO; la banda es el proceso de manufactura del cliente, no se vende.

// Música del pitch (slides.js la usa en vez de fondo_tech.wav). Pista para presentación a puerta cerrada.
window.AETHER_MUSIC = "/assets/pitch_musica.mp3"; // «Jack It Up» armada a 275 s

// Las láminas las cambia SOLO el clicker (Mario, 29 nov: con reloj se adelantan si uno se traba).
// La música arranca desde el principio cuando robot.html abre las láminas y suena una sola vez.
addEventListener("message", (e) => {
  if (e.origin !== location.origin || e.data?.type !== "aether-slides-start") return;
  music.loop = false; // definidos en slides.js
  music.currentTime = 0;
});

// ── Números: todo sale de aquí; cambiar un dato recalcula costo, margen y la petición. ──
const N = {
  materiales: 25100, // Costos_Carrito_20.xlsx: $23,680 gastado real del carrito + ~$1,400 por comprar
  armado: 80 * 150, // armado, impresión, cableado y firmware: 80 h × $150/h (estimado)
  instalacion: 32 * 150 + 1000, // en la planta del cliente: rutas, ArUco, entrenar sus piezas + traslado (estimado)
  desarrollo: 108000 / 10, // 1,440 h × $75 repartidas entre las primeras 10 unidades
  precio: 119000,
  garantia: 0.08, // reserva sobre el precio
  operadorMes: 12000 * 1.35, // sueldo + carga social, un turno (estimado)
  amrEco: 10000 * 18, // carrito autónomo comercial más barato encontrado: US$9,999 ≈ US$10k, a 18 MXN/USD
  pilotos: 5,
  certificacion: 80000,
  ventas: 60000,
  participacion: 0.15, // lo que ofrecemos al abrir (tope en la negociación: 20 %), acciones de voto limitado
  lanzamiento: 95000, // precio de los primeros 5 carritos
  soporteA1: 90000, // planes de soporte cobrados en el año 1 (estimado)
};
N.reserva = N.precio * N.garantia;
N.costo = N.materiales + N.armado + N.instalacion + N.desarrollo + N.reserva;
N.margen = N.precio - N.costo;
N.margenPct = (N.margen / N.precio) * 100;
N.payback = N.precio / N.operadorMes;
N.veces = N.amrEco / N.precio;
// Un piloto cuesta materiales, armado e instalación (sin desarrollo ni garantía); redondeado para que la suma cuadre a la vista.
N.pilotosTotal = Math.ceil((N.pilotos * (N.materiales + N.armado + N.instalacion)) / 5000) * 5000;
N.pedido = N.pilotosTotal + N.certificacion + N.ventas;
N.valuacion = N.pedido / N.participacion; // después de la inversión
N.pct = Math.round(N.participacion * 100);
N.ingresoA1 = N.pilotos * N.lanzamiento + (10 - N.pilotos) * N.precio + N.soporteA1; // 10 carritos el año 1
console.assert(Math.round(N.costo) === 63220 && N.pedido === 355000 && Math.round(N.valuacion) === 2366667 && N.ingresoA1 === 1160000, "Aether pitch: los números cambiaron; revisa las láminas.", N);

const mx = (v) => "$" + Math.round(v).toLocaleString("en-US");
const PTS = [[150, 0], [280, 75], [280, 225], [150, 300], [20, 225], [20, 75]];

/** Logo que se dibuja solo: hexágono, rayos, nodos, núcleo que late y pulsos que salen del centro. */
const logoAnim = (size, cls = "") => `<svg class="logo-anim ${cls}" viewBox="-50 -50 400 400" width="${size}" height="${size}" aria-label="Aether">
  <circle class="orbit" cx="150" cy="150" r="190" pathLength="1"/>
  <polygon class="hex" pathLength="1" points="${PTS.join(" ")}"/>
  ${PTS.map(([x, y], k) => `<line class="spoke" style="--k:${k}" pathLength="1" x1="150" y1="150" x2="${x}" y2="${y}"/><line class="pulse" style="--k:${k}" pathLength="1" x1="150" y1="150" x2="${x}" y2="${y}"/><circle class="node" style="--k:${k}" cx="${x}" cy="${y}" r="11"/>`).join("")}
  <circle class="core" cx="150" cy="150" r="21"/></svg>`;

/** Número que cuenta desde 0 al entrar la lámina (lo arranca el observador de abajo). */
const count = (to, { pre = "$", suf = "", dec = 0, delay = 300 } = {}) => `<span class="count" data-to="${to}" data-pre="${pre}" data-suf="${suf}" data-dec="${dec}" data-delay="${delay}">${pre}0${suf}</span>`;
const kpi = (head, value, sub, i, cls = "") => `<div class="kpi a ${cls}" style="--i:${i}"><h4>${head}</h4><div class="v">${value}</div><div class="s">${sub}</div></div>`;
const est = (txt) => `<div class="est a" style="--i:9">${txt}</div>`;

// ── Lámina 3: un viaje del carrito (recoge → navega → cuenta → entrega). ──
const flow = () => {
  const st = [
    [0, T("Picks up", "Recoge"), T("6 fixtures per trip", "6 fixtures por viaje")],
    [470, T("Drives", "Navega"), T("waypoints + ArUco", "rutas + ArUco")],
    [940, T("Counts", "Cuenta"), T("camera + QR", "cámara + QR")],
    [1410, T("Delivers", "Entrega"), T("and logs it", "y lo registra")],
  ];
  return `<svg class="flow a" style="--i:1" viewBox="0 0 1700 270">
    <rect x="0" y="150" width="1700" height="16" rx="8" class="belt"/>
    ${st.map(([x, t, s], k) => `<g class="stn" style="--k:${k}"><rect x="${x}" y="0" width="290" height="110" rx="12"/><text x="${x + 145}" y="50" class="t">${t}</text><text x="${x + 145}" y="86" class="s">${s}</text></g>`).join("")}
    <rect class="scan" x="1030" y="112" width="110" height="80" rx="6"/>
    <g class="cart"><rect x="111" y="112" width="68" height="34" rx="6"/><circle cx="127" cy="152" r="7"/><circle cx="163" cy="152" r="7"/></g>
    <text x="1085" y="250" class="s okl">✓ ${T("counted", "contado")}</text>
  </svg>`;
};

// ── Lámina 4: inversión para el cliente, barras que crecen. ──
const compareBars = () => {
  const rows = [
    [T("Cheapest autonomous cart (US$9,999)", "Carrito autónomo más barato (US$9,999)"), N.amrEco, T("one-time, in dollars", "pago único, en dólares"), "c-com"],
    [T("Manual (1 operator per shift, 12 months)", "Manual (1 operador por turno, 12 meses)"), N.operadorMes * 12, T("every year", "cada año"), "c-man"],
    [T("Aether cart", "Carrito Aether"), N.precio, T("one-time, in pesos", "pago único, en pesos"), "c-ae"],
  ];
  return `<div class="hbars a" style="--i:1">${rows.map(([k, v, s, c], i) => `<div class="hb ${c}"><div class="lab"><b>${k}</b><span>${s}</span></div><div class="track"><i style="--w:${(v / (N.operadorMes * 12)) * 100}%;--d:${0.3 + i * 0.25}s"></i></div><div class="num">${count(Math.round(v), { delay: 300 + i * 250 })}</div></div>`).join("")}</div>`;
};

// ── Lámina 6: el costo se apila y se compara con el precio. ──
const costStack = () => {
  const parts = [
    [T("Materials (real spreadsheet)", "Materiales (Excel real)"), N.materiales, "#ff4757"],
    [T("Build*", "Armado*"), N.armado, "#3ddc97"],
    [T("Install*", "Instalación*"), N.instalacion, "#e0a64a"],
    [T("Development", "Desarrollo"), N.desarrollo, "#b3122e"],
    [T("Warranty 8 %", "Garantía 8 %"), N.reserva, "#8b93ad"],
  ];
  let acc = 0;
  return `<div class="stack a" style="--i:1">
    <div class="srow"><span class="sl">${T("Unit cost", "Costo unitario")}</span><div class="strack">${parts.map(([, v, c], k) => { const seg = `<i style="left:${(acc / N.precio) * 100}%;width:${(v / N.precio) * 100}%;background:${c};--d:${0.3 + k * 0.22}s"></i>`; acc += v; return seg; }).join("")}</div><span class="sv">${count(Math.round(N.costo), { delay: 400 })}</span></div>
    <div class="srow"><span class="sl">${T("Sale price", "Precio de venta")}</span><div class="strack"><i class="price" style="left:0;width:100%;--d:1.5s"></i><i class="gap" style="left:${(N.costo / N.precio) * 100}%;width:${(N.margen / N.precio) * 100}%;--d:2.1s"><em>${T("gross margin", "margen bruto")}</em></i></div><span class="sv">${count(N.precio, { delay: 1500 })}</span></div>
    <div class="legend2">${parts.map(([k, v, c]) => `<span><i style="background:${c}"></i>${k} <b>${mx(v)}</b></span>`).join("")}</div>
  </div>`;
};

// ── Lámina 7: en qué se usa la inversión, dona que se dibuja. ──
const donut = () => {
  const segs = [
    [T(`${N.pilotos} pilot carts, installed`, `${N.pilotos} carritos piloto, instalados`), N.pilotosTotal, "#ff4757"],
    [T("Safety scanner and certification", "Escáner de seguridad y certificación"), N.certificacion, "#3ddc97"],
    [T("Sales and demos", "Ventas y demos"), N.ventas, "#e0a64a"],
  ];
  const tot = segs.reduce((a, [, v]) => a + v, 0);
  let start = 0;
  return `<div class="donut a" style="--i:1"><svg viewBox="0 0 400 400">${segs.map(([, v, c], k) => { const p = (v / tot) * 100; const el = `<circle cx="200" cy="200" r="150" pathLength="100" style="stroke:${c};stroke-dasharray:${p - 0.6} ${100 - p + 0.6};stroke-dashoffset:${-start};--d:${0.3 + k * 0.45}s"/>`; start += p; return el; }).join("")}</svg>
    <div class="dc"><div class="v">${count(N.pedido, { delay: 300 })}</div><div class="s">MXN</div></div></div>
    <div class="dleg">${segs.map(([k, v, c], i) => `<div class="a" style="--i:${3 + i}"><i style="background:${c}"></i><b>${mx(v)}</b><span>${k}</span></div>`).join("")}</div>`;
};

window.AETHER_DECK = () => [
  // 1 · Portada
  { by: "Aether", html: () => `<div class="slide cover">
      <div class="cover-logo">${logoAnim(560)}</div>
      <div class="cover-txt">
        <div class="wm">AETHER</div>
        <div class="sub a" style="--i:14">Industrial Systems</div>
        <div class="hook a" style="--i:17">${T("An autonomous cart that moves, counts and logs every part. <em>No matter the shift.</em>", "Un carrito autónomo que mueve, cuenta y registra cada pieza. <em>Sin depender del turno.</em>")}</div>
        <div class="team">${[
          ["Mario Méndez", T("Software and vision", "Software y visión")],
          ["Isaac Torres", T("Mechanical design", "Diseño mecánico")],
          ["David Garnica", T("Assembly and electronics", "Ensamble y electrónica")],
          ["Pedro Pallares", T("Pneumatics", "Neumática")],
          ["Uriel Rivero", T("PLC communication", "Comunicación con PLC")],
          ["Emmanuel Martínez", T("HMI", "Interfaz HMI")],
        ].map(([n, r], k) => `<div class="a" style="--i:${20 + k}"><b>${n}</b><span>${r}</span></div>`).join("")}</div>
      </div></div>` },

  // 2 · Problema
  { sec: T("The problem", "El problema"), by: "Aether", title: T("Someone walks all day <em>moving and counting parts by hand</em>", "Alguien camina todo el día <em>moviendo y contando piezas a mano</em>"),
    body: () => `<div class="prob">
      <div class="hero a" style="--i:1"><span class="n">${T("ONE OPERATOR, ONE SHIFT", "UN OPERADOR, UN TURNO")}</span><div class="v">${count(N.operadorMes)}</div><div class="s">${T("MXN per month, only to carry and count parts*", "MXN al mes, solo para cargar y contar piezas*")}</div><div class="v2">${count(N.operadorMes * 12, { delay: 900 })} <small>${T("per year", "al año")}</small></div></div>
      <div class="cards c1">${card(T("Who has it", "Quién lo tiene"), T("SMEs and Tier 2–3 auto-part suppliers in Chihuahua that move material between stations by hand.", "PyMEs y proveedores Tier 2 y 3 de autopartes en Chihuahua que mueven material entre estaciones a mano."), 2, "01")}${card(T("What it costs", "Qué cuesta"), T("Hours walking instead of producing, and a hand count that piles up errors.", "Horas caminando en vez de producir, y un conteo a mano que acumula errores."), 3, "02")}${card(T("If nothing changes", "Si no se resuelve"), T("Stock that doesn't add up, lost parts and stops because material didn't arrive.", "Inventario que no cuadra, piezas perdidas y paros porque el material no llegó."), 4, "03")}</div></div>
      ${est(T("*Estimate: $12,000 salary × 1.35 payroll load. 2026 minimum wage: $315.04/day (CONASAMI).", "*Estimado: sueldo de $12,000 × 1.35 de carga social. Salario mínimo 2026: $315.04 al día (CONASAMI)."))}` },

  // 3 · Solución
  { sec: T("The solution", "La solución"), by: "Aether", title: T("It carries, counts and <em>logs every trip</em>", "Lleva, cuenta y <em>registra cada viaje</em>"),
    body: () => `<div class="sol">${flow()}<div class="solrow">
      ${fig("c348_armado.png", T("The finished cart (3D build sheet)", "El carrito terminado (guía de armado 3D)"), "paper")}
      ${fig("carrito_estructura.jpg", T("The real frame, already built", "La estructura real, ya armada"), "fill")}
      <div class="kpis">${kpi(T("Per trip", "Por viaje"), "6", T("fixtures in the stacking tower", "fixtures en la torre de apilado"), 3)}${kpi(T("Autonomy", "Autonomía"), "~2.4 h", T("24 Ah battery (calculated)", "batería de 24 Ah (calculado)"), 4)}${kpi(T("Traceability", "Trazabilidad"), "100 %", T("of trips logged, never overwritten", "de los viajes en bitácora, sin sobrescribir"), 5)}${kpi(T("Live demo", "Demo en vivo"), `<span class="dot"></span>${T("LIVE", "EN VIVO")}`, T("Lumina counted you with the cart's same vision", "Lumina los contó con la misma visión del carrito"), 6, "live")}</div></div></div>` },

  // 4 · Competencia
  { sec: T("What it already does", "Lo que ya hace"), by: "Aether", title: T("It sees, understands, remembers <em>and follows you</em>", "Ve, entiende, recuerda <em>y te sigue</em>"),
    body: () => `<div class="cards c3 feat">${[
      [T("LIVE", "EN VIVO"), T("Vision on board", "Visión a bordo"), T("4 neural networks at once on the Jetson: 11–12 frames per second, no internet.", "4 redes neuronales a la vez en la Jetson: 11–12 cuadros por segundo, sin internet.")],
      [T("QUALITY", "CALIDAD"), T("Judges every part", "Juzga cada pieza"), T("Our own model, trained with photos of our belt: good part or scrap.", "Modelo propio, entrenado con fotos de nuestra banda: pieza buena o scrap.")],
      [T("NO TRAINING", "SIN ENTRENAR"), T("Names the lab", "Nombra el laboratorio"), T("We type a list and it finds whiteboard, extinguisher, robot arm, minisplit…", "Le escribimos una lista y encuentra pizarrón, extintor, brazo robótico, minisplit…")],
      [T("1 CAMERA", "1 CÁMARA"), T("Measures distance", "Mide distancias"), T("Calibrated with a tape: 1 m reads 1.00 m. Reactive obstacle detection under 0.55 m.", "Calibrada con cinta: a 1 m mide 1.00 m. Detección reactiva de obstáculos a menos de 0.55 m.")],
      [T("GESTURES", "GESTOS"), T("Obeys your body", "Obedece tu cuerpo"), T("Wave: it greets you. One hand up: it follows you. Both hands: it stops.", "Saludas: te saluda. Una mano arriba: te sigue. Las dos manos: se detiene.")],
      [T("FOLLOW", "SEGUIR"), T("Follows a person", "Sigue a una persona"), T("It locks onto one person in the crowd and steers to keep them centered, ~1 m away.", "Fija a una persona entre la gente y calcula el giro y el avance para seguirla a ~1 m.")],
      [T("MEMORY", "MEMORIA"), T("Remembers what it saw", "Recuerda lo que vio"), T("“Where did you see the extinguisher?” → “3 minutes ago, ahead of me.”", "«¿Dónde viste el extintor?» → «Hace 3 minutos, enfrente de mí».")],
      [T("VOICE", "VOZ"), T("Lumina", "Lumina"), T("Spanish voice without internet: takes orders and narrates what the cart sees.", "Voz en español sin internet: recibe órdenes y narra lo que ve el carrito.")],
      [T("ANY SCREEN", "CUALQUIER PANTALLA"), T("Seen from any phone", "Se ve desde cualquier teléfono"), T("A QR code: everyone sees what the cart sees, live.", "Con un QR, todos ven en vivo lo que ve el carrito.")],
    ].map(([n, h, t], k) => card(h, t, 1 + k * 0.5, n)).join("")}</div>` },

  { sec: "Lumina", by: "Aether", title: T("The voice of the cart: <em>you talk, it obeys</em>", "La voz del carrito: <em>le hablas y obedece</em>"),
    body: () => `<div class="cards c3 feat">${[
      [T("WAKE WORD", "SU NOMBRE"), T("Wakes up with “Lumina”", "Despierta con «Lumina»"), T("The rest of the time it listens quietly and never interrupts the team.", "El resto del tiempo escucha en silencio y no interrumpe al equipo.")],
      [T("OFFLINE", "SIN INTERNET"), T("Speech on the computer", "Voz en el propio equipo"), T("Speech recognition runs locally: it works on a plant floor with no network.", "El reconocimiento de voz corre en el equipo: funciona en una planta sin red.")],
      [T("VISION", "VISIÓN"), T("Counts the audience", "Cuenta al público"), T("When it woke up it counted you with the cart's own camera.", "Al despertar los contó con la cámara del propio carrito.")],
      [T("3D", "3D"), T("Shows the cart inside out", "Enseña el carrito por dentro"), T("“Show them who you are”: the assembled cart and its interior, layer by layer.", "«Muéstrales quién eres»: el carrito armado y su interior, capa por capa.")],
      [T("COMMANDS", "ÓRDENES"), T("Drives the cart by voice", "Manda al carrito por voz"), T("“Follow me”, “what do you see?”, “where is the extinguisher?”: the order reaches the Jetson.", "«Sígueme», «¿qué ves?», «¿dónde está el extintor?»: la orden llega a la Jetson.")],
      [T("NARRATES", "NARRA"), T("Says what the cart sees", "Dice lo que ve el carrito"), T("Every new object or gesture becomes a sentence, spoken aloud.", "Cada objeto o gesto nuevo se vuelve una frase dicha en voz alta.")],
    ].map(([n, h, t], k) => card(h, t, 1 + k * 0.5, n)).join("")}</div>` },

  { sec: T("Inside", "Por dentro"), by: "Aether", title: T("How the cart <em>is built</em>", "Cómo está <em>hecho el carrito</em>"),
    body: () => `<div class="cards c3 feat">${[
      [T("BRAIN", "CEREBRO"), "Jetson Orin Nano Super", T("Runs vision with TensorRT: 16 frames per second, measured today.", "Corre la visión con TensorRT: 16 cuadros por segundo, medido hoy.")],
      [T("EYES", "OJOS"), T("One 1080p camera", "Una cámara 1080p"), T("Objects, people, gestures and distance, all from the same image.", "Objetos, personas, gestos y distancia, todo de la misma imagen.")],
      [T("MUSCLE", "MÚSCULO"), T("ESP32 + M0601 wheels", "ESP32 + ruedas M0601"), T("Real-time control over RS485; the Jetson sends speeds, the ESP32 drives.", "Control en tiempo real por RS485: la Jetson manda velocidades y el ESP32 maneja.")],
      [T("TOWER", "TORRE"), T("Stacking tower", "Torre de apilado"), T("Lead screws, pusher and a hook: 6 fixtures per trip.", "Husillos, empujador y uña: 6 fixtures por viaje.")],
      [T("SAFETY", "SEGURIDAD"), T("Stops on its own", "Se detiene solo"), T("Physical e-stop, and it brakes if it loses the camera or the connection.", "Paro de emergencia físico, y frena si pierde la cámara o la conexión.")],
      [T("TRACEABILITY", "TRAZABILIDAD"), T("Logs every trip", "Registra cada viaje"), T("Each trip and each part is written down and never overwritten.", "Cada viaje y cada pieza quedan anotados y nunca se sobrescriben.")],
    ].map(([n, h, t], k) => card(h, t, 1 + k * 0.5, n)).join("")}</div>` },

  { sec: T("Live demo", "Demo en vivo"), by: "Aether", title: T("See it <em>right now</em>", "Véanlo <em>ahora mismo</em>"),
    body: () => `<div class="demo">
      <div class="qrbox a" style="--i:1"><img src="/vivo/qr.svg" alt="QR" onerror="this.parentElement.classList.add('sinqr')"><span>${T("Scan it: see what the cart sees", "Escanéalo: ve lo que ve el carrito")}</span></div>
      <div class="cmds">${[
        ["“Lumina, activa Vivo”", T("It wakes up, looks at you and obeys gestures", "Despierta, te mira y obedece gestos")],
        ["“Lumina, ¿qué ves?”", T("It describes the room", "Describe lo que hay en la sala")],
        ["“Lumina, sígueme”", T("It follows the person who asked", "Sigue a quien se lo pidió")],
        ["“Lumina, ¿dónde está el extintor?”", T("It answers from memory", "Responde con su memoria")],
        ["“Lumina, apaga Vivo”", T("Everything still", "Todo quieto")],
      ].map(([c, d], k) => `<div class="cmd a" style="--i:${2 + k}"><b>${c}</b><span>${d}</span></div>`).join("")}</div></div>` },

  { sec: T("Competition", "Competencia"), by: "Aether", title: T("Cheaper than the cheapest robot, <em>and it counts</em>", "Más barato que el robot más barato, <em>y además cuenta</em>"),
    body: () => `<div class="comp">${compareBars()}
      <table class="vs3 a" style="--i:3"><tr><th></th><th>${T("Manual", "Manual")}</th><th>${T("Commercial AMR", "Robot comercial")}</th><th>Aether</th></tr>
        <tr><td class="k">${T("Inventory", "Inventario")}</td><td>${T("Counted by hand", "Se cuenta a mano")}</td><td>${T("Usually transport only", "Normalmente solo transporta")}</td><td>${T("Counts and logs what it carries", "Cuenta y registra lo que lleva")}</td></tr>
        <tr><td class="k">${T("Safety", "Seguridad")}</td><td>—</td><td>${T("Certified laser scanner", "Escáner láser certificado")}</td><td>${T("E-stop and reactive obstacle detection; certification is part of the ask", "Paro de emergencia y detección reactiva; la certificación va en lo que pedimos")}</td></tr>
        <tr><td class="k">${T("Service", "Servicio")}</td><td>—</td><td>${T("Integrator, in USD", "Integrador, en dólares")}</td><td>${T("Local team, in pesos", "Equipo local, en pesos")}</td></tr></table>
      <div class="badge a" style="--i:5">${count(N.veces, { pre: "", suf: "×", dec: 1, delay: 1200 })}<span>${T("cheaper than the cheapest commercial cart", "más barato que el carrito comercial más barato")}</span></div></div>
      ${est(T("Public references, not quotes: typical AMRs US$15,000–80,000 (Qviro 2025); autonomous carts from US$9,999 (ML Technologies MARC); 18 MXN/USD.", "Referencias públicas, no cotizaciones: robots autónomos típicos US$15,000–80,000 (Qviro 2025); carritos autónomos desde US$9,999 (MARC de ML Technologies); 18 MXN/USD."))}` },

  // 5 · Mercado
  { sec: T("Market", "Mercado"), by: "Aether", title: T("Who buys it and <em>how it reaches them</em>", "Quién lo compra y <em>cómo le llega</em>"),
    body: () => `<div class="mkt">
      <div class="ideal a" style="--i:1"><div class="radar"><i></i><i></i><i></i><b></b></div><span class="n">${T("IDEAL CUSTOMER", "CLIENTE IDEAL")}</span><h3>${T("Manufacturing SME or Tier 2–3 auto-part supplier", "PyME manufacturera o proveedor Tier 2 y 3 de autopartes")}</h3><ul><li>${T("20 to 200 employees", "20 a 200 empleados")}</li><li>${T("Chihuahua and Ciudad Juárez", "Chihuahua y Ciudad Juárez")}</li><li>${T("Material moved and counted by hand", "Material que se mueve y se cuenta a mano")}</li></ul></div>
      <div class="chan">${[
        [T("Direct sale", "Venta directa"), T("Demo at the plant: the cart works on their own line", "Demo en la planta: el carrito trabaja en su propia línea")],
        [T("Industrial clusters", "Clústeres industriales"), T("Manufacturing associations of the region", "Asociaciones de manufactura de la región")],
        [T("Local integrators", "Integradores locales"), T("They install, we supply and support", "Ellos instalan, nosotros surtimos y damos soporte")],
      ].map(([h, p], k) => `<div class="step a" style="--i:${2 + k}"><span>${k + 1}</span><div><h3>${h}</h3><p>${p}</p></div></div>`).join("")}</div>
      <div class="goal a" style="--i:6"><span class="n">${T("YEAR 1 GOAL · ESTIMATE", "META AÑO 1 · ESTIMACIÓN")}</span><div class="v">${count(N.pilotos, { pre: "" })} → ${count(10, { pre: "", delay: 900 })}</div><div class="s">${T("pilots → carts sold", "pilotos → carritos vendidos")}</div><div class="v2">${count(N.ingresoA1, { delay: 1300 })}</div><div class="s">${T("MXN revenue, estimate", "MXN de ingreso, estimación")}</div></div></div>` },

  // 6 · Números
  { sec: T("Numbers", "Números"), by: "Aether", title: T("Counting everything, each cart leaves <em>~47 % gross margin</em>", "Contando todo, cada carrito deja <em>~47 % de margen bruto</em>"),
    body: () => `<div class="nums">${costStack()}<div class="kpis k4">${kpi(T("Unit cost", "Costo unitario"), mx(N.costo), T("everything included, installed", "todo incluido, instalado"), 3)}${kpi(T("Sale price", "Precio de venta"), mx(N.precio), T("MXN + VAT", "MXN + IVA"), 4)}${kpi(T("Gross margin", "Margen bruto"), count(N.margenPct, { pre: "", suf: " %", dec: 1, delay: 2100 }), mx(N.margen) + T(" per cart", " por carrito"), 5, "hl")}${kpi(T("Customer payback", "El cliente recupera"), count(N.payback, { pre: "", suf: T(" mo", " meses"), dec: 1, delay: 2400 }), T("if it frees one operator shift", "si libera un turno de operador"), 6)}</div></div>
      ${est(T("Estimate. Materials: real spending in the team's spreadsheet ($23,680) + what is still to buy. *Build 80 h × $150; install 32 h × $150 + travel. Development: 1,440 h × $75 spread over the first 10 carts. Server: the customer's PC.", "Estimación. Materiales: gasto real del Excel del equipo ($23,680) + lo que falta comprar. *Armado 80 h × $150; instalación 32 h × $150 + traslado. Desarrollo: 1,440 h × $75 repartidas entre los primeros 10 carritos. Servidor: la PC del cliente."))}` },

  // 7 · Lo que pedimos
  { sec: T("The ask", "Lo que pedimos"), by: "Aether", title: T(`${mx(N.pedido)} for <em>${N.pct} % of Aether</em>`, `${mx(N.pedido)} a cambio del <em>${N.pct} % de Aether</em>`),
    body: () => `<div class="ask"><div class="askl"><span class="n a" style="--i:0">${T("WE ASK", "PEDIMOS")}</span>${donut()}</div>
      <div class="askr"><span class="n a" style="--i:5">${T("WE OFFER", "OFRECEMOS")}</span>${card(T(`${N.pct} % of the company`, `El ${N.pct} % de la empresa`), T(`Limited-vote shares. Valuation ${mx(N.valuacion)} after the investment (${mx(N.valuacion - N.pedido)} before).`, `Acciones de voto limitado. Valuación de ${mx(N.valuacion)} después de invertir (${mx(N.valuacion - N.pedido)} antes).`), 6, "01")}${card(T("Observer seat and monthly report", "Observador y un informe al mes"), T("Sales, carts installed and use of the money, every month.", "Ventas, carritos instalados y uso del dinero, cada mes."), 7, "02")}${card(T("Three ways out", "Tres formas de recuperar"), T("Dividends from year 3, founders' buy-back at 3× in year 4, or sale to an integrator.", "Dividendos desde el año 3, recompra de los fundadores a 3 veces en el año 4, o venta a un integrador."), 8, "03")}</div></div>` },

  // 8 · Cierre
  { end: true, by: "Aether", html: () => `<div class="slide close">
      ${logoAnim(300, "small")}
      <div class="big a" style="--i:6">${T("Autonomous transport <em>with inventory included</em>, for less than the cheapest robot. Made in Chihuahua.", "Transporte autónomo <em>con inventario incluido</em>, por menos que el robot más barato. Hecho en Chihuahua.")}</div>
      <div class="cta a" style="--i:9">${T(`Be our partner: ${mx(N.pedido)} for ${N.pct} % of Aether.`, `Sea nuestro socio: ${mx(N.pedido)} por el ${N.pct} % de Aether.`)}</div>
      <div class="qa a" style="--i:12">${T("Questions?", "¿Preguntas?")}</div></div>` },
];

// Contadores: cada vez que slides.js pinta una lámina, sus números corren de 0 a su valor.
const ease = (t) => 1 - Math.pow(1 - t, 3);
new MutationObserver(() => {
  document.querySelectorAll("#stage .count").forEach((el) => {
    const to = +el.dataset.to, dec = +el.dataset.dec, { pre, suf } = el.dataset;
    const fmt = (v) => pre + v.toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec }) + suf;
    const t0 = performance.now() + +el.dataset.delay, dur = 1400;
    const tick = (now) => {
      if (!el.isConnected) return;
      const t = Math.min(1, Math.max(0, (now - t0) / dur));
      el.textContent = fmt(to * ease(t));
      if (t < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}).observe(document.getElementById("stage"), { childList: true });
