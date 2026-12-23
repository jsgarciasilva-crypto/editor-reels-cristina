#!/bin/bash
clear
echo "=========================================================="
echo "   🎬 ARMADOR AUTÓNOMO DE REELS - @psicologa_cristinacastillo"
echo "=========================================================="
echo ""

if pgrep -x "CapCut" > /dev/null; then
    echo "⚠️  ATENCIÓN: CapCut está abierto en este momento."
    echo "Por favor cierra CapCut (Cmd + Q) para poder inyectar los nuevos proyectos"
    echo "y luego presiona ENTER para continuar..."
    read -r
fi

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

SCRIPT_PATH="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$0")"
MOTOR_DIR="$(dirname "$SCRIPT_PATH")"
REPO_DIR="$(dirname "$MOTOR_DIR")"

cd "$REPO_DIR" || exit 1

echo "🔄 Buscando actualizaciones del Estándar Maestro en GitHub..."
git pull origin main --quiet || echo "ℹ️ Continuando con la versión local actual."

cd "$MOTOR_DIR" || exit 1

if [ ! -d "venv" ]; then
    echo "⚙️ Configurando entorno virtual por primera vez..."
    python3 -m venv venv
    source venv/bin/activate
    pip install --upgrade pip -q
    pip install -r requirements_mac.txt
else
    source venv/bin/activate
fi

python3 procesar_cola.py

echo ""
echo "=========================================================="
echo "✅ Proceso finalizado. Ya puedes abrir CapCut en tu MacBook."
echo "Presiona ENTER para cerrar esta ventana."
read -r
