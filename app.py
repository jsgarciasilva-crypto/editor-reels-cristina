import inspect
import uuid
from datetime import datetime

import pandas as pd
import requests
import streamlit as st

# ==========================================================
# CONFIGURACIÓN DE MARCA Y ENLACE DE ICLOUD
# ==========================================================
NOMBRE_APP = "Estudio Cristi · Agente de Reels"
SUBTITULO_MARCA = "@psicologa_cristinacastillo · Psicóloga Clínica"
FRASE_BIENVENIDA = (
    "Tu espacio creativo para transformar tus grabaciones en Reels "
    "con calma, coherencia visual y tu sello personal."
)

URL_CARPETA_ICLOUD = "https://www.icloud.com/iclouddrive/0f2khQRC0mDSE10pu1yUN8hWQ"

st.set_page_config(
    page_title=NOMBRE_APP,
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Compatibilidad automática con st.container(key=...) para estilos por sección
SUPPORTS_CONTAINER_KEY = "key" in inspect.signature(st.container).parameters


def panel_seccion(key_name: str):
    if SUPPORTS_CONTAINER_KEY:
        return st.container(key=key_name)
    return st.container(border=True)


# ==========================================================
# ESTILO VISUAL — DISEÑO EDITORIAL POR SECCIONES (NO LISTADO)
# Paleta @psicologa_cristinacastillo: marfil, arena blush,
# terracota empolvado y verde salvia sereno
# ==========================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,600;0,700;1,500&family=DM+Sans:wght@400;500;600;700&display=swap');

:root {
    --bg-canvas: #FAF7F4;
    --surface-blush: #F6ECE6;
    --surface-white: #FFFFFF;
    --surface-sage: #F1F4EF;
    --accent-rose: #B97A70;
    --accent-rose-dark: #9B5F56;
    --accent-sage: #5F7464;
    --text-main: #3A2E2B;
    --text-muted: #786762;
    --hairline: rgba(138, 102, 92, 0.14);
}

/* Lienzo general limpio */
.stApp {
    background: linear-gradient(180deg, #FBF8F5 0%, #F7F1EB 100%);
    font-family: 'DM Sans', sans-serif;
    color: var(--text-main);
}

#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header[data-testid="stHeader"] {
    background: transparent;
}

/* Ancho editorial cómodo en PC/Mac y responsivo en iPhone */
.block-container {
    max-width: 1080px;
    padding-top: 1.8rem;
    padding-bottom: 3.2rem;
    padding-left: 1.6rem;
    padding-right: 1.6rem;
}

/* ----------------------------------------------------------
   ENCABEZADO EDITORIAL (Sin caja pesada, muy respirado)
   ---------------------------------------------------------- */
.studio-header {
    text-align: center;
    padding: 0.4rem 1rem 1.8rem 1rem;
    margin-bottom: 1.4rem;
    border-bottom: 1px solid var(--hairline);
}

.brand-pill {
    display: inline-block;
    background-color: #F4E8E1;
    color: var(--accent-rose-dark);
    font-size: 0.76rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    padding: 0.36rem 1rem;
    border-radius: 999px;
    margin-bottom: 0.85rem;
}

.studio-title {
    font-family: 'Cormorant Garamond', serif;
    font-size: 2.75rem;
    font-weight: 700;
    color: var(--text-main);
    line-height: 1.08;
    margin: 0 0 0.6rem 0;
    letter-spacing: -0.01em;
}

.studio-subtitle {
    font-family: 'DM Sans', sans-serif;
    font-size: 0.98rem;
    color: var(--text-muted);
    max-width: 580px;
    margin: 0 auto;
    line-height: 1.55;
}

/* ----------------------------------------------------------
   SECCIONES VISUALES INDEPENDIENTES (Sin bordes rígidos)
   ---------------------------------------------------------- */

/* SECCIÓN 1: Superficie Arena / Blush suave */
.st-key-panel_video,
div[data-testid="stVerticalBlockBorderWrapper"]:has(.marker-sec-1) {
    background: linear-gradient(155deg, #F7EEE8 0%, #F2E4DC 100%) !important;
    border: none !important;
    border-radius: 26px !important;
    padding: 1.85rem 1.75rem 1.75rem 1.75rem !important;
    box-shadow: 0 12px 32px rgba(145, 102, 88, 0.07) !important;
    height: 100%;
}

/* SECCIÓN 2: Superficie Marfil Blanco elevada */
.st-key-panel_creativo,
div[data-testid="stVerticalBlockBorderWrapper"]:has(.marker-sec-2) {
    background: #FFFFFF !important;
    border: 1px solid rgba(185, 122, 112, 0.14) !important;
    border-radius: 26px !important;
    padding: 1.85rem 1.9rem 1.85rem 1.9rem !important;
    box-shadow: 0 16px 40px rgba(120, 86, 76, 0.08) !important;
    height: 100%;
}

/* SECCIÓN 3: Superficie Salvia / Lino serena (franja inferior) */
.st-key-panel_estado,
div[data-testid="stVerticalBlockBorderWrapper"]:has(.marker-sec-3) {
    background: linear-gradient(155deg, #F2F5F0 0%, #EBF0E8 100%) !important;
    border: none !important;
    border-radius: 26px !important;
    padding: 1.85rem 1.9rem 1.85rem 1.9rem !important;
    box-shadow: 0 12px 30px rgba(85, 105, 90, 0.06) !important;
    margin-top: 1.25rem;
}

/* Etiquetas superiores de cada sección */
.sec-tag {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    padding: 0.28rem 0.75rem;
    border-radius: 999px;
    margin-bottom: 0.65rem;
}

.tag-rose {
    background-color: rgba(185, 122, 112, 0.16);
    color: var(--accent-rose-dark);
}

.tag-ivory {
    background-color: #F6ECE6;
    color: var(--accent-rose-dark);
}

.tag-sage {
    background-color: rgba(95, 116, 100, 0.16);
    color: var(--accent-sage);
}

.sec-heading {
    font-family: 'Cormorant Garamond', serif;
    font-size: 1.8rem;
    font-weight: 700;
    color: var(--text-main);
    line-height: 1.15;
    margin: 0 0 0.35rem 0;
}

.sec-desc {
    font-size: 0.89rem;
    color: var(--text-muted);
    margin: 0 0 1rem 0;
    line-height: 1.48;
}

/* Botones de acción rápida en Sección 1 (iPhone Fotos + Carpeta iCloud) */
.action-stack {
    display: flex;
    flex-direction: column;
    gap: 0.62rem;
    margin-bottom: 1rem;
}

a.studio-btn-primary,
a.studio-btn-primary:visited {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.45rem;
    width: 100%;
    text-decoration: none !important;
    background: linear-gradient(135deg, #C4867B 0%, #A6675D 100%);
    color: #FFFFFF !important;
    font-family: 'DM Sans', sans-serif;
    font-size: 0.94rem;
    font-weight: 600;
    padding: 0.78rem 1.1rem;
    border-radius: 15px;
    box-shadow: 0 7px 18px rgba(166, 103, 93, 0.24);
    transition: transform 0.16s ease, box-shadow 0.16s ease;
    box-sizing: border-box;
}

a.studio-btn-primary:hover {
    transform: translateY(-1px);
    box-shadow: 0 9px 22px rgba(166, 103, 93, 0.32);
    color: #FFFFFF !important;
}

a.studio-btn-soft,
a.studio-btn-soft:visited {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.45rem;
    width: 100%;
    text-decoration: none !important;
    background-color: rgba(255, 255, 255, 0.86);
    color: var(--accent-rose-dark) !important;
    border: 1px solid rgba(185, 122, 112, 0.28);
    font-family: 'DM Sans', sans-serif;
    font-size: 0.88rem;
    font-weight: 600;
    padding: 0.68rem 1rem;
    border-radius: 14px;
    transition: background-color 0.16s ease, transform 0.16s ease;
    box-sizing: border-box;
}

a.studio-btn-soft:hover {
    background-color: #FFFFFF;
    transform: translateY(-1px);
    color: var(--accent-rose-dark) !important;
}

/* Bloque guía paso a paso dentro de Sección 1 */
.icloud-card {
    background-color: rgba(255, 255, 255, 0.72);
    border-radius: 16px;
    padding: 0.95rem 1.05rem;
    margin-bottom: 1.1rem;
    font-size: 0.84rem;
    color: var(--text-main);
    line-height: 1.5;
}

.icloud-steps {
    margin: 0.35rem 0 0 0;
    padding-left: 1.15rem;
}

.icloud-steps li {
    margin-bottom: 0.28rem;
}

.icloud-path {
    display: inline-block;
    margin-top: 0.18rem;
    font-weight: 600;
    color: var(--accent-rose-dark);
    font-size: 0.82rem;
}

.icloud-hint {
    margin-top: 0.45rem;
    font-size: 0.78rem;
    color: var(--text-muted);
    font-style: italic;
}

/* Nota suave de funcionamiento automático */
.auto-tip {
    background-color: #FAF4F0;
    border-radius: 14px;
    padding: 0.75rem 1rem;
    font-size: 0.83rem;
    color: var(--text-muted);
    margin-bottom: 1rem;
    line-height: 1.45;
}

/* ----------------------------------------------------------
   WIDGETS STREAMLIT (Blindados para modo claro/oscuro iOS)
   ---------------------------------------------------------- */
.stApp label,
.stRadio p,
.stSelectbox label p,
.stTextInput label p,
.stTextArea label p {
    color: var(--text-main) !important;
    font-weight: 500 !important;
}

.stTextInput input,
.stTextArea textarea {
    background-color: #FCF9F7 !important;
    color: var(--text-main) !important;
    border: 1px solid #E5D8CF !important;
    border-radius: 14px !important;
    padding: 0.65rem 0.85rem !important;
}

div[data-baseweb="select"] > div {
    background-color: #FCF9F7 !important;
    color: var(--text-main) !important;
    border: 1px solid #E5D8CF !important;
    border-radius: 14px !important;
}

.stTextInput input:focus,
.stTextArea textarea:focus {
    border-color: var(--accent-rose) !important;
    box-shadow: 0 0 0 3px rgba(185, 122, 112, 0.16) !important;
}

/* Botón Principal (Enviar a Cola) */
button[kind="primary"],
div.stButton > button[data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, #C4867B 0%, #A6675D 100%) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 16px !important;
    padding: 0.8rem 1.4rem !important;
    font-weight: 600 !important;
    font-size: 1rem !important;
    letter-spacing: 0.01em;
    box-shadow: 0 8px 22px rgba(166, 103, 93, 0.28) !important;
    transition: transform 0.18s ease, box-shadow 0.18s ease !important;
}

button[kind="primary"] p,
div.stButton > button[data-testid="stBaseButton-primary"] p {
    color: #FFFFFF !important;
    font-weight: 600 !important;
}

button[kind="primary"]:hover,
div.stButton > button[data-testid="stBaseButton-primary"]:hover {
    transform: translateY(-1px);
    box-shadow: 0 10px 26px rgba(166, 103, 93, 0.36) !important;
}

/* Botón Secundario (Actualizar en sección salvia) */
button[kind="secondary"],
div.stButton > button[data-testid="stBaseButton-secondary"] {
    background-color: rgba(255, 255, 255, 0.82) !important;
    color: var(--accent-sage) !important;
    border: 1px solid rgba(95, 116, 100, 0.28) !important;
    border-radius: 12px !important;
    font-weight: 600 !important;
}

button[kind="secondary"] p,
div.stButton > button[data-testid="stBaseButton-secondary"] p {
    color: var(--accent-sage) !important;
}

/* Contadores KPI elegantes dentro de Sección 3 */
.kpi-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 0.9rem;
    margin: 0.8rem 0 1.25rem 0;
}

.kpi-tile {
    background-color: rgba(255, 255, 255, 0.78);
    border-radius: 18px;
    padding: 0.95rem 0.8rem;
    text-align: center;
}

.kpi-num {
    font-family: 'Cormorant Garamond', serif;
    font-size: 2rem;
    font-weight: 700;
    color: var(--accent-sage);
    line-height: 1.05;
}

.kpi-label {
    font-size: 0.78rem;
    color: var(--text-muted);
    margin-top: 0.25rem;
    font-weight: 500;
}

/* Pie de página discreto */
.brand-footer {
    text-align: center;
    margin-top: 2rem;
    font-size: 0.82rem;
    color: var(--text-muted);
    font-style: italic;
}

/* Ajuste responsivo para pantallas pequeñas (iPhone) */
@media (max-width: 768px) {
    .studio-title {
        font-size: 2.15rem;
    }
    .st-key-panel_video,
    .st-key-panel_creativo,
    .st-key-panel_estado {
        padding: 1.35rem 1.2rem !important;
        border-radius: 22px !important;
        margin-bottom: 0.85rem;
    }
}
</style>
""", unsafe_allow_html=True)

# ==========================================================
# CONEXIÓN A GOOGLE SHEETS (APPS SCRIPT)
# ==========================================================
try:
    API_URL = st.secrets["sheets_api"]["url"]
    API_TOKEN = st.secrets["sheets_api"]["token"]
except Exception:
    st.error("Falta configurar [sheets_api] con 'url' y 'token' en Settings -> Secrets de Streamlit.")
    st.stop()

ICLOUD_LINK = URL_CARPETA_ICLOUD.strip()
if not ICLOUD_LINK:
    try:
        ICLOUD_LINK = str(st.secrets["icloud"]["folder_url"]).strip()
    except Exception:
        ICLOUD_LINK = ""

if ICLOUD_LINK:
    BOTON_CARPETA_HREF = ICLOUD_LINK
    BOTON_CARPETA_TARGET = 'target="_blank" rel="noopener noreferrer"'
    BOTON_CARPETA_LABEL = "☁️ Abrir carpeta Reels_Cristina"
else:
    BOTON_CARPETA_HREF = "shareddocuments://"
    BOTON_CARPETA_TARGET = ""
    BOTON_CARPETA_LABEL = "📁 Abrir app Archivos (iCloud)"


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


# ==========================================================
# ENCABEZADO DE MARCA PERSONAL
# ==========================================================
st.markdown(f"""
<div class="studio-header">
    <div class="brand-pill">{SUBTITULO_MARCA}</div>
    <h1 class="studio-title">{NOMBRE_APP}</h1>
    <p class="studio-subtitle">{FRASE_BIENVENIDA}</p>
</div>
""", unsafe_allow_html=True)

# ==========================================================
# ZONA SUPERIOR EN 2 SECCIONES LADO A LADO (1: VIDEO | 2: DIRECCIÓN)
# ==========================================================
col_izq, col_der = st.columns([1, 1.32], gap="large")

with col_izq:
    with panel_seccion("panel_video"):
        st.markdown(f"""
        <div class="marker-sec-1"></div>
        <span class="sec-tag tag-rose">Sección 01 · Video crudo</span>
        <h2 class="sec-heading">Tu grabación del iPhone</h2>
        <p class="sec-desc">
            Abre tu galería, elige el video grabado y guárdalo en la carpeta compartida de iCloud para que tu agente lo tome al instante.
        </p>

        <div class="action-stack">
            <a class="studio-btn-primary" href="photos-redirect://">
                📸 Abrir Fotos del iPhone
            </a>
            <a class="studio-btn-soft" href="{BOTON_CARPETA_HREF}" {BOTON_CARPETA_TARGET}>
                {BOTON_CARPETA_LABEL}
            </a>
        </div>

        <div class="icloud-card">
            <strong>Cómo guardar tu video en 10 segundos:</strong>
            <ol class="icloud-steps">
                <li>Toca <strong>Abrir Fotos del iPhone</strong> y selecciona tu video.</li>
                <li>Toca <em>Compartir &rsaquo; Guardar en Archivos</em>.</li>
                <li>Guárdalo en:<br>
                    <span class="icloud-path">☁️ iCloud Drive &rsaquo; Reels_Cristina &rsaquo; 01_Por_Editar</span>
                </li>
            </ol>
            <div class="icloud-hint">
                Después de la primera vez, tu iPhone recordará esa carpeta automáticamente.
            </div>
        </div>
        """, unsafe_allow_html=True)

        modo_archivo = st.radio(
            "¿Qué archivo tomará el agente?",
            [
                "Tomar automáticamente el próximo video en 01_Por_Editar",
                "Escribir el nombre exacto del archivo"
            ]
        )

        if modo_archivo == "Escribir el nombre exacto del archivo":
            nombre_archivo = st.text_input(
                "Nombre del archivo:",
                placeholder="Ej. IMG_4510.MOV o limites.mov"
            ).strip()
        else:
            nombre_archivo = "AUTO_ULTIMO"

with col_der:
    with panel_seccion("panel_creativo"):
        st.markdown("""
        <div class="marker-sec-2"></div>
        <span class="sec-tag tag-ivory">Sección 02 · Dirección creativa</span>
        <h2 class="sec-heading">Toque personal para este Reel</h2>
        <div class="auto-tip">
            ✨ <strong>Todo es opcional:</strong> si no escribes nada aquí, tu agente aplicará automáticamente el
            <em>Estándar Maestro</em> (cortes limpios, zooms empáticos, subtítulos resaltados y cierre de marca).
        </div>
        """, unsafe_allow_html=True)

        ritmo = st.selectbox(
            "Ritmo de cortes y pausas:",
            [
                "Estándar Mixto (Gancho ágil + desarrollo empático)",
                "Pausado / Clínico y reflexivo",
                "Dinámico / Rápido (Tips, señales o listas)"
            ]
        )

        titulo_gancho = st.text_input(
            "Título gancho en pantalla (primeros 3 seg):",
            placeholder="Déjalo vacío para que el agente proponga uno empático"
        ).strip()

        notas_extra = st.text_area(
            "Indicaciones particulares para tu agente:",
            placeholder="Ej: Elimina la segunda escena donde repetí la idea, haz zoom suave cuando hablo de culpa...",
            height=96
        ).strip()

        st.write("")
        if st.button("✨ Enviar a mi Agente de Edición", type="primary", use_container_width=True):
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
                with st.spinner("Registrando tu Reel en la cola del agente..."):
                    agregar_orden(fila)
                st.success(
                    f"🌿 ¡Listo! Orden #{nuevo_id} enviada. "
                    "Al hacer doble clic en 'Armar_Reels' en tu MacBook, el borrador aparecerá en CapCut."
                )
            except Exception as e:
                st.error(f"No se pudo enviar la orden: {e}")

# ==========================================================
# ZONA INFERIOR INDEPENDIENTE (SECCIÓN 3: SEGUIMIENTO)
# ==========================================================
with panel_seccion("panel_estado"):
    c_head, c_ref = st.columns([4, 1])
    with c_head:
        st.markdown("""
        <div class="marker-sec-3"></div>
        <span class="sec-tag tag-sage">Sección 03 · Seguimiento</span>
        <h2 class="sec-heading">Tus Reels en proceso</h2>
        """, unsafe_allow_html=True)
    with c_ref:
        st.write("")
        if st.button("🔄 Actualizar", use_container_width=True):
            st.rerun()

    try:
        datos = leer_ordenes()
        if datos:
            df = pd.DataFrame(datos)
            total_reels = len(df)
            pendientes = sum(str(x).strip().lower() == "pendiente" for x in df.get("Estado", []))
            listos = sum("listo" in str(x).strip().lower() for x in df.get("Estado", []))

            st.markdown(f"""
            <div class="kpi-grid">
                <div class="kpi-tile">
                    <div class="kpi-num">{total_reels}</div>
                    <div class="kpi-label">Total Reels</div>
                </div>
                <div class="kpi-tile">
                    <div class="kpi-num">{pendientes}</div>
                    <div class="kpi-label">En cola</div>
                </div>
                <div class="kpi-tile">
                    <div class="kpi-num">{listos}</div>
                    <div class="kpi-label">Listos en CapCut</div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            columnas_visibles = [
                c for c in ["ID", "Fecha", "Archivo_iCloud", "Estado", "Resumen_IA"]
                if c in df.columns
            ]
            st.dataframe(
                df[columnas_visibles].iloc[::-1],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.caption("Aún no hay Reels en la cola. Cuando envíes el primero, aparecerá aquí.")
    except Exception as e:
        st.warning(f"No se pudo cargar el historial todavía: {e}")

st.markdown("""
<div class="brand-footer">
    @psicologa_cristinacastillo · Creando contenido con calma, propósito y menos esfuerzo técnico ✨
</div>
""", unsafe_allow_html=True)
