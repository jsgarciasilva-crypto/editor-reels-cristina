#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Motor Autónomo de Edición para CapCut macOS (@psicologa_cristinacastillo)
Compatible con Mac Intel y Mac Apple Silicon (sin necesidad de Homebrew).
Lee órdenes pendientes desde Google Sheets (vía Apps Script Web App),
descarga el video desde iCloud Drive si está en la nube, transcribe con OpenAI Whisper,
aplica el Prompt Maestro con GPT-4o y construye el borrador nativo en CapCut Mac.
"""

import json
import time
import uuid
import shutil
import subprocess
from pathlib import Path
from datetime import datetime

import requests
from openai import OpenAI
import pycapcut as cc
from pycapcut import SEC, Timerange

# Garantizar FFmpeg automáticamente (sin necesitar Homebrew)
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
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        from static_ffmpeg import run as sff_run
        ffmpeg_bin, _ = sff_run.get_or_fetch_platform_executables_else_raise()

    cmd = [
        ffmpeg_bin, "-y", "-i", str(video_path),
        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k",
        str(mp3_salida)
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Error en FFmpeg extrayendo audio: {res.stderr[-400:]}")


def transcribir_con_whisper(client: OpenAI, mp3_path: Path) -> dict:
    print("🎙️ Transcribiendo audio con marcas de tiempo de palabras (Whisper)...")
    with open(mp3_path, "rb") as audio_file:
        resp = client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
            language="es",
            response_format="verbose_json",
            timestamp_granularities=["word", "segment"]
        )
    return resp.model_dump() if hasattr(resp, "model_dump") else dict(resp)


def generar_edl_con_ia(client: OpenAI, transcripcion: dict, fila: dict, duracion_max: float) -> dict:
    print("🧠 Aplicando Estándar Maestro y decisiones editoriales (GPT-4o)...")
    estandar_texto = ESTANDAR_PATH.read_text(encoding="utf-8")

    palabras = transcripcion.get("words", [])
    segmentos_raw = transcripcion.get("segments", [])

    esquema_salida = """
Devuelve ÚNICAMENTE un objeto JSON válido con esta estructura exacta:
{
  "titulo_gancho": "Texto corto máx 6 palabras",
  "tramos": [
    {"inicio": 0.42, "fin": 5.80, "zoom_suave": false, "cambio_escena": false},
    {"inicio": 6.45, "fin": 14.10, "zoom_suave": true, "cambio_escena": false}
  ],
  "subtitulos": [
    {"inicio_orig": 0.48, "fin_orig": 1.65, "texto": "Esto no es flojera,", "palabra_resaltada": "flojera"}
  ],
  "resumen_edicion": "Breve resumen de 1 línea sobre escenas, cortes y enfoque aplicado"
}
"""

    prompt_usuario = f"""
DURACIÓN TOTAL DEL VIDEO CRUDO: {duracion_max:.2f} segundos.

PARÁMETROS PARTICULARES DE ESTA ORDEN:
- Ritmo solicitado: {fila.get('Ritmo', 'Estándar Mixto')}
- Título Gancho solicitado (si no está vacío, úsalo literal): {fila.get('Titulo_Gancho', '')}
- Notas / Comentarios extra para este video: {fila.get('Notas_Extra', 'Ninguna, aplicar estándar maestro')}

SEGMENTOS DETECTADOS:
{json.dumps(segmentos_raw, ensure_ascii=False)}

PALABRAS CON TIMESTAMPS EXACTOS:
{json.dumps(palabras, ensure_ascii=False)}

{esquema_salida}
"""

    completion = client.chat.completions.create(
        model="gpt-4o",
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": estandar_texto},
            {"role": "user", "content": prompt_usuario}
        ]
    )
    return json.loads(completion.choices[0].message.content)


def mapear_a_timeline(t_orig: float, mapa_tramos: list):
    margen = 0.20
    for tr in mapa_tramos:
        if (tr["orig_ini"] - margen) <= t_orig <= (tr["orig_fin"] + margen):
            t_ajustado = min(max(t_orig, tr["orig_ini"]), tr["orig_fin"])
            return tr["tl_ini"] + (t_ajustado - tr["orig_ini"])
    return None


def aplicar_resaltado_y_compatibilidad_mac(draft_dir: Path, mapa_resaltados: dict, color_acento: list, rutas_medios: list):
    content_file = draft_dir / "draft_content.json"
    info_file = draft_dir / "draft_info.json"
    if not content_file.exists():
        return

    data = json.loads(content_file.read_text(encoding="utf-8"))

    # 1. Resaltado de palabra clave en subtítulos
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


def construir_borrador_capcut(video_path: Path, edl: dict, orden_id: str, config: dict) -> str:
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
    dur_max_s = video_mat.duration / float(SEC)
    rutas_usadas = [str(video_path)]

    cursor_tl = 0.0
    mapa_tramos = []

    for tramo in edl.get("tramos", []):
        ini = max(0.0, min(float(tramo["inicio"]), dur_max_s))
        fin = max(ini, min(float(tramo["fin"]), dur_max_s))
        dur = fin - ini
        if dur < 0.10:
            continue

        seg_v = cc.VideoSegment(
            video_mat,
            target_timerange=t_range(cursor_tl, dur),
            source_timerange=t_range(ini, dur),
            volume=1.0
        )

        if tramo.get("zoom_suave"):
            try:
                seg_v.add_keyframe(cc.KeyframeProperty.uniform_scale, 0, 1.0)
                seg_v.add_keyframe(cc.KeyframeProperty.uniform_scale, int(round(dur * SEC)), 1.12)
            except Exception:
                seg_v.add_keyframe(cc.KeyframeProperty.scale_x, 0, 1.0)
                seg_v.add_keyframe(cc.KeyframeProperty.scale_y, 0, 1.0)
                seg_v.add_keyframe(cc.KeyframeProperty.scale_x, int(round(dur * SEC)), 1.12)
                seg_v.add_keyframe(cc.KeyframeProperty.scale_y, int(round(dur * SEC)), 1.12)

        script.add_segment(seg_v, "video_principal")
        mapa_tramos.append({
            "orig_ini": ini,
            "orig_fin": fin,
            "tl_ini": cursor_tl,
            "tl_fin": cursor_tl + dur
        })
        cursor_tl += dur

    duracion_habla = cursor_tl

    # Gancho fijo primeros 3 segundos
    texto_gancho = (edl.get("titulo_gancho") or "").strip()
    if texto_gancho and duracion_habla > 0.5:
        dur_gancho = min(3.0, duracion_habla)
        color_gancho = tuple(config.get("color_gancho_rgb", [1.0, 0.92, 0.55]))
        seg_gancho = cc.TextSegment(
            texto_gancho,
            t_range(0.0, dur_gancho),
            style=cc.TextStyle(size=11.0, bold=True, color=color_gancho, align=1),
            clip_settings=cc.ClipSettings(transform_y=0.58)
        )
        script.add_segment(seg_gancho, "gancho")

    # Marca de agua desde el segundo 3.0 hasta el fin del habla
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
            seg_wm_txt = cc.TextSegment(
                "@psicologa_cristinacastillo",
                t_range(3.0, dur_wm),
                style=cc.TextStyle(size=5.5, bold=False, color=(1.0, 1.0, 1.0), alpha=0.75, align=1),
                clip_settings=cc.ClipSettings(transform_y=-0.78)
            )
            script.add_segment(seg_wm_txt, "marca_agua_txt")

    # Subtítulos sincronizados al timeline recortado
    mapa_resaltados = {}
    subs_preparados = []
    for sub in edl.get("subtitulos", []):
        texto_sub = (sub.get("texto") or "").strip()
        if not texto_sub:
            continue
        tl_ini = mapear_a_timeline(float(sub.get("inicio_orig", 0.0)), mapa_tramos)
        tl_fin = mapear_a_timeline(float(sub.get("fin_orig", 0.0)), mapa_tramos)
        if tl_ini is None or tl_fin is None:
            continue
        if tl_fin <= tl_ini:
            tl_fin = min(duracion_habla, tl_ini + 0.45)
        subs_preparados.append((tl_ini, tl_fin, texto_sub, sub.get("palabra_resaltada", "")))

    subs_preparados.sort(key=lambda x: x[0])
    for i, (ini_s, fin_s, txt_s, kw_s) in enumerate(subs_preparados):
        if i + 1 < len(subs_preparados):
            sig_ini = subs_preparados[i + 1][0]
            if fin_s > sig_ini:
                fin_s = max(ini_s + 0.12, sig_ini - 0.02)
        dur_sub = fin_s - ini_s
        if dur_sub < 0.10:
            continue
        seg_sub = cc.TextSegment(
            txt_s,
            t_range(ini_s, dur_sub),
            style=cc.TextStyle(size=8.5, bold=True, color=(1.0, 1.0, 1.0), align=1),
            clip_settings=cc.ClipSettings(transform_y=-0.42)
        )
        script.add_segment(seg_sub, "subtitulos")
        if kw_s:
            mapa_resaltados[txt_s] = kw_s

    # Cortinilla final (Outro)
    outro_path = DIR_ELEMENTOS / "outro_cristina.mp4"
    if outro_path.exists():
        outro_mat = cc.VideoMaterial(str(outro_path))
        rutas_usadas.append(str(outro_path))
        seg_outro = cc.VideoSegment(
            outro_mat,
            target_timerange=t_range(cursor_tl, outro_mat.duration / float(SEC)),
            source_timerange=Timerange(0, outro_mat.duration),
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
    return nombre_borrador


def main():
    print("=====================================================")
    print("🎬 MOTOR DE EDICIÓN CAPCUT MAC - CRISTINA CASTILLO")
    print("=====================================================")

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
        print(f"\n▶️ Procesando Orden #{orden_id} ({criterio_archivo})...")

        try:
            actualizar_fila_sheets(config, row_index, {"Estado": "⏳ Procesando..."})
            video_original = buscar_video_en_icloud(criterio_archivo)
            print(f"📹 Video localizado: {video_original.name}")

            destino_final_video = DIR_PROCESADOS / f"{orden_id}_{video_original.name}"
            shutil.move(str(video_original), str(destino_final_video))

            extraer_audio_mp3(destino_final_video, tmp_audio)
            transcripcion = transcribir_con_whisper(client, tmp_audio)

            dur_video = cc.VideoMaterial(str(destino_final_video)).duration / float(SEC)
            edl = generar_edl_con_ia(client, transcripcion, fila, dur_video)

            nombre_proyecto = construir_borrador_capcut(destino_final_video, edl, orden_id, config)

            num_tramos = len(edl.get("tramos", []))
            gancho_usado = edl.get("titulo_gancho", "")
            resumen = f"Proyecto: {nombre_proyecto} | {num_tramos} cortes limpios | Gancho: '{gancho_usado}'"

            actualizar_fila_sheets(config, row_index, {
                "Estado": "✅ Listo en CapCut Mac",
                "Resumen_IA": resumen,
                "Archivo_iCloud": destino_final_video.name
            })
            print(f"✅ ¡Orden #{orden_id} completada! Proyecto creado: {nombre_proyecto}")

        except Exception as e:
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
