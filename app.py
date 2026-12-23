import streamlit as st
import requests
import pandas as pd
from datetime import datetime
import uuid

st.set_page_config(
    page_title="Editor Reels - Cristina Castillo",
    page_icon="🎬",
    layout="centered"
)

# Leer la URL y el token desde Settings -> Secrets de Streamlit
try:
    API_URL = st.secrets["sheets_api"]["url"]
    API_TOKEN = st.secrets["sheets_api"]["token"]
except Exception:
    st.error("Falta configurar [sheets_api] con 'url' y 'token' en Settings -> Secrets de Streamlit.")
    st.stop()


def leer_ordenes():
    resp = requests.get(API_URL, params={"token": API_TOKEN}, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("error", "Error desconocido leyendo Google Sheets"))
    return data.get("rows", [])


def agregar_orden(fila: list):
    payload = {"token": API_TOKEN, "action": "append", "row": fila}
    resp = requests.post(API_URL, json=payload, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("error", "Error desconocido guardando orden"))


st.title("🎬 Editor Autónomo de Reels")
st.caption("@psicologa_cristinacastillo | Cola conectada a iCloud + CapCut Mac")

# --- SECCIÓN 1: VINCULAR VIDEO DE ICLOUD ---
st.subheader("1. Video grabado en iPhone")
st.info("Guarda primero tu video desde Fotos en: Archivos > iCloud Drive > Reels_Cristina > 01_Por_Editar")

modo_archivo = st.radio(
    "¿Qué video quieres editar?",
    [
        "Tomar automáticamente el próximo video en 01_Por_Editar",
        "Especificar el nombre exacto del archivo"
    ]
)

if modo_archivo == "Especificar el nombre exacto del archivo":
    nombre_archivo = st.text_input("Nombre del archivo (ej. IMG_4510.MOV o limites.mov)").strip()
else:
    nombre_archivo = "AUTO_ULTIMO"

# --- SECCIÓN 2: COMENTARIOS Y AJUSTES PARTICULARES ---
st.subheader("2. Indicaciones particulares (Opcional)")
st.caption("Si dejas estos campos sin llenar, se aplicará automáticamente el Estándar Maestro.")

ritmo = st.selectbox(
    "Ritmo de edición y pausas:",
    [
        "Estándar Mixto (Gancho ágil + desarrollo empático)",
        "Pausado / Clínico y reflexivo",
        "Dinámico / Rápido (Tips, señales o listas)"
    ]
)

titulo_gancho = st.text_input(
    "Título gancho primeros 3 seg (vacío = la IA propone uno potente):"
).strip()

notas_extra = st.text_area(
    "Comentarios o pedidos especiales para este Reel:",
    placeholder="Ej: Elimina la segunda escena donde repetí la idea, haz zoom cuando hablo de culpa..."
).strip()

if st.button("🚀 Enviar a Cola de Edición", type="primary", use_container_width=True):
    nuevo_id = str(uuid.uuid4())[:6].upper()
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
    fila = [
        nuevo_id,
        fecha,
        nombre_archivo if nombre_archivo else "AUTO_ULTIMO",
        ritmo,
        titulo_gancho,
        notas_extra,
        "Pendiente",
        "En cola esperando ejecución en MacBook..."
    ]
    try:
        with st.spinner("Registrando orden en la cola..."):
            agregar_orden(fila)
        st.success(f"✅ Orden #{nuevo_id} enviada. Haz doble clic en 'Armar_Reels' en tu MacBook para generar el proyecto en CapCut.")
    except Exception as e:
        st.error(f"No se pudo enviar la orden: {e}")

st.divider()

# --- SECCIÓN 3: ESTADO DE LOS VIDEOS ---
col_tit, col_btn = st.columns([3, 1])
with col_tit:
    st.subheader("3. Historial y Estado")
with col_btn:
    if st.button("🔄 Actualizar"):
        st.rerun()

try:
    datos = leer_ordenes()
    if datos:
        df = pd.DataFrame(datos)
        columnas_visibles = [c for c in ["ID", "Fecha", "Archivo_iCloud", "Estado", "Resumen_IA"] if c in df.columns]
        st.dataframe(df[columnas_visibles].iloc[::-1], use_container_width=True, hide_index=True)
    else:
        st.write("Aún no hay órdenes registradas en la cola.")
except Exception as e:
    st.warning(f"No se pudo cargar el historial todavía: {e}")
