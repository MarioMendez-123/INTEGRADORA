#!/usr/bin/env bash
# La Jetson enciende todo Aether sola y avisa por voz cuando está listo.
#
#   bash jetson_implementacion/herramientas/autoarranque.sh instalar    (una sola vez; pide la contraseña de sudo)
#   bash jetson_implementacion/herramientas/autoarranque.sh estado      qué corre, qué falta y las direcciones
#   bash jetson_implementacion/herramientas/autoarranque.sh voz         prueba la bocina
#   bash jetson_implementacion/herramientas/autoarranque.sh reiniciar   vuelve a arrancar todo, con anuncio
#   bash jetson_implementacion/herramientas/autoarranque.sh parar       lo apaga hasta el siguiente encendido
#   bash jetson_implementacion/herramientas/autoarranque.sh quitar      ya no arranca solo
#
# Cuatro servicios de systemd, que además se levantan solos si se caen:
#   aether-simulador (8770, joystick y ESP32) · aether-vivo (8780/8781) · aether-servidor (8443, Lumina) · aether-listo (la voz)
# NINGUNA RUEDA SE MUEVE AL ENCENDER: el simulador arranca en modo "sim" y Vivo en "quieto". Alguien tiene que tocar SÍGUEME
# o elegir "ruedas reales". La celda (Raspberry Pi) es otro equipo: esto no la enciende.
set -u
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$AQUI/../.." && pwd)"
PY="$REPO/backend/.venv/bin/python"
CONF="$HOME/.aether-arranque"          # el código de control vive aquí, fuera del repo (que es público)
TLS="$HOME/.aether-tls"
SERVICIOS="aether-simulador aether-vivo aether-servidor aether-listo"
fallo() { echo "ERROR: $1" >&2; exit 1; }

direcciones() {
  local n c; n="$(hostname)"; c="$(sed -n 's/^AETHER_CODIGO=//p' "$CONF" 2>/dev/null)"
  echo "Direcciones (no cambian aunque cambie la IP; el teléfono o la PC en la misma red):"
  echo "  Vivo       http://$n.local:8780/?c=$c     (con control; sin el ?c=... solo se mira)"
  echo "  Joystick   http://$n.local:8770/control"
  echo "  Lumina     https://$n.local:8443/robot.html"
  echo "Si la red no entiende .local, usa la IP: $(hostname -I)"
}

unidad() { sudo tee "/etc/systemd/system/$1.service" >/dev/null; }

instalar() {
  [ "$(id -u)" -ne 0 ] || fallo "córrelo con tu usuario, sin sudo (él pide la contraseña cuando la necesita)"
  case "$REPO$HOME" in *" "*) fallo "la ruta del repo no puede llevar espacios: $REPO" ;; esac
  [ -x "$PY" ] || fallo "no existe $PY"
  "$PY" -c "import gpiod" 2>/dev/null && fallo "gpiod está instalado en el venv: regla de seguridad, no se sigue"
  ls "$REPO"/edge/vivo/modelos/*.engine >/dev/null 2>&1 || echo "AVISO: no veo modelos TensorRT; la visión tardará más en arrancar"
  [ -e /dev/video0 ] || echo "AVISO: no hay cámara en /dev/video0 ahora mismo"

  if [ ! -f "$CONF" ]; then
    local c=""
    until [[ "$c" =~ ^[0-9]{4}$ ]]; do read -rp "Código de 4 dígitos para mover el carrito desde Vivo (Enter = 2468, el de siempre, que es público): " c || exit 1; c="${c:-2468}"; done
    (umask 077; echo "AETHER_CODIGO=$c" > "$CONF")
  fi
  if [ ! -f "$TLS/cert.pem" ]; then
    mkdir -p "$TLS"
    openssl req -x509 -newkey rsa:2048 -nodes -days 825 -subj "/CN=aether-jetson" -keyout "$TLS/key.pem" -out "$TLS/cert.pem" 2>/dev/null \
      || fallo "no se pudo crear el certificado"
    chmod 600 "$TLS/key.pem"
  fi
  sudo -v || exit 1

  unidad aether-simulador <<FIN
[Unit]
Description=Aether: simulador, joystick y puente con el ESP32 (8770)
StartLimitIntervalSec=0
[Service]
User=$USER
WorkingDirectory=$REPO
ExecStart=$PY -u sim/servidor.py --esp32 /dev/ttyUSB0 --host 0.0.0.0
Restart=always
RestartSec=5
TimeoutStopSec=10
[Install]
WantedBy=multi-user.target
FIN
  unidad aether-vivo <<FIN
[Unit]
Description=Aether Vivo: vision a bordo (8780 y 8781)
After=aether-simulador.service nvpmodel.service
StartLimitIntervalSec=0
[Service]
User=$USER
WorkingDirectory=$REPO
EnvironmentFile=$CONF
Environment=YOLO_AUTOINSTALL=False
# relojes al máximo (se pierden en cada encendido); "+" = como root, "-" = si falla, sigue
ExecStartPre=-+/usr/bin/jetson_clocks
ExecStart=$PY -u edge/vivo/vivo.py --codigo \${AETHER_CODIGO} --cada-lab 4 --cada-prof 3
Restart=always
RestartSec=5
TimeoutStopSec=10
[Install]
WantedBy=multi-user.target
FIN
  # Espera (máximo 4 min) a que Vivo cargue sus modelos: si los dos cargan a la vez se acaba la memoria de la GPU.
  unidad aether-servidor <<FIN
[Unit]
Description=Aether: servidor y Lumina para el telefono (8443)
After=aether-vivo.service
StartLimitIntervalSec=0
[Service]
User=$USER
WorkingDirectory=$REPO/backend
Environment=AETHER_PERCEPTION_AGENT_URL= YOLO_AUTOINSTALL=False
ExecStartPre=-/usr/bin/python3 $AQUI/anunciar.py --esperar-vision 240
ExecStart=$PY -m uvicorn main:app --host 0.0.0.0 --port 8443 --ssl-keyfile $TLS/key.pem --ssl-certfile $TLS/cert.pem
TimeoutStartSec=300
Restart=always
RestartSec=5
TimeoutStopSec=10
[Install]
WantedBy=multi-user.target
FIN
  unidad aether-listo <<FIN
[Unit]
Description=Aether: anuncio por voz de que el sistema esta listo
After=aether-simulador.service aether-vivo.service
[Service]
User=$USER
Environment=XDG_RUNTIME_DIR=/run/user/$(id -u)
ExecStart=/usr/bin/python3 -u $AQUI/anunciar.py
Restart=on-failure
RestartSec=10
[Install]
WantedBy=multi-user.target
FIN

  sudo usermod -aG dialout,video,audio "$USER"   # ESP32, cámara y bocina sin haber entrado al escritorio
  sudo loginctl enable-linger "$USER"      # el audio funciona aunque nadie haya entrado al escritorio
  sudo systemctl daemon-reload
  soltar_puertos
  sudo systemctl enable $SERVICIOS
  sudo systemctl restart $SERVICIOS --no-block
  echo
  echo "Instalado. Está arrancando; cuando termine lo dice por la bocina (la visión tarda en cargar)."
  preparar_wifi
  direcciones
}

# Lo que se haya abierto a mano en tmux ocupa los mismos puertos y la cámara.
soltar_puertos() {
  for s in simulador vivo servidor agente; do tmux kill-session -t "$s" 2>/dev/null; done
  sudo systemctl stop $SERVICIOS 2>/dev/null
  for p in $(ss -ltnp 2>/dev/null | grep -E ':(8770|8780|8781|8443) ' | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u); do kill "$p"; done
  sleep 2
}

# Las redes guardadas deben conectarse al encender, sin que nadie entre al escritorio.
preparar_wifi() {
  local u n clave
  for u in $(nmcli -t -f UUID,TYPE connection show 2>/dev/null | sed -n 's/:802-11-wireless$//p'); do
    n="$(nmcli -g connection.id connection show "$u")"
    sudo nmcli connection modify "$u" connection.autoconnect yes connection.permissions "" || { echo "AVISO: no pude ajustar la red '$n'"; continue; }
    case "$(nmcli -g 802-11-wireless-security.psk-flags connection show "$u")" in
      1*) # la clave está solo en la sesión del escritorio: se guarda en el sistema
        clave="$(nmcli -s -e no -g 802-11-wireless-security.psk connection show "$u" 2>/dev/null)"
        [ -n "$clave" ] || { read -rsp "Contraseña de la red '$n' (Enter para saltarla): " clave; echo; }
        [ -n "$clave" ] || { echo "AVISO: '$n' no se conectará sola"; continue; }
        sudo nmcli connection modify "$u" 802-11-wireless-security.psk-flags 0 802-11-wireless-security.psk "$clave" ;;
    esac
    case "$(nmcli -g 802-1x.password-flags connection show "$u" 2>/dev/null)" in
      1*) echo "AVISO: '$n' (con usuario y contraseña) guarda la clave solo en tu sesión; en Configuración > Wi-Fi elige guardarla para todos los usuarios"; continue ;;
    esac
    echo "Wi-Fi: '$n' se conecta sola al encender"
  done
}

case "${1:-}" in
  instalar) instalar ;;
  estado)
    for s in $SERVICIOS; do printf '%-18s %s\n' "$s" "$(systemctl is-active "$s")"; done
    python3 "$AQUI/anunciar.py" --estado; direcciones
    echo "Para ver por qué falla algo: journalctl -u aether-vivo -n 40" ;;
  voz) XDG_RUNTIME_DIR="/run/user/$(id -u)" python3 "$AQUI/anunciar.py" --probar-voz ;;
  reiniciar) sudo systemctl restart $SERVICIOS --no-block; echo "Reiniciando; avisará por voz." ;;
  parar) sudo systemctl stop $SERVICIOS ;;
  quitar)
    sudo systemctl disable --now $SERVICIOS
    for s in $SERVICIOS; do sudo rm -f "/etc/systemd/system/$s.service"; done
    sudo systemctl daemon-reload; echo "Ya no arranca solo." ;;
  *) grep -E '^#   bash' "$0" | cut -c5-; exit 1 ;;
esac
