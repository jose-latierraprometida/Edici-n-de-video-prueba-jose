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
    motor = _motor()
    from ..audio.leer import leer_audio
    audio = leer_audio(video, 16000, 1)[:, 0].copy()  # 16 kHz mono, decodificado con ffmpeg
    palabras, frases = [], []
    if motor == "mlx":
        import mlx_whisper
        r = mlx_whisper.transcribe(audio, path_or_hf_repo=modelo or MODELO_MLX, language=idioma,
                                   word_timestamps=True, initial_prompt=contexto, condition_on_previous_text=False)
        for s in r["segments"]:
            frases.append({"texto": s["text"].strip(), "inicio": s["start"], "fin": s["end"]})
            for w in s.get("words", []):
                palabras.append({"texto": w["word"].strip(), "inicio": w["start"], "fin": w["end"],
                                 "prob": w.get("probability", 1.0)})
    else:
        from faster_whisper import WhisperModel
        m = WhisperModel(modelo or MODELO_FW, device="auto", compute_type="int8")
        segs, _ = m.transcribe(audio, language=idioma, word_timestamps=True, initial_prompt=contexto,
                               condition_on_previous_text=False, vad_filter=True,
                               vad_parameters=dict(min_silence_duration_ms=300, speech_pad_ms=100))
        for s in segs:
            frases.append({"texto": s.text.strip(), "inicio": s.start, "fin": s.end})
            for w in s.words or []:
                palabras.append({"texto": w.word.strip(), "inicio": w.start, "fin": w.end, "prob": w.probability})
    for p in palabras:
        p["inicio"], p["fin"], p["prob"] = (round(float(p["inicio"]), 3), round(float(p["fin"]), 3),
                                            round(float(p["prob"]), 3))
    for f in frases:
        f["inicio"], f["fin"] = round(float(f["inicio"]), 3), round(float(f["fin"]), 3)
    return {"idioma": idioma, "motor": motor, "palabras": palabras, "frases": frases}


def cargar_o_transcribir(video: Path, carpeta: Path, **kw) -> dict:
    ruta = carpeta / "transcripcion.json"
    if ruta.exists():
        return json.loads(ruta.read_text(encoding="utf-8"))
    t = transcribir(video, **kw)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    return t
