#!/bin/bash
clear
echo "=========================================================="
echo "   ✨ ESTUDIO CRISTI - ARMADOR DE REELS PARA CAPCUT"
echo "=========================================================="
echo ""

if pgrep -x "CapCut" > /dev/null; then
    echo "⚠️  ATENCIÓN: CapCut está abierto en este momento."
    echo "Por favor cierra CapCut (Cmd + Q) para poder inyectar los nuevos proyectos"
    echo "y luego presiona ENTER para continuar..."
    read -r
fi

# Incluir rutas de Python oficial (python.org) y Homebrew (Apple Silicon / Intel)
export PATH="/Library/Frameworks/Python.framework/Versions/Current/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin:/Library/Frameworks/Python.framework/Versions/3.11/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if ! command -v python3 &> /dev/null; then
    echo "❌ No se encontró Python 3 instalado en esta Mac."
    echo "Instálalo desde https://www.python.org/downloads/macos/ y vuelve a intentar."
    read -r
    exit 1
fi

SCRIPT_PATH="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$0")"
MOTOR_DIR="$(dirname "$SCRIPT_PATH")"
REPO_DIR="$(dirname "$MOTOR_DIR")"

cd "$REPO_DIR" || exit 1

echo "🔄 Buscando actualizaciones del Estándar Maestro en GitHub..."
git pull origin main --quiet || echo "ℹ️ Continuando con la versión local actual."

cd "$MOTOR_DIR" || exit 1

if [ ! -d "venv" ]; then
    echo "⚙️ Configurando entorno virtual e instalando motor (solo primera vez)..."
    python3 -m venv venv
    source venv/bin/activate
    pip install --upgrade pip -q
    pip install -r requirements_mac.txt
else
    source venv/bin/activate
    # Asegurar que librerías nuevas (como static-ffmpeg) queden instaladas si hubo actualización
    pip install -r requirements_mac.txt -q
fi

python3 procesar_cola.py

echo ""
echo "=========================================================="
echo "✅ Proceso finalizado. Ya puedes abrir CapCut en tu MacBook."
echo "Presiona ENTER para cerrar esta ventana."
read -r
