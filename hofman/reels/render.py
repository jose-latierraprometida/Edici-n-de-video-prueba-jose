"""Arma el video con los tramos del plan: cortes limpios (fundidos de audio de 15 ms) y color."""
import subprocess
from pathlib import Path

from ..color.proceso import cadena_color, codificador
from ..medios import requiere

FUNDIDO = 0.015


def renderizar_plan(video: Path, plan: dict, salida: Path, info: dict, luts: list[Path],
                    borrador: bool = False, encuadres: list[dict] | None = None,
                    capa: Path | None = None, tam_salida: tuple[int, int] | None = None,
                    acabado: dict | None = None, cine: dict | None = None, mascara: Path | None = None):
    """capa: video transparente (subtítulos) del mismo largo que el resultado; tam_salida: su ancho y alto."""
    requiere("ffmpeg")
    tramos = plan["tramos"]
    if not tramos:
        raise SystemExit("El plan no tiene tramos.")
    v = info.get("video", {})
    n = len(tramos)
    partes = [f"[0:v]{cadena_color(luts, v.get('matriz'), v.get('rango'))}"
              + (",scale=-2:720" if borrador and not encuadres else "") + f",split={n}" + "".join(f"[v{i}]" for i in range(n)),
              f"[0:a]asplit={n}" + "".join(f"[a{i}]" for i in range(n))]
    idx_mascara = None
    if cine and mascara:
        # la máscara pasa por los mismos cortes y encuadres que la imagen
        idx_mascara = 2 if capa else 1
        sw, sh = (int(x) for x in v["resolucion"].split("x"))
        if abs(v.get("rotacion") or 0) in (90, 270):
            sw, sh = sh, sw
        partes.append(f"[{idx_mascara}:v]format=yuv444p,scale={sw}:{sh}"
                      + (",scale=-2:720" if borrador and not encuadres else "")
                      + f",split={n}" + "".join(f"[m{i}]" for i in range(n)))
    for i, t in enumerate(tramos):
        a, b = t["inicio"], t["fin"]
        d = b - a
        extra = ""
        if encuadres:
            from .encuadre import filtro_encuadre
            extra = "," + filtro_encuadre(encuadres[i])
            if borrador:
                extra += ",scale=540:960"
        partes.append(f"[v{i}]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS{extra}[vt{i}]")
        if idx_mascara is not None:
            partes.append(f"[m{i}]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS{extra}[mt{i}]")
        partes.append(f"[a{i}]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,"
                      f"afade=t=in:d={FUNDIDO},afade=t=out:st={max(d - FUNDIDO, 0):.3f}:d={FUNDIDO}[at{i}]")
    partes.append("".join(f"[vt{i}][at{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    if idx_mascara is not None:
        partes.append("".join(f"[mt{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[mc]")
    fuente = "[vc]"
    # tamaño real del video armado: el de los subtítulos si lo hay; si no, se estima
    if tam_salida:
        aw, ah = tam_salida
    elif encuadres:
        aw, ah = (540, 960) if borrador else (1080, 1920)
    else:
        aw, ah = 1280, 720
    if cine:
        from ..color.cine import filtro as filtro_cine
        partes += filtro_cine(cine, aw, ah, fuente, "[mc]" if idx_mascara is not None else None, "[vcine]")
        fuente = "[vcine]"
    if acabado:
        from ..color.acabado import filtro as filtro_acabado
        ac = filtro_acabado(acabado, aw, ah)
        if ac:
            partes.append(f"{fuente}{ac}[vac]")
            fuente = "[vac]"
    if capa:
        w, h = tam_salida
        partes.append(f"[1:v]scale={w}:{h},format=yuva444p10le[sub];{fuente}[sub]overlay=0:0:format=auto:shortest=0:eof_action=pass[vs]")
        fuente = "[vs]"
    partes.append(f"{fuente}scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le[vo]")
    enc = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"] if borrador
           else codificador())
    if borrador:
        partes[-1] = f"{fuente}scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[vo]"
    salida.parent.mkdir(parents=True, exist_ok=True)
    entradas = (["-i", str(video)] + (["-i", str(capa)] if capa else [])
                + (["-i", str(mascara)] if idx_mascara is not None else []))
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *entradas,
           "-filter_complex", ";".join(partes), "-map", "[vo]", "-map", "[ac]", *enc,
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-c:a", "aac", "-b:a", "256k", str(salida)]
    subprocess.run(cmd, check=True)
    return salida
