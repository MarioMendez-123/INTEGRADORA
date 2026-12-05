"""Genera gpio_esp32.html (y con --png, gpio_esp32.png): GPIO del ESP32 del carrito y de dónde sale cada voltaje.

Fuentes: firmware/motor_control/src/main.cpp, jetson_implementacion/CONEXIONES_VERIFICADAS.md (3-dic-2026),
jetson_implementacion/referencia/conexiones_3.21.md y netlist rev. 3.29. Si cambia un pin, cámbialo aquí y vuelve a correr:

    python docs/hardware/gpio_esp32/generar.py --png
"""

import sys
from html import escape
from pathlib import Path

AQUI = Path(__file__).resolve().parent
W = 2400
V = {"18": "#c92a2a", "12": "#e8590c", "5": "#e0a100", "3.3": "#d6336c", "sig": "#1c7ed6", "in": "#2b8a3e"}
OK, FALTA = "ok", "falta"

# (título, estado, [(gpio, sentido, señal)], [líneas])   sentido: ">" sale del ESP32, "<" entra
IZQ = [
    ("Bus de las ruedas (RS485)", OK,
     [("GPIO 17", ">", "TX → DI"), ("GPIO 4", ">", "DE+RE"), ("GPIO 16", "<", "RX ← LV1")],
     ["MAX485: VCC 5 V (J2). DI acepta los 3.3 V del ESP32 directo.",
      "RO sale a 5 V → convertidor HV1→LV1 (HV 5 V · LV 3.3 V) → GPIO 16.",
      "A / B / GND → J3 → los 2 M0601 en el mismo bus (115200).",
      "M0601 izquierdo = ID 2 · derecho = ID 1 · 18 V del step-up."]),
    ("Paro de emergencia (lectura)", OK,
     [("GPIO 34", "<", "ADC")],
     ["J13 PARO (entrada del step-up) → 100 kΩ → 20 kΩ ‖ 100 nF → GND.",
      "Suelto ≈ 2.0 V · apretado ≈ 0.14 V → FALLA y motores en 0."]),
    ("Voltaje de la batería (lectura)", FALTA,
     [("GPIO 39", "<", "ADC ×6")],
     ["J2 +12V AUX → 100 kΩ / 20 kΩ ‖ 100 nF → GPIO 39 (V = lectura × 6).",
      "Hoy +12V AUX está desconectado: metía 12 V a la lógica (27-nov)."]),
    ("Bus I²C · J5 (3.3 V del ESP32)", FALTA,
     [("GPIO 21", ">", "SDA"), ("GPIO 22", ">", "SCL")],
     ["BNO055 (brújula), dirección 0x28. VCC 3.3 V.",
      "4 × VL53L0X (distancia). VCC 3.3 V.",
      "Pila 0x29 · frontal 0x30 · izquierdo 0x31 · derecho 0x32."]),
    ("XSHUT de los VL53L0X · J6", FALTA,
     [("GPIO 32", ">", "frontal"), ("GPIO 33", ">", "izquierdo"), ("GPIO 15", ">", "derecho")],
     ["En 0 apaga su sensor: así cada uno recibe su dirección al arrancar.",
      "El frontal da el reflejo de freno a 40 cm.",
      "GPIO 15 es pin de arranque: el pull-up del sensor lo deja en alto."]),
]
DER = [
    ("Elevador · 2 NEMA 17 · cero manual", FALTA,
     [("GPIO 25", ">", "STEP"), ("GPIO 26", ">", "DIR")],
     ["A4988 #1 → J7 (izquierdo) · A4988 #2 → J8 (derecho).",
      "STEP y DIR compartidos: los dos husillos dan los mismos pasos.",
      "Cada A4988: VMOT 12 V (J1) + 100 µF · VDD 3.3 V del ESP32.",
      "Micropaso 1/16 (3200 pasos/vuelta) · RESET y SLEEP puenteados."]),
    ("Empujador · 1 NEMA 17", FALTA,
     [("GPIO 27", ">", "STEP"), ("GPIO 14", ">", "DIR")],
     ["A4988 #3 → J9. Mismo VMOT 12 V y VDD 3.3 V."]),
    ("ENABLE de los 3 A4988", FALTA,
     [("GPIO 13", ">", "ENABLE")],
     ["0 = con fuerza · 1 = sueltos. Un pin para los tres.",
      "10 kΩ a 3.3 V: quedan sueltos mientras arranca el ESP32."]),
    ("Uña · servo MG90S · J11", FALTA,
     [("GPIO 5", ">", "PWM")],
     ["5 V del XL4005 (J2), nunca del ESP32 · capacitor de 100 µF."]),
]

BOX_W, IZQ_X, DER_X, ESP_X, ESP_W = 680, 40, W - 40 - 680, 990, 420
TOP, GAP, PIN_H, LINE_H = 170, 22, 58, 25


def alto(g):
    return max(len(g[2]) * PIN_H + 24, 46 + len(g[3]) * LINE_H + 18)


def caja(x, y, w, h, estado, titulo, lineas, extra=""):
    color = "#2b8a3e" if estado == OK else "#e8a200"
    dash = "" if estado == OK else 'stroke-dasharray="10 6"'
    fondo = "#f1faf3" if estado == OK else "#fffaf0"
    tag = "VERIFICADO" if estado == OK else "FALTA CONECTAR"
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fondo}" stroke="{color}" stroke-width="3" {dash}/>',
         f'<text x="{x + 16}" y="{y + 32}" class="t">{escape(titulo)}</text>',
         f'<text x="{x + w - 14}" y="{y + 30}" class="tag" fill="{color}" text-anchor="end">{tag}</text>']
    for i, l in enumerate(lineas):
        s.append(f'<text x="{x + 16}" y="{y + 62 + i * LINE_H}" class="l">{escape(l)}</text>')
    return "\n".join(s) + extra


def lado(grupos, x_caja, izquierda):
    s, y = [], TOP
    for g in grupos:
        h = alto(g)
        s.append(caja(x_caja, y, BOX_W, h, g[1], g[0], g[3]))
        n = len(g[2])
        for i, (gpio, sentido, senal) in enumerate(g[2]):
            py = y + h * (i + 1) / (n + 1)
            x1, x2 = (x_caja + BOX_W, ESP_X) if izquierda else (ESP_X + ESP_W, x_caja)
            color = V["in"] if sentido == "<" else V["sig"]
            # la flecha apunta hacia donde viaja la señal
            marca = 'marker-end="url(#fl-%s)"' % ("in" if sentido == "<" else "sig")
            a, b = ((x2, x1) if sentido == "<" else (x1, x2)) if izquierda else ((x2, x1) if sentido == "<" else (x1, x2))
            s.append(f'<line x1="{a}" y1="{py}" x2="{b}" y2="{py}" stroke="{color}" stroke-width="3" {marca}/>')
            s.append(f'<text x="{(x1 + x2) / 2}" y="{py - 9}" class="s" text-anchor="middle" fill="{color}">{escape(senal)}</text>')
            px = ESP_X + 12 if izquierda else ESP_X + ESP_W - 12
            s.append(f'<text x="{px}" y="{py + 7}" class="p" text-anchor="{"start" if izquierda else "end"}">{gpio}</text>')
        y += h + GAP
    return s, y


def chip(x, y, v):
    return (f'<rect x="{x}" y="{y}" width="{18 + len(v) * 13}" height="30" rx="15" fill="{V[v.split()[0]]}"/>'
            f'<text x="{x + 9 + len(v) * 6.5}" y="{y + 21}" class="chip" text-anchor="middle">{v} V</text>')


def pbox(x, y, w, h, titulo, lineas, volt=None, estado=OK):
    color = "#495057" if estado == OK else "#e8a200"
    dash = "" if estado == OK else 'stroke-dasharray="10 6"'
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#fff" stroke="{color}" stroke-width="2.5" {dash}/>',
         f'<text x="{x + 14}" y="{y + 28}" class="t2">{escape(titulo)}</text>']
    if volt:
        s.append(chip(x + w - 24 - len(volt) * 13, y + 8, volt))
    for i, l in enumerate(lineas):
        s.append(f'<text x="{x + 14}" y="{y + 54 + i * 23}" class="l2">{escape(l)}</text>')
    return "\n".join(s)


def flecha(pts, v):
    d = " ".join(f"{'M' if i == 0 else 'L'} {x} {y}" for i, (x, y) in enumerate(pts))
    return f'<path d="{d}" fill="none" stroke="{V[v]}" stroke-width="5" marker-end="url(#fl-{v})"/>'


def energia(y0):
    s = [f'<text x="40" y="{y0}" class="h2">Energía: cuánto voltaje necesita cada cosa y cómo le llega</text>']
    r1, r2, r3 = y0 + 40, y0 + 300, y0 + 440
    s.append(pbox(40, r1, 250, 360, "Batería BR-1224", ["Plomo sellado", "12 V · 24 Ah", "", "Rama de lógica ↗", "", "", "", "Rama de motores ↘"], "12"))
    # rama de lógica
    s.append(pbox(340, r1, 170, 100, "Fusible 5 A", ["lógica"]))
    s.append(pbox(550, r1, 180, 100, "KCD1", ["interruptor"]))
    s.append(pbox(790, r1, 260, 100, "XL4005 (bajador)", ["12 V → 5.0–5.1 V"], "5"))
    s.append(pbox(1110, r1, 470, 100, "J2 +5V", ["ESP32 (pin 5V) · MAX485 · convertidor HV", "servo MG90S (5 V directo del XL4005)"], "5"))
    s.append(pbox(1640, r1, 470, 100, "ESP32 3V3 (su regulador)", ["A4988 VDD ×3 · VL53L0X ×4 · BNO055", "convertidor LV · pull-up de ENABLE (10 kΩ)"], "3.3"))
    s += [flecha([(290, r1 + 50), (340, r1 + 50)], "12"), flecha([(510, r1 + 50), (550, r1 + 50)], "12"),
          flecha([(730, r1 + 50), (790, r1 + 50)], "12"), flecha([(1050, r1 + 50), (1110, r1 + 50)], "5"),
          flecha([(1580, r1 + 50), (1640, r1 + 50)], "3.3")]
    # derivaciones de 12 V después del KCD1
    yb = r1 + 135
    s.append(pbox(790, yb, 330, 90, "Paro de emergencia (NC)", ["alimenta la bobina del relé:", "apretado = motores sin energía"], "12"))
    s.append(pbox(1160, yb, 390, 90, "Jetson Orin Nano (plug 5.5×2.5)", ["cable C19 · hoy usa su cargador", "de pared"], "12", FALTA))
    s.append(pbox(1590, yb, 260, 90, "Voltímetro (C24)", ["XL4005 IN+ / IN−"], "12", FALTA))
    s += [flecha([(760, r1 + 50), (760, yb + 45), (790, yb + 45)], "12"),
          f'<path d="M 760 {yb + 45} L 760 {yb + 112} L 1355 {yb + 112} L 1355 {yb + 90}" fill="none" stroke="{V["12"]}" stroke-width="5" marker-end="url(#fl-12)"/>',
          f'<path d="M 1355 {yb + 112} L 1720 {yb + 112} L 1720 {yb + 90}" fill="none" stroke="{V["12"]}" stroke-width="5" marker-end="url(#fl-12)"/>']
    # rama de motores
    s.append(pbox(340, r2, 170, 100, "Fusible 10 A", ["motores", "(plano: 15 A)"]))
    s.append(pbox(550, r2, 250, 100, "Relé COM → NO", ["se abre con el paro"], "12"))
    s.append(pbox(860, r2, 280, 100, "Step-up (elevador)", ["12 V → 18 V", "+ capacitor 1000 µF"], "18"))
    s.append(pbox(1200, r2, 430, 100, "2 × M0601 (ruedas)", ["izq. ID 2 · der. ID 1", "rojo pin 1 = +18 V · negro pin 2 = GND"], "18"))
    s += [flecha([(290, r2 + 50), (340, r2 + 50)], "12"), flecha([(510, r2 + 50), (550, r2 + 50)], "12"),
          flecha([(800, r2 + 50), (860, r2 + 50)], "12"), flecha([(1140, r2 + 50), (1200, r2 + 50)], "18")]
    s.append(pbox(550, r3, 560, 100, "J1 → VMOT de los 3 A4988 → 3 NEMA 17", ["12 V del relé (después del paro) · 100 µF por driver", "decidido 12 V (5-dic); sin finales de carrera"], "12", FALTA))
    s.append(flecha([(675, r2 + 100), (675, r3)], "12"))
    s.append(pbox(1170, r3, 460, 100, "J13 PARO → divisor → GPIO 34", ["se toma a la entrada del step-up (después", "del relé): con el paro apretado cae a 0 V"], "12"))
    s.append(flecha([(830, r2 + 50), (830, r2 + 125), (1400, r2 + 125), (1400, r3)], "12"))
    # tierra y leyenda
    s.append(pbox(1690, r2, 670, 240, "Tierra común (todo regresa aquí)",
                  ["pila − · step-up IN− · XL4005 IN− · relé DC− · J2 GND", "GND del ESP32, MAX485, convertidor y A4988 (lógica)",
                   "El bus RS485 lleva su GND junto con A y B (café).", "", "ESP32 → Jetson: micro-USB solo de datos", "(sin 5 V), /dev/ttyUSB0 a 115200."]))
    return s, r3 + 100


def svg():
    izq, y1 = lado(IZQ, IZQ_X, True)
    der, y2 = lado(DER, DER_X, False)
    esp_y2 = max(y1, y2) + 150
    esp = [f'<rect x="{ESP_X}" y="{TOP - 40}" width="{ESP_W}" height="{esp_y2 - TOP + 40}" rx="18" fill="#1b2a3a"/>',
           f'<text x="{ESP_X + ESP_W / 2}" y="{TOP - 6}" class="esp" text-anchor="middle">ESP32 (38 pines, de cabeza)</text>',
           f'<text x="{ESP_X + ESP_W / 2}" y="{TOP + 20}" class="esp2" text-anchor="middle">firmware motor_control</text>']
    py = esp_y2 - 150
    for i, (a, b, v) in enumerate([("5V", "← J2 (XL4005)", "5"), ("3V3", "→ sensores y lógica", "3.3"),
                                   ("GND", "tierra común", None), ("USB", "→ Jetson (solo datos)", None)]):
        yy = py + 18 + i * 33
        esp.append(f'<text x="{ESP_X + 22}" y="{yy + 22}" class="p">{a}</text>')
        esp.append(f'<text x="{ESP_X + 95}" y="{yy + 22}" class="esp2">{escape(b)}</text>')
        if v:
            esp.append(chip(ESP_X + ESP_W - 100, yy, v))
    en, y_fin = energia(esp_y2 + 70)
    h = y_fin + 90
    defs = "".join(
        f'<marker id="fl-{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
        f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for k, c in V.items())
    leyenda = [
        f'<text x="40" y="58" class="h1">Carrito Aether · GPIO del ESP32 y alimentación</text>',
        f'<text x="40" y="96" class="sub">Pines del firmware motor_control · cableado rev. 3.21 / netlist 3.29 · verificado por la Jetson el 3-dic-2026 · sin finales de carrera (5-dic)</text>',
        f'<rect x="1560" y="40" width="40" height="22" rx="5" fill="#f1faf3" stroke="#2b8a3e" stroke-width="3"/><text x="1610" y="58" class="l">verificado</text>',
        f'<rect x="1760" y="40" width="40" height="22" rx="5" fill="#fffaf0" stroke="#e8a200" stroke-width="3" stroke-dasharray="8 5"/><text x="1810" y="58" class="l">falta conectar</text>',
        f'<line x1="1560" y1="92" x2="1610" y2="92" stroke="{V["sig"]}" stroke-width="3" marker-end="url(#fl-sig)"/><text x="1620" y="99" class="l">sale del ESP32</text>',
        f'<line x1="1800" y1="92" x2="1850" y2="92" stroke="{V["in"]}" stroke-width="3" marker-end="url(#fl-in)"/><text x="1860" y="99" class="l">entra al ESP32</text>',
        f'<text x="40" y="{h - 30}" class="sub">Fuentes: firmware/motor_control/src/main.cpp · jetson_implementacion/CONEXIONES_VERIFICADAS.md · referencia/conexiones_3.21.md. '
        f'Regenerar: python docs/hardware/gpio_esp32/generar.py --png</text>',
    ]
    css = """
    text{font-family:'Segoe UI',Arial,sans-serif;fill:#212529}
    .h1{font-size:40px;font-weight:700} .h2{font-size:30px;font-weight:700} .sub{font-size:19px;fill:#495057}
    .t{font-size:23px;font-weight:700} .t2{font-size:20px;font-weight:700} .tag{font-size:15px;font-weight:700;letter-spacing:1px}
    .l{font-size:18px} .l2{font-size:17px;fill:#343a40} .s{font-size:17px;font-weight:600}
    .p{font-size:20px;font-weight:700;fill:#ffd43b;font-family:Consolas,monospace}
    .esp{font-size:24px;font-weight:700;fill:#fff} .esp2{font-size:17px;fill:#ced4da}
    .chip{font-size:16px;font-weight:700;fill:#fff}
    """
    body = "\n".join(leyenda + esp + izq + der + en)
    return h, (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}">'
               f'<style>{css}</style><defs>{defs}</defs><rect width="{W}" height="{h}" fill="#f8f9fa"/>{body}</svg>')


def main():
    h, s = svg()
    html = AQUI / "gpio_esp32.html"
    html.write_text(f"<!doctype html><meta charset='utf-8'><title>GPIO ESP32 Aether</title><body style='margin:0'>{s}</body>", encoding="utf-8")
    print(html, h)
    if "--png" in sys.argv:  # captura con Chrome sin ventana
        import subprocess
        chrome = next((c for c in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "google-chrome", "chromium")
                       if Path(c).exists() or c[0] != "C"), None)
        subprocess.run([chrome, "--headless=new", "--hide-scrollbars", f"--window-size={W},{h}",
                        f"--screenshot={AQUI / 'gpio_esp32.png'}", html.as_uri()], check=True)


if __name__ == "__main__":
    main()
