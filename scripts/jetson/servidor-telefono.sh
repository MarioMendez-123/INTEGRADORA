#!/usr/bin/env bash
# Enciende el servidor completo de Aether EN LA JETSON para usar un telefono como pantalla de Lumina.
# El telefono (misma red WiFi, o el hotspot del propio telefono) abre https://<ip-de-la-jetson>:8443/robot.html
# y la camara que muestra es la USB de la Jetson (/perception/stream, mismo servidor).
#
#   mario@mario-desktop:~$ bash ~/aether/scripts/jetson/servidor-telefono.sh
#   Detener:               tmux kill-session -t servidor
#
# Va por HTTPS con un certificado propio: sin HTTPS el navegador del telefono no da el microfono ni deja la
# pantalla encendida. La primera vez el telefono avisa "conexion no privada": Configuracion avanzada -> Continuar.
# No instala nada y no usa sudo.
set -u

RAIZ="${AETHER_HOME:-$HOME/aether}"
SESION="servidor"
PUERTO="${AETHER_PHONE_PORT:-8443}"
TLS="$HOME/.aether-tls"

fail() { echo "ERROR: $1" >&2; echo "  -> $2" >&2; exit 1; }

command -v tmux >/dev/null 2>&1 || fail "tmux no esta instalado" "sudo apt install tmux"
command -v openssl >/dev/null 2>&1 || fail "openssl no esta instalado" "sudo apt install openssl"
PY="$RAIZ/backend/.venv/bin/python"
[ -x "$PY" ] || fail "no existe $PY" "arma el entorno con docs/jetson/SETUP_JETSON.md, seccion 6"
ls /dev/video0 >/dev/null 2>&1 || fail "no hay camara en /dev/video0" "revisa el cable USB y: v4l2-ctl --list-devices"
if "$PY" -c "import gpiod" >/dev/null 2>&1; then
  fail "el gpiod de Python esta instalado en este entorno" "regla de seguridad: no se corre hasta que el equipo confirme el cableado"
fi
# Una camara, un dueno: si el agente (puerto 8001) la tiene abierta, el servidor no puede abrirla.
if tmux has-session -t agente 2>/dev/null; then
  fail "el agente de percepcion tiene la camara" "bash $RAIZ/scripts/jetson/detener-agente.sh   y vuelve a correr este"
fi

direcciones() {
  for ip in $(hostname -I); do case "$ip" in *:*) ;; *) echo "    https://$ip:$PUERTO/robot.html" ;; esac; done
}

if systemctl is-active -q aether-servidor 2>/dev/null; then
  echo "El servidor ya corre como servicio (autoarranque.sh). En el telefono abre:"; direcciones; exit 0
fi

if tmux has-session -t "$SESION" 2>/dev/null; then
  echo "El servidor ya corre (tmux '$SESION'). En el telefono abre:"; direcciones; exit 0
fi

if [ ! -f "$TLS/cert.pem" ]; then
  mkdir -p "$TLS"
  openssl req -x509 -newkey rsa:2048 -nodes -days 825 -subj "/CN=aether-jetson" \
    -keyout "$TLS/key.pem" -out "$TLS/cert.pem" >/dev/null 2>&1 || fail "no se pudo crear el certificado" "revisa: openssl version"
  chmod 600 "$TLS/key.pem"
fi

# AETHER_PERCEPTION_AGENT_URL vacia (y load_dotenv no la pisa): el servidor abre la camara local, no busca un agente.
tmux new-session -d -s "$SESION" \
  "cd '$RAIZ/backend' && export AETHER_PERCEPTION_AGENT_URL= YOLO_AUTOINSTALL=False && '$PY' -m uvicorn main:app --host 0.0.0.0 --port $PUERTO --ssl-keyfile '$TLS/key.pem' --ssl-certfile '$TLS/cert.pem' 2>&1 | tee -a \"\$HOME/aether-servidor.log\"; echo; echo 'El servidor se detuvo. Enter para cerrar.'; read _"

for _ in $(seq 1 60); do
  sleep 1
  curl -sk -m 2 "https://localhost:$PUERTO/health" 2>/dev/null | grep -q '"status"' && break
done

if ! curl -sk -m 3 "https://localhost:$PUERTO/health" | grep -q '"status"'; then
  echo "ERROR: el servidor no contesto en $PUERTO. Ultimas lineas:" >&2
  tail -n 20 "$HOME/aether-servidor.log" >&2
  exit 1
fi

echo "Servidor listo. En el telefono (misma red) abre:"
direcciones
echo "Permite el microfono, di \"Lumina\" para despertarla y \"Lumina, inicia\" para ver la camara."
