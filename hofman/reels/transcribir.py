"""Transcripción palabra por palabra.

En Mac usa mlx-whisper (chip de Apple, rápido). En otros equipos, faster-whisper.
"""
import json
import platform
from pathlib import Path

MODELO_MLX = "mlx-community/whisper-large-v3-turbo"
MODELO_FW = "large-v3-turbo"


def _motor():
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        try:
            import mlx_whisper  # noqa: F401
            return "mlx"
        except ImportError:
            pass
    try:
        import faster_whisper  # noqa: F401
        return "faster"
    except ImportError:
        raise SystemExit("Falta el transcriptor. En Mac: pip install mlx-whisper  ·  otros: pip install faster-whisper")


def transcribir(video: Path, idioma: str = "es", modelo: str | None = None, contexto: str | None = None) -> dict:
    """Devuelve {"idioma", "motor", "palabras": [{"texto", "inicio", "fin", "prob"}], "frases": [...]}."""
    idioma = None if idioma in (None, "auto") else idioma  # None: Whisper lo reconoce solo
    motor = _motor()
    from ..audio.leer import leer_audio
    audio = leer_audio(video, 16000, 1)[:, 0].copy()  # 16 kHz mono, decodificado con ffmpeg
    if not len(audio):
        raise SystemExit(f"{Path(video).name} no tiene sonido para transcribir.")
    palabras, frases, oido = [], [], idioma
    if motor == "mlx":
        import mlx_whisper
        r = mlx_whisper.transcribe(audio, path_or_hf_repo=modelo or MODELO_MLX, language=idioma,
                                   word_timestamps=True, initial_prompt=contexto, condition_on_previous_text=False)
        oido = idioma or r.get("language")
        for s in r["segments"]:
            frases.append({"texto": s["text"].strip(), "inicio": s["start"], "fin": s["end"]})
            for w in s.get("words", []):
                palabras.append({"texto": w["word"].strip(), "inicio": w["start"], "fin": w["end"],
                                 "prob": w.get("probability", 1.0)})
    else:
        from faster_whisper import WhisperModel
        m = WhisperModel(modelo or MODELO_FW, device="auto", compute_type="int8")
        segs, datos = m.transcribe(audio, language=idioma, word_timestamps=True, initial_prompt=contexto,
                               condition_on_previous_text=False, vad_filter=True,
                               vad_parameters=dict(min_silence_duration_ms=300, speech_pad_ms=100))
        oido = idioma or datos.language
        for s in segs:
            frases.append({"texto": s.text.strip(), "inicio": s.start, "fin": s.end})
            for w in s.words or []:
                palabras.append({"texto": w.word.strip(), "inicio": w.start, "fin": w.end, "prob": w.probability})
    for p in palabras:
        p["inicio"], p["fin"], p["prob"] = (round(float(p["inicio"]), 3), round(float(p["fin"]), 3),
                                            round(float(p["prob"]), 3))
    for f in frases:
        f["inicio"], f["fin"] = round(float(f["inicio"]), 3), round(float(f["fin"]), 3)
    return {"idioma": oido or "es", "motor": motor, "palabras": palabras, "frases": frases}


def _sirve(t: dict, video: Path, kw: dict) -> bool:
    """¿La transcripción guardada es de ESTE video y con lo que se pide ahora?"""
    from .archivos import firma
    if t.get("firma"):
        if t["firma"] != firma(video):
            return False
    elif t.get("palabras") and isinstance(t["palabras"][-1], dict):
        # guardada antes de que existiera la huella: al menos no puede durar más que el video
        from ..medios import resumen
        if t["palabras"][-1].get("fin", 0) > resumen(video)["duracion_s"] + 1.5:
            return False
    pedido = t.get("pedido")
    if pedido is None:  # de antes: no se sabe con qué opciones se hizo; solo se rehace si piden otro idioma
        return kw.get("idioma") in (None, "es", t.get("idioma"))
    # solo cuenta lo que se pide de forma explícita: sin opciones, vale la que hay (con sus correcciones a mano)
    return all(v is None or v == pedido.get(k, "es" if k == "idioma" else None) for k, v in kw.items())


def cargar_o_transcribir(video: Path, carpeta: Path, **kw) -> dict:
    from .archivos import firma, guardar_json
    ruta = carpeta / "transcripcion.json"
    if ruta.exists():
        try:
            t = json.loads(ruta.read_text(encoding="utf-8"))
        except ValueError:
            t = None
        if t is not None and _sirve(t, video, kw):
            return t
        # puede traer correcciones hechas a mano: se guarda aparte, no se pierde
        ruta.replace(carpeta / "transcripcion_anterior.json")
        print("La transcripción guardada era de otro video o con otras opciones: la rehago "
              "(la anterior queda en transcripcion_anterior.json).")
    t = transcribir(video, **{k: v for k, v in kw.items() if v is not None})
    carpeta.mkdir(parents=True, exist_ok=True)
    t["firma"], t["pedido"] = firma(video), {"idioma": "es", **{k: v for k, v in kw.items() if v is not None}}
    guardar_json(ruta, t)
    return t


# Frases que Whisper inventa cuando no hay voz (aprendidas de subtítulos de internet)
INVENTADAS = ("amara.org", "subtitulos realizados por", "subtitulos por la comunidad", "subtitled by")


def quitar_inventadas(palabras: list[dict], frases: list[dict], mapa) -> tuple[list[dict], list[dict]]:
    """Separa lo que Whisper escribió donde no suena nada. Devuelve (palabras reales, inventadas)."""
    from .cortes import normal
    malas = [f for f in frases if any(x in normal(f["texto"].replace(".", "~")).replace("~", ".")
                                      or x in f["texto"].lower() for x in INVENTADAS)]
    callado = mapa.voz < -60  # el video entero es silencio
    def inventada(w):
        if callado or any(f["inicio"] - 0.05 <= w["inicio"] and w["fin"] <= f["fin"] + 0.05 for f in malas):
            return True
        # ni siquiera asoma sobre el ruido de fondo (una voz lejana y bajita sí asoma: esa se queda)
        tr = mapa.db[mapa._i(w["inicio"] - 0.1):mapa._i(w["fin"] + 0.1) + 1]
        return w.get("prob", 1.0) < 0.5 and float(tr.max()) < mapa.ruido + 4
    si, no = [], []
    for w in palabras:
        (no if inventada(w) else si).append(w)
    return si, no
