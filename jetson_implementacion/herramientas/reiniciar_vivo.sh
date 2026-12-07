#!/usr/bin/env bash
# Reinicia Aether Vivo en tmux "vivo" (Ctrl-C NO lo cierra: el hilo del video se queda con el puerto 8781).
# Mata el vivo anterior por sus puertos (8780/8781), lo arranca con el código 2468 y espera a que la profundidad corra.
# Uso:  bash jetson_implementacion/herramientas/reiniciar_vivo.sh --sin-ruedas --cada-lab 4 --cada-prof 3
cd "$(dirname "$0")/../.."
L="$HOME/vivo.log"
for P in $(ss -ltnp 2>/dev/null | grep -E ':878[01] ' | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u); do
  kill "$P"; for i in $(seq 1 10); do kill -0 "$P" 2>/dev/null || break; sleep 1; done; kill -9 "$P" 2>/dev/null
done
tmux kill-session -t vivo 2>/dev/null
tmux new-session -d -s vivo -c "$PWD" "backend/.venv/bin/python -u edge/vivo/vivo.py --codigo 2468 $* 2>&1 | tee $L"
for i in $(seq 1 60); do
  r=$(curl -s -m 2 localhost:8780/estado.json | python3 -c "import json,sys;d=json.load(sys.stdin);print('prof' in d['ms'] and d['ms']['prof']<1000)" 2>/dev/null)
  [ "$r" = "True" ] && break; sleep 3
done
grep -E '^\[vivo\]' "$L"
