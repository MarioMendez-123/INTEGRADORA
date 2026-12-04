#!/bin/bash
# Crea el icono "Aether Simulador" en el escritorio de la Jetson: abre el simulador (busca solo el ESP32) y el navegador.
set -e
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ESCRITORIO="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$ESCRITORIO"
cat > "$ESCRITORIO/aether-simulador.desktop" <<FIN
[Desktop Entry]
Type=Application
Name=Aether Simulador
Comment=Simulador del carrito (con el ESP32 real si está conectado)
Exec=bash -c 'cd "$REPO" && backend/.venv/bin/python sim/abrir_simulador.py; read -p "Enter para cerrar"'
Terminal=true
Icon=applications-science
FIN
chmod +x "$ESCRITORIO/aether-simulador.desktop"
gio set "$ESCRITORIO/aether-simulador.desktop" metadata::trusted true 2>/dev/null || true
echo "Icono creado: $ESCRITORIO/aether-simulador.desktop"
