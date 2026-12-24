#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Motor Autónomo de Edición v2 para CapCut macOS (@psicologa_cristinacastillo)
Mejoras v2:
- Eliminación real de silencios combinando FFmpeg (volumedetect + silencedetect)
  con marcas de tiempo palabra por palabra de OpenAI Whisper.
- GPT-4o enfocado 100% en decisiones editoriales (tomas repetidas/errores,
  título gancho, momentos de zoom empático y palabras clave a resaltar).
- Subtítulos 100% completos, generados determinísticamente desde TODAS las
  palabras habladas (bloques de 2 a 4 palabras), con borde oscuro legible y
  resaltado de palabra clave en color de marca.
"""

import re
import json
import time
import uuid
import shutil
import unicodedata
import subprocess
from pathlib import Path
from datetime import datetime

import requests
from openai import OpenAI
import pycapcut as cc
from pycapcut import SEC, Timerange

# Garantizar FFmpeg automáticamente (funciona en Mac Intel y Apple Silicon sin Homebrew)
try:
    import static_ffmpeg
    static_ffmpeg.add_paths(weak=True)
except Exception:
    pass

# --- RUTAS BASE EN MACOS ---
HOME = Path.home()
SECRETS_PATH = HOME / "Motor_CapCut_Secrets" / "config_local.json"
ICLOUD_BASE = HOME / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Reels_Cristina"
DIR_POR_EDITAR = ICLOUD_BASE / "01_Por_Editar"
DIR_ELEMENTOS = ICLOUD_BASE / "02_Elementos_Marca"
DIR_PROCESADOS = ICLOUD_BASE / "03_Procesados"
CAPCUT_DRAFTS_DIR = HOME / "Movies" / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft"

REPO_ROOT = Path(__file__).resolve().parent.parent
ESTANDAR_PATH = REPO_ROOT / "estandar_cristina.txt"
EXTENSIONES_VIDEO = {".mov", ".mp4", ".m4v"}


def t_range(inicio_s: float, duracion_s: float) -> Timerange:
    ini_us = max(0, int(round(inicio_s * SEC)))
    dur_us = max(1000, int(round(duracion_s * SEC)))
    return Timerange(ini_us, dur_us)


def t_range_us(inicio_us: int, duracion_us: int) -> Timerange:
    return Timerange(max(0, int(inicio_us)), max(1000, int(duracion_us)))


def normalizar_palabra(texto: str) -> str:
    limpio = re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", texto or "").lower()
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", limpio)
        if unicodedata.category(c) != "Mn"
    )
    return sin_tildes


def obtener_ffmpeg_bin() -> str:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        from static_ffmpeg import run as sff_run
        ffmpeg_bin, _ = sff_run.get_or_fetch_platform_executables_else_raise()
    return ffmpeg_bin


def cargar_config() -> dict:
    if not SECRETS_PATH.exists():
        raise FileNotFoundError(
            f"No se encontró el archivo de configuración en: {SECRETS_PATH}\n"
            "Crea ese archivo con tu openai_api_key y sheets_api_url."
        )
    with open(SECRETS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def leer_ordenes_sheets(config: dict) -> list:
    resp = requests.get(
        config["sheets_api_url"],
        params={"token": config["sheets_api_token"]},
        timeout=25
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Error leyendo Google Sheets: {data.get('error')}")
    return data.get("rows", [])


def actualizar_fila_sheets(config: dict, row_index: int, updates: dict):
    payload = {
        "token": config["sheets_api_token"],
        "action": "update",
        "row_index": row_index,
        "updates": updates
    }
    resp = requests.post(config["sheets_api_url"], json=payload, timeout=25)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Error actualizando Google Sheets: {data.get('error')}")


def asegurar_descarga_icloud(archivo: Path) -> Path:
    nombre = archivo.name
    if nombre.startswith(".") and nombre.endswith(".icloud"):
        nombre_real = nombre[1:-7]
        destino_real = archivo.parent / nombre_real
        print(f"☁️ Descargando '{nombre_real}' desde iCloud Drive...")
        subprocess.run(["brctl", "download", str(destino_real)], check=False)
        for _ in range(180):
            if destino_real.exists() and destino_real.stat().st_size > 0:
                time.sleep(1)
                return destino_real
            time.sleep(1)
        raise TimeoutError(f"Tiempo agotado esperando descarga de iCloud para {nombre_real}")
    return archivo


def buscar_video_en_icloud(criterio: str) -> Path:
    DIR_POR_EDITAR.mkdir(parents=True, exist_ok=True)
    candidatos = []
    for p in DIR_POR_EDITAR.iterdir():
        if p.name == ".DS_Store":
            continue
        if p.is_file():
            if p.suffix.lower() in EXTENSIONES_VIDEO:
                candidatos.append(p)
            elif p.name.startswith(".") and p.name.endswith(".icloud"):
                nombre_interno = p.name[1:-7]
                if Path(nombre_interno).suffix.lower() in EXTENSIONES_VIDEO:
                    candidatos.append(p)

    if not candidatos:
        raise FileNotFoundError(f"No hay videos (.mov / .mp4) en {DIR_POR_EDITAR}")

    candidatos.sort(key=lambda x: x.stat().st_mtime)

    if not criterio or criterio.strip().upper() == "AUTO_ULTIMO":
        return asegurar_descarga_icloud(candidatos[0])

    criterio_limpio = criterio.strip().lower()
    for c in candidatos:
        nombre_visible = c.name[1:-7] if (c.name.startswith(".") and c.name.endswith(".icloud")) else c.name
        if nombre_visible.lower() == criterio_limpio or Path(nombre_visible).stem.lower() == criterio_limpio:
            return asegurar_descarga_icloud(c)

    raise FileNotFoundError(f"No se encontró '{criterio}' dentro de {DIR_POR_EDITAR}")


def extraer_audio_mp3(video_path: Path, mp3_salida: Path):
    ffmpeg_bin = obtener_ffmpeg_bin()
    cmd = [
        ffmpeg_bin, "-y", "-i", str(video_path),
        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k",
        str(mp3_salida)
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Error en FFmpeg extrayendo audio: {res.stderr[-400:]}")


def obtener_parametros_ritmo(ritmo_str: str) -> dict:
    r = (ritmo_str or "").lower()
    if "ágil" in r or "agil" in r or "dinámic" in r or "dinamic" in r:
        return {"max_pausa": 0.25, "pad_antes": 0.06, "pad_despues": 0.08, "min_silencio_ff": 0.22}
    if "empátic" in r or "empatic" in r or "pausad" in r or "calma" in r:
        return {"max_pausa": 0.50, "pad_antes": 0.10, "pad_despues": 0.14, "min_silencio_ff": 0.45}
    # Estándar Mixto (default): cortes limpios sin robar aire natural
    return {"max_pausa": 0.35, "pad_antes": 0.08, "pad_despues": 0.10, "min_silencio_ff": 0.30}


def detectar_silencios_ffmpeg(audio_path: Path, duracion_total: float, min_silencio: float = 0.30) -> list:
    """
    Mide el volumen real del audio y detecta todos los intervalos de silencio
    exactos (en segundos) directamente sobre la onda sonora con FFmpeg.
    """
    ffmpeg_bin = obtener_ffmpeg_bin()

    # 1. Calibrar umbral de silencio según el volumen real de la grabación
    cmd_vol = [ffmpeg_bin, "-i", str(audio_path), "-af", "volumedetect", "-f", "null", "-"]
    res_vol = subprocess.run(cmd_vol, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    m_mean = re.search(r"mean_volume:\s*([-\d\.]+)\s*dB", res_vol.stderr)
    mean_db = float(m_mean.group(1)) if m_mean else -22.0
    umbral_db = max(-42.0, min(-24.0, round(mean_db - 11.0, 1)))

    # 2. Detectar silencios reales
    cmd_sil = [
        ffmpeg_bin, "-i", str(audio_path),
        "-af", f"silencedetect=noise={umbral_db}dB:d={min_silencio:.2f}",
        "-f", "null", "-"
    ]
    res_sil = subprocess.run(cmd_sil, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    silencios = []
    ini_actual = None
    for linea in res_sil.stderr.splitlines():
        m_ini = re.search(r"silence_start:\s*([\d\.]+)", linea)
        if m_ini:
            ini_actual = float(m_ini.group(1))
            continue
        m_fin = re.search(r"silence_end:\s*([\d\.]+)", linea)
        if m_fin and ini_actual is not None:
            fin_actual = float(m_fin.group(1))
            if fin_actual > ini_actual:
                silencios.append((ini_actual, min(fin_actual, duracion_total)))
            ini_actual = None

    if ini_actual is not None and ini_actual < duracion_total:
        silencios.append((ini_actual, duracion_total))

    print(f"🔇 Audio calibrado (media {mean_db:.1f} dB -> umbral silencio {umbral_db:.1f} dB): {len(silencios)} silencios detectados.")
    return silencios


def transcribir_con_whisper(client: OpenAI, mp3_path: Path) -> dict:
    print("🎙️ Transcribiendo audio con marcas de tiempo por palabra (Whisper)...")
    with open(mp3_path, "rb") as audio_file:
        resp = client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
            language="es",
            response_format="verbose_json",
            timestamp_granularities=["word", "segment"]
        )
    return resp.model_dump() if hasattr(resp, "model_dump") else dict(resp)


def alinear_puntuacion_whisper(transcripcion: dict) -> list:
    """
    Combina los timestamps exactos de `words` con la puntuación y mayúsculas
    de `segments` para no perder signos (¿ ? ¡ ! , .) ni una sola palabra.
    """
    raw_words = transcripcion.get("words") or []
    raw_segments = transcripcion.get("segments") or []

    # Respaldo si Whisper no devolviera words
    if not raw_words and raw_segments:
        estimadas = []
        for seg in raw_segments:
            tokens = (seg.get("text") or "").strip().split()
            if not tokens:
                continue
            s_ini = float(seg.get("start", 0.0))
            s_fin = float(seg.get("end", s_ini + 0.5))
            paso = max(0.05, (s_fin - s_ini) / len(tokens))
            for i, tk in enumerate(tokens):
                estimadas.append({
                    "word": tk,
                    "start": s_ini + i * paso,
                    "end": min(s_fin, s_ini + (i + 1) * paso)
                })
        return estimadas

    # Extraer todos los tokens con puntuación desde segments
    seg_tokens = []
    for seg in raw_segments:
        txt = (seg.get("text") or "").strip()
        if txt:
            seg_tokens.extend(txt.split())

    alineadas = []
    idx_seg = 0
    total_seg = len(seg_tokens)

    for w in raw_words:
        texto_w = (w.get("word") or "").strip()
        if not texto_w:
            continue
        start_w = float(w.get("start", 0.0))
        end_w = max(start_w + 0.04, float(w.get("end", start_w + 0.15)))
        norm_w = normalizar_palabra(texto_w)

        texto_final = texto_w
        if norm_w and idx_seg < total_seg:
            # Buscar coincidencia en una ventana pequeña hacia adelante
            for offset in range(0, min(6, total_seg - idx_seg)):
                cand = seg_tokens[idx_seg + offset]
                if normalizar_palabra(cand) == norm_w:
                    texto_final = cand
                    idx_seg = idx_seg + offset + 1
                    break

        alineadas.append({
            "word": texto_final,
            "start": start_w,
            "end": end_w
        })

    return alineadas


def agrupar_en_frases(palabras: list, umbral_pausa_frase: float = 0.55) -> list:
    """
    Agrupa las palabras en frases naturales numeradas para que GPT-4o tome
    decisiones editoriales limpias (qué tomas eliminar, dónde hacer zoom).
    """
    if not palabras:
        return []

    frases = []
    actual = [palabras[0]]

    for i in range(1, len(palabras)):
        prev = palabras[i - 1]
        curr = palabras[i]
        gap = curr["start"] - prev["end"]
        termina_oracion = bool(re.search(r"[\.\?\!]$", prev["word"]))
        muy_larga = len(actual) >= 18

        if gap >= umbral_pausa_frase or termina_oracion or muy_larga:
            frases.append({
                "id": len(frases),
                "inicio": round(actual[0]["start"], 2),
                "fin": round(actual[-1]["end"], 2),
                "texto": " ".join(p["word"] for p in actual),
                "word_indices": [idx for idx in range(i - len(actual), i)]
            })
            actual = [curr]
        else:
            actual.append(curr)

    if actual:
        ini_idx = len(palabras) - len(actual)
        frases.append({
            "id": len(frases),
            "inicio": round(actual[0]["start"], 2),
            "fin": round(actual[-1]["end"], 2),
            "texto": " ".join(p["word"] for p in actual),
            "word_indices": [idx for idx in range(ini_idx, len(palabras))]
        })

    return frases


def obtener_decision_editorial_ia(client: OpenAI, frases: list, fila: dict) -> dict:
    """
    GPT-4o decide ÚNICAMENTE lo editorial (sin inventar timestamps):
    - Qué frases son errores/repeticiones/muletillas largas a eliminar.
    - Qué frases merecen un zoom empático sutil.
    - Título gancho (si Cristina no puso uno manual).
    - Lista de palabras clave emocionales/psicológicas para resaltar en los subtítulos.
    """
    print("🧠 Evaluando guion y estilo con Estándar Maestro (GPT-4o)...")
    estandar_texto = ESTANDAR_PATH.read_text(encoding="utf-8") if ESTANDAR_PATH.exists() else ""

    listado_frases = "\n".join(
        f"[{f['id']}] ({f['inicio']:.2f}s - {f['fin']:.2f}s): {f['texto']}"
        for f in frases
    )

    prompt_sistema = f"""
Eres la directora editorial de Reels de @psicologa_cristinacastillo (psicóloga clínica).
Los cortes de silencio y la sincronización de subtítulos los hará el motor automáticamente;
tu trabajo es SOLO tomar decisiones editoriales inteligentes sobre las frases numeradas.

LINEAMIENTOS DE MARCA:
{estandar_texto}
"""

    prompt_usuario = f"""
PARÁMETROS DE ESTA ORDEN:
- Ritmo solicitado: {fila.get('Ritmo', 'Estándar Mixto')}
- Título Gancho manual (si tiene texto, úsalo EXACTO): "{fila.get('Titulo_Gancho', '')}"
- Notas particulares de Cristina: "{fila.get('Notas_Extra', 'Ninguna')}"

TRANSCRIPCIÓN POR FRASES NUMERADAS:
{listado_frases}

Devuelve ÚNICAMENTE un JSON válido con esta estructura exacta:
{{
  "titulo_gancho": "Texto corto, empático y directo (máximo 6 palabras)",
  "frases_eliminar": [0],
  "frases_zoom": [2, 5],
  "palabras_clave": ["ansiedad", "culpa", "límites", "calma"],
  "resumen_edicion": "Resumen de 1 línea sobre el enfoque y cortes editoriales"
}}

REGLAS IMPORTANTES:
1. En "frases_eliminar", incluye SOLO los IDs de frases donde haya tomas repetidas, equivocaciones evidentes, comentarios fuera de cámara ("espera", "otra vez") o lo pedido explícitamente en las notas. Si todo el contenido sirve, devuelve []. NUNCA elimines la mayoría del video.
2. En "frases_zoom", elige entre 20% y 35% de las frases que sí se conservan (los puntos de mayor énfasis emocional o cierre), evitando dos zooms seguidos si no es necesario.
3. En "palabras_clave", lista entre 15 y 30 palabras sueltas (1 sola palabra por elemento) que aparezcan literalmente en la transcripción y sean emocional o conceptualmente importantes para resaltar en color de acento dentro de los subtítulos.
"""

    completion = client.chat.completions.create(
        model="gpt-4o",
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": prompt_sistema},
            {"role": "user", "content": prompt_usuario}
        ]
    )
    decision = json.loads(completion.choices[0].message.content)

    # Respetar siempre el título gancho manual si Cristina lo escribió
    gancho_manual = str(fila.get("Titulo_Gancho", "") or "").strip()
    if gancho_manual:
        decision["titulo_gancho"] = gancho_manual

    return decision


def restar_silencios(intervalos: list, silencios: list, pad_antes: float, pad_despues: float) -> list:
    """
    Recorta cualquier silencio detectado por FFmpeg que caiga dentro de un intervalo
    de habla, dejando un pequeño margen natural (pad_antes / pad_despues) para no cortar vocales.
    """
    resultado = list(intervalos)
    for s_ini, s_fin in silencios:
        # Zona realmente muda que se puede cortar sin morder palabras
        corte_ini = s_ini + pad_despues
        corte_fin = s_fin - pad_antes
        if corte_fin <= corte_ini + 0.08:
            continue

        nuevos = []
        for a, b, zoom in resultado:
            if b <= corte_ini or a >= corte_fin:
                nuevos.append((a, b, zoom))
            else:
                if a < corte_ini:
                    nuevos.append((a, corte_ini, zoom))
                if b > corte_fin:
                    nuevos.append((corte_fin, b, zoom))
        resultado = nuevos

    return [(a, b, z) for (a, b, z) in resultado if (b - a) >= 0.14]


def construir_tramos_sin_silencios(
    palabras: list,
    frases: list,
    decision: dict,
    silencios_ff: list,
    duracion_video: float,
    params_ritmo: dict
) -> tuple:
    """
    Construye los cortes exactos de video eliminando:
    1) Frases descartadas por GPT-4o (errores/repeticiones).
    2) Toda pausa mayor a `max_pausa` entre palabras habladas.
    3) Todo silencio real detectado por FFmpeg en la onda de audio.

    Devuelve (tramos_finales, palabras_conservadas).
    """
    eliminar_ids = set(int(x) for x in decision.get("frases_eliminar", []) if str(x).isdigit())
    zoom_ids = set(int(x) for x in decision.get("frases_zoom", []) if str(x).isdigit())

    # Seguridad: si la IA intentó eliminar todas las frases, ignorar eliminación
    if len(eliminar_ids) >= len(frases):
        eliminar_ids = set()

    max_pausa = params_ritmo["max_pausa"]
    pad_antes = params_ritmo["pad_antes"]
    pad_despues = params_ritmo["pad_despues"]

    # Marcar qué palabras se conservan y cuáles tienen zoom
    palabras_keep = []
    for f in frases:
        if f["id"] in eliminar_ids:
            continue
        es_zoom = f["id"] in zoom_ids
        for w_idx in f["word_indices"]:
            p = dict(palabras[w_idx])
            p["zoom_suave"] = es_zoom
            p["frase_id"] = f["id"]
            palabras_keep.append(p)

    if not palabras_keep:
        return [{"inicio": 0.0, "fin": duracion_video, "zoom_suave": False}], []

    # 1. Construir islas de habla desde palabras consecutivas (cortando pausas > max_pausa)
    islas = []
    ini_isla = max(0.0, palabras_keep[0]["start"] - pad_antes)
    fin_isla = min(duracion_video, palabras_keep[0]["end"] + pad_despues)
    zoom_isla = palabras_keep[0]["zoom_suave"]
    frase_prev = palabras_keep[0]["frase_id"]

    for p in palabras_keep[1:]:
        p_ini = max(0.0, p["start"] - pad_antes)
        p_fin = min(duracion_video, p["end"] + pad_despues)
        gap_real = p["start"] - (fin_isla - pad_despues)
        salto_frase_eliminada = (p["frase_id"] - frase_prev) > 1
        cambio_zoom_con_pausa = (p["zoom_suave"] != zoom_isla) and (gap_real >= 0.22)

        if gap_real > max_pausa or salto_frase_eliminada or cambio_zoom_con_pausa:
            islas.append((ini_isla, fin_isla, zoom_isla))
            ini_isla = p_ini
            fin_isla = p_fin
            zoom_isla = p["zoom_suave"]
        else:
            fin_isla = max(fin_isla, p_fin)
            if p["zoom_suave"]:
                zoom_isla = True
        frase_prev = p["frase_id"]

    islas.append((ini_isla, fin_isla, zoom_isla))

    # 2. Refinar con FFmpeg silencedetect para eliminar silencios ocultos dentro de islas
    islas_limpias = restar_silencios(islas, silencios_ff, pad_antes, pad_despues)

    # 3. Normalizar y evitar solapes entre tramos
    tramos = []
    for a, b, z in sorted(islas_limpias, key=lambda x: x[0]):
        a = max(0.0, min(a, duracion_video))
        b = max(a, min(b, duracion_video))
        if tramos and a < tramos[-1]["fin"]:
            a = tramos[-1]["fin"]
        if (b - a) >= 0.14:
            tramos.append({
                "inicio": round(a, 3),
                "fin": round(b, 3),
                "zoom_suave": bool(z)
            })

    return tramos, palabras_keep


def mapear_palabra_a_timeline(w_start: float, w_end: float, mapa_tramos: list):
    """
    Mapea una palabra hablada al tramo correspondiente en el timeline recortado.
    Devuelve (tl_ini, tl_fin, tramo_idx) o None si la palabra fue eliminada.
    """
    centro = (w_start + w_end) / 2.0
    mejor_idx = None
    mejor_dist = 999.0

    for idx, tr in enumerate(mapa_tramos):
        if tr["orig_ini"] <= centro <= tr["orig_fin"]:
            mejor_idx = idx
            break
        # Pequeña tolerancia en los bordes del corte (0.18s)
        dist = min(abs(centro - tr["orig_ini"]), abs(centro - tr["orig_fin"]))
        if dist < 0.18 and dist < mejor_dist:
            mejor_dist = dist
            mejor_idx = idx

    if mejor_idx is None:
        return None

    tr = mapa_tramos[mejor_idx]
    orig_ini_clamped = min(max(w_start, tr["orig_ini"]), tr["orig_fin"])
    orig_fin_clamped = min(max(w_end, orig_ini_clamped + 0.04), tr["orig_fin"])

    tl_ini = tr["tl_ini"] + (orig_ini_clamped - tr["orig_ini"])
    tl_fin = tr["tl_ini"] + (orig_fin_clamped - tr["orig_ini"])
    if tl_fin <= tl_ini:
        tl_fin = min(tr["tl_fin"], tl_ini + 0.06)

    return tl_ini, tl_fin, mejor_idx


CONECTORES_COLGANTES = {
    "el", "la", "los", "las", "un", "una", "de", "del", "en", "con", "por",
    "para", "a", "y", "o", "que", "te", "se", "me", "nos", "tu", "su", "mi", "es"
}


def generar_subtitulos_desde_palabras(
    palabras_keep: list,
    mapa_tramos: list,
    palabras_clave: list,
    max_palabras_bloque: int = 4,
    max_chars_bloque: int = 26
) -> list:
    """
    Construye subtítulos continuos, equilibrados y 100% completos (2 a 4 palabras
    por bloque, evitando palabras huérfanas sueltas) directamente desde las palabras
    mapeadas al timeline, resaltando 1 palabra clave por bloque cuando coincida.
    """
    kw_set = {normalizar_palabra(k) for k in (palabras_clave or []) if normalizar_palabra(k)}

    mapped_words = []
    for p in palabras_keep:
        m = mapear_palabra_a_timeline(p["start"], p["end"], mapa_tramos)
        if m is None:
            continue
        tl_ini, tl_fin, tr_idx = m
        mapped_words.append({
            "word": p["word"],
            "tl_ini": tl_ini,
            "tl_fin": tl_fin,
            "tr_idx": tr_idx
        })

    if not mapped_words:
        return []

    # 1. Dividir primero en cláusulas naturales (por corte de tramo, pausa o puntuación)
    clausulas = []
    actual = [mapped_words[0]]
    for w in mapped_words[1:]:
        prev = actual[-1]
        cambio_tramo = w["tr_idx"] != prev["tr_idx"]
        gap_tl = w["tl_ini"] - prev["tl_fin"]
        cierra_fuerte = bool(re.search(r"[\.\?\!]$", prev["word"]))
        cierra_coma = bool(re.search(r"[,;:]$", prev["word"])) and len(actual) >= 2
        if cambio_tramo or gap_tl >= 0.35 or cierra_fuerte or cierra_coma:
            clausulas.append(actual)
            actual = [w]
        else:
            actual.append(w)
    clausulas.append(actual)

    # 2. Repartir cada cláusula en bloques equilibrados (evitando bloques de 1 palabra huérfana)
    grupos_raw = []
    for cl in clausulas:
        subgrupos = []
        g = [cl[0]]
        for w in cl[1:]:
            texto_tent = " ".join(x["word"] for x in g) + " " + w["word"]
            if len(g) >= max_palabras_bloque or len(texto_tent) > max_chars_bloque:
                subgrupos.append(g)
                g = [w]
            else:
                g.append(w)
        subgrupos.append(g)

        # Balancear si el último subgrupo quedó de 1 sola palabra o el anterior termina en conector colgante
        for i in range(len(subgrupos) - 1):
            a = subgrupos[i]
            b = subgrupos[i + 1]
            if len(b) == 1 and len(a) >= 3:
                b.insert(0, a.pop())
            elif len(a) >= 3 and normalizar_palabra(a[-1]["word"]) in CONECTORES_COLGANTES and len(b) < max_palabras_bloque:
                b.insert(0, a.pop())

        grupos_raw.extend([sg for sg in subgrupos if sg])

    # 3. Convertir a bloques finales con palabra clave resaltada
    bloques = []
    for g in grupos_raw:
        texto = " ".join(x["word"] for x in g).strip()
        if not texto:
            continue
        kw_elegida = ""
        for x in g:
            nw = normalizar_palabra(x["word"])
            if nw in kw_set and len(nw) >= 4:
                kw_elegida = re.sub(r"^[^\wáéíóúüñÁÉÍÓÚÜÑ]+|[^\wáéíóúüñÁÉÍÓÚÜÑ]+$", "", x["word"])
                break
        bloques.append({
            "tl_ini": g[0]["tl_ini"],
            "tl_fin": max(g[-1]["tl_fin"], g[0]["tl_ini"] + 0.22),
            "texto": texto,
            "palabra_resaltada": kw_elegida
        })

    # 4. Ordenar y blindar estrictamente contra cualquier solape (incluso de 1 microsegundo)
    bloques.sort(key=lambda b: (b["tl_ini"], b["tl_fin"]))
    limpios = []
    margen_s = 0.005  # 5ms de respiro garantizado entre subtítulos

    for b in bloques:
        ini = max(0.0, float(b["tl_ini"]))
        fin = max(ini + 0.06, float(b["tl_fin"]))

        if limpios:
            prev = limpios[-1]
            # Si el bloque anterior se pasa del inicio actual, recortarlo primero
            if prev["tl_fin"] > ini - margen_s:
                if ini - margen_s >= prev["tl_ini"] + 0.08:
                    prev["tl_fin"] = ini - margen_s
                else:
                    # El bloque anterior es demasiado corto para recortarse más: empujar inicio actual
                    ini = prev["tl_fin"] + margen_s
                    if fin < ini + 0.08:
                        fin = ini + 0.08
            else:
                # Si hay un micro hueco (< 0.28s), extender el anterior hasta justo antes del actual
                gap = ini - prev["tl_fin"]
                if 0.0 < gap <= 0.28 and (ini - margen_s) > prev["tl_fin"]:
                    prev["tl_fin"] = ini - margen_s

        limpios.append({
            "tl_ini": ini,
            "tl_fin": fin,
            "texto": b["texto"],
            "palabra_resaltada": b["palabra_resaltada"]
        })

    return limpios


def crear_segmento_texto_legible(texto: str, rango: Timerange, size: float, color: tuple, transform_y: float, bold: bool = True, alpha: float = 1.0, con_borde: bool = True):
    """
    Crea un TextSegment con borde oscuro y sombra suave (si la versión de pycapcut
    los soporta) para garantizar lectura perfecta sobre cualquier fondo.
    """
    estilo = cc.TextStyle(size=size, bold=bold, color=color, alpha=alpha, align=1)
    clip = cc.ClipSettings(transform_y=transform_y)

    if con_borde:
        kwargs_extra = {}
        if hasattr(cc, "TextBorder"):
            try:
                kwargs_extra["border"] = cc.TextBorder(alpha=1.0, color=(0.08, 0.08, 0.08), width=35.0)
            except Exception:
                pass
        if hasattr(cc, "TextShadow"):
            try:
                kwargs_extra["shadow"] = cc.TextShadow(alpha=0.65, color=(0.0, 0.0, 0.0), diffuse=15.0, distance=6.0, angle=-45.0)
            except Exception:
                pass
        if kwargs_extra:
            try:
                return cc.TextSegment(texto, rango, style=estilo, clip_settings=clip, **kwargs_extra)
            except Exception:
                pass

    return cc.TextSegment(texto, rango, style=estilo, clip_settings=clip)


def aplicar_resaltado_y_compatibilidad_mac(draft_dir: Path, mapa_resaltados: dict, color_acento: list, rutas_medios: list):
    content_file = draft_dir / "draft_content.json"
    info_file = draft_dir / "draft_info.json"
    if not content_file.exists():
        return

    data = json.loads(content_file.read_text(encoding="utf-8"))

    # 1. Resaltado de palabra clave en subtítulos (soportando borde y estilos UTF-16)
    textos_mat = data.get("materials", {}).get("texts", [])
    for t_mat in textos_mat:
        raw_content = t_mat.get("content", "")
        if not isinstance(raw_content, str) or not raw_content.startswith("{"):
            continue
        try:
            c_obj = json.loads(raw_content)
            texto_plano = c_obj.get("text", "")
            palabra_kw = mapa_resaltados.get(texto_plano, "").strip()
            estilos = c_obj.get("styles", [])
            if palabra_kw and estilos and palabra_kw.lower() in texto_plano.lower():
                estilo_base = estilos[0]
                idx_char = texto_plano.lower().find(palabra_kw.lower())
                fin_char = idx_char + len(palabra_kw)

                rango_total = estilo_base.get("range", [0, len(texto_plano)])[1]
                usa_utf16 = rango_total == (len(texto_plano.encode("utf-16-le")) // 2)

                def medir(sub: str) -> int:
                    return (len(sub.encode("utf-16-le")) // 2) if usa_utf16 else len(sub)

                r_ini = medir(texto_plano[:idx_char])
                r_fin = medir(texto_plano[:fin_char])
                r_tot = medir(texto_plano)

                nuevos_estilos = []
                if r_ini > 0:
                    s_antes = json.loads(json.dumps(estilo_base))
                    s_antes["range"] = [0, r_ini]
                    nuevos_estilos.append(s_antes)

                s_kw = json.loads(json.dumps(estilo_base))
                s_kw["range"] = [r_ini, r_fin]
                s_kw["bold"] = True
                if "fill" in s_kw:
                    s_kw["fill"] = {
                        "alpha": 1.0,
                        "content": {"render_type": "solid", "solid": {"alpha": 1.0, "color": color_acento}}
                    }
                nuevos_estilos.append(s_kw)

                if r_fin < r_tot:
                    s_despues = json.loads(json.dumps(estilo_base))
                    s_despues["range"] = [r_fin, r_tot]
                    nuevos_estilos.append(s_despues)

                c_obj["styles"] = nuevos_estilos
                t_mat["content"] = json.dumps(c_obj, ensure_ascii=False)
        except Exception:
            continue

    # 2. Copiar app_version y new_version desde Molde_Base si existe
    molde_dir = CAPCUT_DRAFTS_DIR / "Molde_Base"
    for candidato_molde in [molde_dir / "draft_info.json", molde_dir / "draft_content.json"]:
        if candidato_molde.exists():
            try:
                txt_m = candidato_molde.read_text(encoding="utf-8")
                if txt_m.lstrip().startswith("{"):
                    m_data = json.loads(txt_m)
                    if "app_version" in m_data:
                        data["app_version"] = m_data["app_version"]
                    if "new_version" in m_data:
                        data["new_version"] = m_data["new_version"]
                    break
            except Exception:
                pass

    json_final = json.dumps(data, ensure_ascii=False, indent=2)
    content_file.write_text(json_final, encoding="utf-8")
    info_file.write_text(json_final, encoding="utf-8")

    # 3. Registrar medios en draft_meta_info.json para compatibilidad con CapCut 9.x+
    meta_file = draft_dir / "draft_meta_info.json"
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            mats = meta.get("draft_materials", [])
            tiene_items = any(isinstance(g, dict) and g.get("value") for g in mats)
            if not tiene_items and rutas_medios:
                valores = []
                for rp in rutas_medios:
                    p_obj = Path(rp)
                    if p_obj.exists():
                        valores.append({
                            "create_time": int(time.time()),
                            "duration": 0,
                            "extra_info": p_obj.name,
                            "file_Path": str(p_obj),
                            "height": 1920,
                            "id": str(uuid.uuid4()).upper(),
                            "import_time": int(time.time()),
                            "import_time_ms": int(time.time() * 1000),
                            "item_source": 1,
                            "md5": "",
                            "metetype": "photo" if p_obj.suffix.lower() in {".png", ".jpg", ".jpeg"} else "video",
                            "roughcut_time_range": {"duration": -1, "start": -1},
                            "sub_time_range": {"duration": -1, "start": -1},
                            "type": 0,
                            "width": 1080
                        })
                meta["draft_materials"] = [{"type": 0, "value": valores}]
                meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass


def construir_borrador_capcut(
    video_path: Path,
    tramos: list,
    palabras_keep: list,
    decision: dict,
    orden_id: str,
    config: dict
) -> tuple:
    CAPCUT_DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    fecha_corta = datetime.now().strftime("%m%d_%H%M")
    nombre_borrador = f"Reel_{orden_id}_{fecha_corta}"

    print(f"🎬 Armando proyecto '{nombre_borrador}' en CapCut Desktop...")
    draft_folder = cc.DraftFolder(str(CAPCUT_DRAFTS_DIR))
    script = draft_folder.create_draft(nombre_borrador, 1080, 1920, fps=30, allow_replace=True)

    script.add_track(cc.TrackType.video, "video_principal")
    script.add_track(cc.TrackType.video, "marca_agua")
    script.add_track(cc.TrackType.text, "marca_agua_txt")
    script.add_track(cc.TrackType.text, "subtitulos")
    script.add_track(cc.TrackType.text, "gancho")

    video_mat = cc.VideoMaterial(str(video_path))
    dur_max_us = int(video_mat.duration)
    dur_max_s = dur_max_us / float(SEC)
    rutas_usadas = [str(video_path)]

    cursor_tl_us = 0
    mapa_tramos = []

    for tramo in tramos:
        ini_us = max(0, min(int(round(float(tramo["inicio"]) * SEC)), dur_max_us))
        fin_us = max(ini_us, min(int(round(float(tramo["fin"]) * SEC)), dur_max_us))
        dur_us = fin_us - ini_us
        if dur_us < int(0.12 * SEC):
            continue

        seg_v = cc.VideoSegment(
            video_mat,
            target_timerange=t_range_us(cursor_tl_us, dur_us),
            source_timerange=t_range_us(ini_us, dur_us),
            volume=1.0
        )

        # Zoom empático sutil solo en tramos con suficiente duración (>= 1.5s)
        if tramo.get("zoom_suave") and dur_us >= int(1.5 * SEC):
            try:
                seg_v.add_keyframe(cc.KeyframeProperty.uniform_scale, 0, 1.0)
                seg_v.add_keyframe(cc.KeyframeProperty.uniform_scale, dur_us, 1.09)
            except Exception:
                seg_v.add_keyframe(cc.KeyframeProperty.scale_x, 0, 1.0)
                seg_v.add_keyframe(cc.KeyframeProperty.scale_y, 0, 1.0)
                seg_v.add_keyframe(cc.KeyframeProperty.scale_x, dur_us, 1.09)
                seg_v.add_keyframe(cc.KeyframeProperty.scale_y, dur_us, 1.09)

        script.add_segment(seg_v, "video_principal")
        mapa_tramos.append({
            "orig_ini": ini_us / float(SEC),
            "orig_fin": fin_us / float(SEC),
            "tl_ini": cursor_tl_us / float(SEC),
            "tl_fin": (cursor_tl_us + dur_us) / float(SEC)
        })
        cursor_tl_us += dur_us

    duracion_habla = cursor_tl_us / float(SEC)

    # 1. Gancho fijo primeros 3 segundos (con borde oscuro legible)
    texto_gancho = (decision.get("titulo_gancho") or "").strip()
    if texto_gancho and duracion_habla > 0.5:
        dur_gancho = min(3.0, duracion_habla)
        color_gancho = tuple(config.get("color_gancho_rgb", [1.0, 0.92, 0.55]))
        seg_gancho = crear_segmento_texto_legible(
            texto_gancho,
            t_range(0.0, dur_gancho),
            size=10.5,
            color=color_gancho,
            transform_y=0.56,
            bold=True,
            con_borde=True
        )
        script.add_segment(seg_gancho, "gancho")

    # 2. Marca de agua desde el segundo 3.0 hasta el fin del habla
    png_marca = DIR_ELEMENTOS / "marca_agua.png"
    if duracion_habla > 3.2:
        dur_wm = duracion_habla - 3.0
        if png_marca.exists():
            wm_mat = cc.VideoMaterial(str(png_marca))
            rutas_usadas.append(str(png_marca))
            seg_wm = cc.VideoSegment(
                wm_mat,
                target_timerange=t_range(3.0, dur_wm),
                source_timerange=t_range(0.0, dur_wm),
                clip_settings=cc.ClipSettings(scale_x=0.35, scale_y=0.35, transform_y=-0.78, alpha=0.85)
            )
            script.add_segment(seg_wm, "marca_agua")
        else:
            seg_wm_txt = crear_segmento_texto_legible(
                "@psicologa_cristinacastillo",
                t_range(3.0, dur_wm),
                size=5.0,
                color=(1.0, 1.0, 1.0),
                transform_y=-0.78,
                bold=False,
                alpha=0.80,
                con_borde=True
            )
            script.add_segment(seg_wm_txt, "marca_agua_txt")

    # 3. Subtítulos 100% completos sincronizados desde TODAS las palabras habladas
    bloques_sub = generar_subtitulos_desde_palabras(
        palabras_keep,
        mapa_tramos,
        decision.get("palabras_clave", [])
    )

    mapa_resaltados = {}
    subs_agregados = 0
    ultimo_sub_fin_us = 0
    min_sub_dur_us = int(0.08 * SEC)

    for b in bloques_sub:
        ini_us = max(0, int(round(b["tl_ini"] * SEC)))
        fin_us = max(ini_us + min_sub_dur_us, int(round(b["tl_fin"] * SEC)))

        # Garantía matemática de cero solapamiento en microsegundos
        if ini_us < ultimo_sub_fin_us:
            ini_us = ultimo_sub_fin_us
        if fin_us > cursor_tl_us:
            fin_us = cursor_tl_us
        dur_us = fin_us - ini_us
        if dur_us < min_sub_dur_us:
            continue

        seg_sub = crear_segmento_texto_legible(
            b["texto"],
            t_range_us(ini_us, dur_us),
            size=8.2,
            color=(1.0, 1.0, 1.0),
            transform_y=-0.46,
            bold=True,
            con_borde=True
        )
        script.add_segment(seg_sub, "subtitulos")
        ultimo_sub_fin_us = ini_us + dur_us
        subs_agregados += 1
        if b["palabra_resaltada"]:
            mapa_resaltados[b["texto"]] = b["palabra_resaltada"]

    # 4. Cortinilla final (Outro)
    outro_path = DIR_ELEMENTOS / "outro_cristina.mp4"
    if outro_path.exists():
        outro_mat = cc.VideoMaterial(str(outro_path))
        rutas_usadas.append(str(outro_path))
        seg_outro = cc.VideoSegment(
            outro_mat,
            target_timerange=t_range_us(cursor_tl_us, int(outro_mat.duration)),
            source_timerange=t_range_us(0, int(outro_mat.duration)),
            volume=1.0
        )
        script.add_segment(seg_outro, "video_principal")

    script.save()

    color_acento = config.get("color_resaltado_rgb", [1.0, 0.84, 0.25])
    aplicar_resaltado_y_compatibilidad_mac(
        CAPCUT_DRAFTS_DIR / nombre_borrador,
        mapa_resaltados,
        color_acento,
        rutas_usadas
    )

    print(f"⏱️ Duración: {dur_max_s:.1f}s crudo -> {duracion_habla:.1f}s editado ({len(mapa_tramos)} cortes limpios)")
    print(f"💬 Subtítulos generados: {subs_agregados} bloques sincronizados (100% del habla)")
    return nombre_borrador, len(mapa_tramos), subs_agregados, dur_max_s, duracion_habla


def main():
    print("=========================================================")
    print("🎬 MOTOR DE EDICIÓN CAPCUT MAC v2 - CRISTINA CASTILLO")
    print("=========================================================")

    config = cargar_config()
    client = OpenAI(api_key=config["openai_api_key"])

    registros = leer_ordenes_sheets(config)
    pendientes = [r for r in registros if str(r.get("Estado", "")).strip().lower() == "pendiente"]

    if not pendientes:
        print("✨ No hay órdenes 'Pendiente' en Google Sheets en este momento.")
        return

    print(f"📋 Se encontraron {len(pendientes)} orden(es) pendiente(s).")
    DIR_PROCESADOS.mkdir(parents=True, exist_ok=True)
    tmp_audio = Path("/tmp/audio_reel_cristina_temp.mp3")

    for fila in pendientes:
        row_index = int(fila["_row_index"])
        orden_id = str(fila.get("ID", "SINID"))
        criterio_archivo = str(fila.get("Archivo_iCloud", "AUTO_ULTIMO"))
        ritmo_str = str(fila.get("Ritmo", "Estándar Mixto"))
        print(f"\n▶️ Procesando Orden #{orden_id} ({criterio_archivo}) | Ritmo: {ritmo_str}...")

        video_original = None
        destino_final_video = None
        try:
            actualizar_fila_sheets(config, row_index, {"Estado": "⏳ Procesando..."})
            video_original = buscar_video_en_icloud(criterio_archivo)
            print(f"📹 Video localizado: {video_original.name}")

            destino_final_video = DIR_PROCESADOS / f"{orden_id}_{video_original.name}"
            shutil.move(str(video_original), str(destino_final_video))

            extraer_audio_mp3(destino_final_video, tmp_audio)
            dur_video = cc.VideoMaterial(str(destino_final_video)).duration / float(SEC)

            params_ritmo = obtener_parametros_ritmo(ritmo_str)
            silencios_ff = detectar_silencios_ffmpeg(tmp_audio, dur_video, params_ritmo["min_silencio_ff"])

            transcripcion = transcribir_con_whisper(client, tmp_audio)
            palabras = alinear_puntuacion_whisper(transcripcion)
            frases = agrupar_en_frases(palabras)
            print(f"📝 Transcripción alineada: {len(palabras)} palabras en {len(frases)} frases.")

            decision = obtener_decision_editorial_ia(client, frases, fila)
            tramos, palabras_keep = construir_tramos_sin_silencios(
                palabras, frases, decision, silencios_ff, dur_video, params_ritmo
            )

            nombre_proyecto, num_cortes, num_subs, dur_orig, dur_edit = construir_borrador_capcut(
                destino_final_video, tramos, palabras_keep, decision, orden_id, config
            )

            gancho_usado = decision.get("titulo_gancho", "")
            resumen = (
                f"Proyecto: {nombre_proyecto} | {dur_orig:.0f}s->{dur_edit:.0f}s | "
                f"{num_cortes} cortes | {num_subs} subtítulos | Gancho: '{gancho_usado}'"
            )

            actualizar_fila_sheets(config, row_index, {
                "Estado": "✅ Listo en CapCut Mac",
                "Resumen_IA": resumen,
                "Archivo_iCloud": destino_final_video.name
            })
            print(f"✅ ¡Orden #{orden_id} completada! Proyecto creado: {nombre_proyecto}")

        except Exception as e:
            # Si falló después de mover el video, devolverlo a 01_Por_Editar para reintentar fácil
            if destino_final_video and video_original and destino_final_video.exists() and not video_original.exists():
                try:
                    shutil.move(str(destino_final_video), str(video_original))
                    print(f"↩️ Video devuelto a 01_Por_Editar: {video_original.name}")
                except Exception:
                    pass
            msg_err = f"❌ Error: {str(e)[:180]}"
            print(msg_err)
            try:
                actualizar_fila_sheets(config, row_index, {
                    "Estado": "⚠️ Error",
                    "Resumen_IA": msg_err
                })
            except Exception:
                pass

    if tmp_audio.exists():
        tmp_audio.unlink()


if __name__ == "__main__":
    main()
