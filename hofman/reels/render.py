"""Arma el video con los tramos del plan: cortes limpios (fundidos de audio de 15 ms) y color."""
import subprocess
from pathlib import Path

from ..color.proceso import cadena_color, codificador
from ..medios import requiere

FUNDIDO = 0.015


def renderizar_plan(video: Path, plan: dict, salida: Path, info: dict, luts: list[Path],
                    borrador: bool = False, encuadres: list[dict] | None = None,
                    capa: Path | None = None, tam_salida: tuple[int, int] | None = None,
                    acabado: dict | None = None, cine: dict | None = None, mascara: Path | None = None,
                    detras: list[dict] | None = None, cierre: tuple[Path, float] | None = None):
    """capa: video transparente (subtítulos) del mismo largo que el resultado; tam_salida: su ancho y alto.
    detras: títulos detrás de la persona (ver reels/detras.py): tramo, png, inicio/fin dentro del tramo,
    corte (si el título se va con el corte) y mascara/mascara_desde (máscara de persona y su segundo 0).
    cierre: (tarjeta transparente, segundos). Va en el mismo paso: el video se codifica una sola vez."""
    requiere("ffmpeg")
    tramos = plan["tramos"]
    if not tramos:
        raise SystemExit("El plan no tiene tramos.")
    v = info.get("video", {})
    n = len(tramos)
    # Cada tramo entra como su propia lectura del archivo, buscando el segundo exacto (-ss):
    # solo se decodifica lo que se usa y nada se acumula en memoria aunque el guion reordene.
    entradas: list[str] = []
    for t in tramos:
        entradas += ["-ss", f"{t['inicio']:.3f}", "-t", f"{t['fin'] - t['inicio']:.3f}", "-i", str(video)]
    idx_capa = n if capa else None
    if capa:
        entradas += ["-i", str(capa)]
    usar_mascara = bool(cine and mascara)
    base_m = n + (1 if capa else 0)
    if usar_mascara:
        for t in tramos:
            entradas += ["-ss", f"{t['inicio']:.3f}", "-t", f"{t['fin'] - t['inicio']:.3f}", "-i", str(mascara)]
        sw, sh = (int(x) for x in v["resolucion"].split("x"))
        if abs(v.get("rotacion") or 0) in (90, 270):
            sw, sh = sh, sw
    por_tramo = {}
    for x in detras or []:
        t = tramos[x["tramo"]]
        x = dict(x, _png=entradas.count("-i"))
        entradas += ["-loop", "1", "-framerate", str(v.get("fps") or 30), "-t", f"{t['fin'] - t['inicio']:.3f}",
                     "-i", str(x["png"])]
        x["_masc"] = entradas.count("-i")
        entradas += ["-ss", f"{t['inicio'] - x['mascara_desde']:.3f}", "-t", f"{t['fin'] - t['inicio']:.3f}",
                     "-i", str(x["mascara"])]
        por_tramo[x["tramo"]] = x
        if "sw" not in locals():
            sw, sh = (int(n) for n in v["resolucion"].split("x"))
            if abs(v.get("rotacion") or 0) in (90, 270):
                sw, sh = sh, sw
    color = cadena_color(luts, v.get("matriz"), v.get("rango"))
    partes = []
    for i, t in enumerate(tramos):
        d = t["fin"] - t["inicio"]
        extra = ""
        if encuadres:
            from .encuadre import filtro_encuadre
            extra = "," + filtro_encuadre(encuadres[i])
            if borrador:
                extra += ",scale=540:960"
        elif borrador:
            extra = ",scale=-2:720"
        if i in por_tramo:
            from .detras import ENTRA, SALE
            x = por_tramo[i]
            fades = f"fade=t=in:st={x['inicio']:.3f}:d={ENTRA}:alpha=1"
            if not x["corte"]:
                fades += f",fade=t=out:st={x['fin'] - SALE:.3f}:d={SALE}:alpha=1"
            # fondo → título → persona (la misma imagen, recortada con su máscara) encima
            partes.append(f"[{i}:v]setpts=PTS-STARTPTS,{color}{extra},format=yuv444p10le,split=2[vb{i}][vp{i}]")
            partes.append(f"[{x['_png']}:v]format=yuva444p10le,{fades}[ti{i}]")
            partes.append(f"[vb{i}][ti{i}]overlay=0:0:format=yuv444p10[vbt{i}]")
            partes.append(f"[{x['_masc']}:v]setpts=PTS-STARTPTS,scale={sw}:{sh},format=gray{extra}[pm{i}]")
            partes.append(f"[vp{i}][pm{i}]alphamerge[pa{i}]")
            partes.append(f"[vbt{i}][pa{i}]overlay=0:0:format=yuv444p10[vt{i}]")
        else:
            partes.append(f"[{i}:v]setpts=PTS-STARTPTS,{color}{extra}[vt{i}]")
        partes.append(f"[{i}:a]asetpts=PTS-STARTPTS,"
                      f"afade=t=in:d={FUNDIDO},afade=t=out:st={max(d - FUNDIDO, 0):.3f}:d={FUNDIDO}[at{i}]")
        if usar_mascara:
            partes.append(f"[{base_m + i}:v]setpts=PTS-STARTPTS,format=yuv444p,scale={sw}:{sh}{extra}[mt{i}]")
    partes.append("".join(f"[vt{i}][at{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    idx_mascara = base_m if usar_mascara else None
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
        partes.append(f"[{idx_capa}:v]scale={w}:{h},format=yuva444p10le[sub];{fuente}[sub]overlay=0:0:format=auto:shortest=0:eof_action=pass[vs]")
        fuente = "[vs]"
    audio = "[ac]"
    if cierre:
        tarjeta, dc = cierre
        idx_t = entradas.count("-i")
        entradas += ["-i", str(tarjeta)]
        d0 = f"{sum(t['fin'] - t['inicio'] for t in tramos):.3f}"
        # último fotograma congelado, desenfocado y oscurecido; la tarjeta encima
        partes.append(f"{fuente}tpad=stop_mode=clone:stop_duration={dc:.3f},split[ca][cb];"
                      f"[cb]gblur=sigma={max(aw, ah) * 0.015:.1f},eq=brightness=-0.24:contrast=0.85:saturation=0.75[cbl];"
                      f"[ca][cbl]overlay=enable='gte(t,{d0})'[cv1];"
                      f"[{idx_t}:v]scale={aw}:{ah},setpts=PTS+{d0}/TB[ct];"
                      f"[cv1][ct]overlay=0:0:format=auto:eof_action=pass[vcier]")
        partes.append(f"[ac]apad=pad_dur={dc:.3f}[acier]")
        fuente, audio = "[vcier]", "[acier]"
    partes.append(f"{fuente}scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[vo]")
    enc = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"] if borrador
           else codificador())
    if borrador:
        partes[-1] = f"{fuente}scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[vo]"
    salida.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *entradas,
           "-filter_complex", ";".join(partes), "-map", "[vo]", "-map", audio, *enc,
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-c:a", "aac", "-b:a", "256k", str(salida)]
    subprocess.run(cmd, check=True)
    return salida
