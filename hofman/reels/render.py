"""Arma el video con los tramos del plan: cortes limpios (fundidos de audio de 15 ms) y color."""
import subprocess
from pathlib import Path

from ..color.proceso import cadena_color, codificador
from ..medios import requiere, tamano

FUNDIDO = 0.015
LOTE = 20          # cortes que ffmpeg abre a la vez; con más, se arma por partes (memoria y archivos abiertos)


def renderizar_plan(video: Path, plan: dict, salida: Path, info: dict, luts: list[Path],
                    borrador: bool = False, encuadres: list[dict] | None = None,
                    capa: Path | None = None, tam_salida: tuple[int, int] | None = None,
                    acabado: dict | None = None, cine: dict | None = None, mascara: Path | None = None,
                    detras: list[dict] | None = None, cierre: tuple[Path, float] | None = None,
                    voz: str = "", lote: int = LOTE, _pieza: bool = False, _borrador_final: bool = False):
    """capa: video transparente (subtítulos) del mismo largo que el resultado; tam_salida: su ancho y alto.
    detras: títulos detrás de la persona (ver reels/detras.py): tramo, png, inicio/fin dentro del tramo,
    corte (si el título se va con el corte) y mascara/mascara_desde (máscara de persona y su segundo 0).
    cierre: (tarjeta transparente, segundos). Va en el mismo paso: el video se codifica una sola vez.
    voz: filtro de audio para centrar la voz (ver energia.filtro_voz)."""
    requiere("ffmpeg")
    tramos = plan["tramos"]
    if not tramos:
        raise SystemExit("El plan no tiene tramos.")
    v = info.get("video", {})
    n = len(tramos)
    if not _pieza and v.get("audio", True) is not False:         # el fondo de una toma ruidosa se iguala al de las demás
        from ..sonido.limpieza import aislada, emparejar, piso
        reales = [] if aislada(Path(video)) else [t for t in tramos if not t.get("archivo") and "limpia" not in t]
        try:
            for t, f in zip(reales, emparejar([piso(video, t["inicio"], t["fin"] - t["inicio"]) for t in reales])):
                t["limpia"] = f
                if f:
                    print(f"Ruido de fondo: la toma «{t.get('texto', '')[:30]}» traía más que las demás; la limpio.")
        except subprocess.CalledProcessError:
            pass                                                 # video sin audio
    if n > lote and not _pieza:
        return _por_lotes(video, plan, salida, info, luts, borrador, encuadres, capa, tam_salida, acabado, cine,
                          mascara, detras, cierre, voz, lote)
    sw, sh = tamano(v)
    # tamaño real del video armado (antes se suponía 1280x720 y los halos o la tarjeta no encajaban)
    if encuadres:
        aw, ah = (540, 960) if borrador else (1080, 1920)
    elif borrador:
        aw, ah = max(round(sw * 720 / sh / 2) * 2, 2), 720
    else:
        aw, ah = sw, sh
    if tam_salida and not _pieza:
        aw, ah = tam_salida
    # Cada tramo entra como su propia lectura del archivo, buscando el segundo exacto (-ss):
    # solo se decodifica lo que se usa y nada se acumula en memoria aunque el guion reordene.
    entradas: list[str] = []
    for t in tramos:
        if t.get("archivo"):  # pieza ya armada por _por_lotes
            entradas += ["-i", str(t["archivo"])]
        else:
            entradas += ["-ss", f"{t['inicio']:.3f}", "-t", f"{t['fin'] - t['inicio']:.3f}", "-i", str(video)]
    idx_capa = n if capa else None
    if capa:
        entradas += ["-i", str(capa)]
    usar_mascara = bool(cine and mascara)
    base_m = n + (1 if capa else 0)
    if usar_mascara:
        for t in tramos:
            entradas += ["-ss", f"{t['inicio']:.3f}", "-t", f"{t['fin'] - t['inicio']:.3f}", "-i", str(mascara)]
    por_tramo = {}
    for x in detras or []:
        t = tramos[x["tramo"]]
        x = dict(x, _png=entradas.count("-i"))
        if Path(x["png"]).suffix == ".png":
            entradas += ["-loop", "1", "-framerate", str(v.get("fps") or 30), "-t", f"{t['fin'] - t['inicio']:.3f}"]
        entradas += ["-i", str(x["png"])]                    # imagen quieta o dibujo animado del largo del tramo
        x["_masc"] = entradas.count("-i")
        entradas += ["-ss", f"{t['inicio'] - x['mascara_desde']:.3f}", "-t", f"{t['fin'] - t['inicio']:.3f}",
                     "-i", str(x["mascara"])]
        por_tramo[x["tramo"]] = x
    color = cadena_color(luts, v.get("matriz"), v.get("rango"))
    partes = []
    ritmo = f"{v.get('fps') or 30:.3f}"       # todas las piezas al mismo ritmo: con uno distinto, el cierre entraba tarde
    for i, t in enumerate(tramos):
        d = t["fin"] - t["inicio"]
        extra = ""
        if encuadres:
            from .encuadre import filtro_encuadre
            extra = "," + filtro_encuadre(encuadres[i])
            if borrador:
                extra += ",scale=540:960"
        elif borrador:
            extra = f",scale={aw}:{ah}"
        # `quieta`: cuando la persona termina de hablar, la imagen (y su recorte) se detiene: nadie mueve los labios sin sonido
        q = t.get("quieta")
        para = f",trim=end={q - t['inicio']:.3f},tpad=stop_mode=clone:stop_duration={t['fin'] - q:.3f}" if q else ""
        if i in por_tramo:
            from .detras import ENTRA, SALE
            x = por_tramo[i]
            anima = Path(x["png"]).suffix != ".png"
            fades = f"setpts=PTS-STARTPTS,scale={aw}:{ah}" if anima else f"fade=t=in:st={x['inicio']:.3f}:d={ENTRA}:alpha=1"
            if not x["corte"] and not anima:
                fades += f",fade=t=out:st={x['fin'] - SALE:.3f}:d={SALE}:alpha=1"
            # fondo → título → persona (la misma imagen, recortada con su máscara) encima
            partes.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={ritmo},{color}{extra}{para},format=yuv444p10le,split=2[vb{i}][vp{i}]")
            partes.append(f"[{x['_png']}:v]format=yuva444p10le,{fades}[ti{i}]")
            partes.append(f"[vb{i}][ti{i}]overlay=0:0:format=yuv444p10[vbt{i}]")
            partes.append(f"[{x['_masc']}:v]setpts=PTS-STARTPTS,fps={ritmo},scale={sw}:{sh},format=gray{extra}{para}[pm{i}]")
            partes.append(f"[vp{i}][pm{i}]alphamerge[pa{i}]")
            partes.append(f"[vbt{i}][pa{i}]overlay=0:0:format=yuv444p10,fps={ritmo},trim=duration={d:.3f},setpts=PTS-STARTPTS[vt{i}]")
        else:
            partes.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={ritmo},{color}{extra},fps={ritmo}{para}[vt{i}]")
        if t.get("archivo"):
            partes.append(f"[{i}:a]asetpts=PTS-STARTPTS[at{i}]")
            continue
        # `calla`: la imagen sigue y el sonido de la toma se apaga (del todo o por ratos)
        from .subtitulos import callados
        baja = "".join(f"*(1-clip(min((t-{a - t['inicio']:.3f})/.05,({b - t['inicio']:.3f}-t)/.05),0,1))" for a, b in callados(t))
        ratos = f"asetnsamples=128,volume='1{baja}':eval=frame," if baja else ""
        partes.append(f"[{i}:a]asetpts=PTS-STARTPTS,{voz + ',' if voz else ''}"
                      f"{t['limpia'] + ',' if t.get('limpia') else ''}{ratos}afade=t=in:d={FUNDIDO},afade=t=out:st={max(d - FUNDIDO, 0):.3f}:d={FUNDIDO}[at{i}]")
        if usar_mascara:
            partes.append(f"[{base_m + i}:v]setpts=PTS-STARTPTS,fps={ritmo},format=yuv444p,scale={sw}:{sh}{extra}[mt{i}]")
    partes.append("".join(f"[vt{i}][at{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    idx_mascara = base_m if usar_mascara else None
    if idx_mascara is not None:
        partes.append("".join(f"[mt{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[mc]")
    fuente = "[vc]"
    if cine:
        from ..color.cine import filtro as filtro_cine
        partes += filtro_cine(cine, aw, ah, fuente, "[mc]" if idx_mascara is not None else None, "[vcine]")
        fuente = "[vcine]"
    if _pieza:  # sin pérdida y con 12 bits: el acabado, los subtítulos y la entrega van después
        partes.append(f"{fuente}scale=out_color_matrix=bt709:out_range=tv,format=yuv444p12le[vo]")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *entradas, "-filter_complex",
                        ";".join(partes), "-map", "[vo]", "-map", "[ac]", "-c:v", "ffv1", "-level", "3",
                        "-slices", "12", "-colorspace", "bt709", "-color_range", "tv", "-c:a", "pcm_f32le",
                        str(salida)], check=True)
        return salida
    if acabado:
        from ..color.acabado import filtro as filtro_acabado
        ac = filtro_acabado(acabado, aw, ah)
        if ac:
            partes.append(f"{fuente}{ac}[vac]")
            fuente = "[vac]"
    if capa:
        w, h = aw, ah
        partes.append(f"[{idx_capa}:v]scale={w}:{h},format=yuva444p10le[sub];{fuente}[sub]overlay=0:0:format=auto:shortest=0:eof_action=pass[vs]")
        fuente = "[vs]"
    audio = "[ac]"
    if cierre:
        tarjeta, dc, *resto = cierre
        luz = resto[1] if len(resto) > 1 else True      # un cierre nocturno no lleva luz: anochece
        solape = resto[0] if resto else 0.0      # el cierre empieza antes, sobre la última toma en movimiento
        idx_t = entradas.count("-i")
        entradas += ["-i", str(tarjeta)]
        d0 = f"{sum(t['fin'] - t['inicio'] for t in tramos):.3f}"
        entra = f"{sum(t['fin'] - t['inicio'] for t in tramos) - solape:.3f}"
        if solape and luz:                       # la toma se va en luz: una copia suave y clara entra poco a poco
            partes.append(f"{fuente}split[lz1][lz2];[lz2]gblur=sigma={aw * .016:.1f},eq=brightness=0.07:saturation=0.92,"
                          f"format=yuva444p10le,fade=t=in:st={float(entra) - .3:.3f}:d=1.1:alpha=1[lz];[lz1][lz]overlay=0:0:format=yuv444p10[vluz]")
            fuente = "[vluz]"
        # último fotograma congelado, desenfocado y oscurecido; la tarjeta encima
        partes.append(f"{fuente}fps={ritmo},tpad=stop_mode=clone:stop_duration={dc:.3f},split[ca][cb];"
                      f"[cb]gblur=sigma={max(aw, ah) * 0.015:.1f},eq=brightness=-0.24:contrast=0.85:saturation=0.75[cbl];"
                      f"[ca][cbl]overlay=enable='gte(t,{d0})'[cv1];"
                      f"[{idx_t}:v]scale={aw}:{ah},format=yuva444p10le,{"" if solape else "fade=t=in:d=0.4:alpha=1,"}setpts=PTS+{entra}/TB[ct];"
                      f"[cv1][ct]overlay=0:0:format=auto:eof_action=pass[vcier]")
        partes.append(f"[ac]apad=pad_dur={dc:.3f}[acier]")
        fuente, audio = "[vcier]", "[acier]"
    partes.append(f"{fuente}scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[vo]")
    rapido = borrador or _borrador_final
    enc = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"] if rapido
           else codificador())
    if rapido:
        partes[-1] = f"{fuente}scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[vo]"
    salida.parent.mkdir(parents=True, exist_ok=True)
    enc = [*enc, "-t", f"{sum(t['fin'] - t['inicio'] for t in tramos) + (cierre[1] if cierre else 0):.3f}"]
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *entradas,
           "-filter_complex", ";".join(partes), "-map", "[vo]", "-map", audio, *enc,
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-c:a", "aac", "-b:a", "256k", str(salida)]
    subprocess.run(cmd, check=True)
    return salida


def _por_lotes(video, plan, salida, info, luts, borrador, encuadres, capa, tam_salida, acabado, cine, mascara,
               detras, cierre, voz, lote):
    """Muchos cortes: arma piezas de `lote` tramos sin pérdida y luego las une con el acabado, los subtítulos
    y la tarjeta. El video final se comprime una sola vez, igual que siempre."""
    import shutil
    import tempfile
    tramos = plan["tramos"]
    salida.parent.mkdir(parents=True, exist_ok=True)
    dir_tmp = Path(tempfile.mkdtemp(prefix=".piezas_", dir=salida.parent))
    try:
        piezas = []
        for a in range(0, len(tramos), lote):
            b = min(a + lote, len(tramos))
            f = renderizar_plan(video, {"tramos": tramos[a:b]}, dir_tmp / f"{a:04d}.mkv", info, luts, borrador,
                                encuadres[a:b] if encuadres else None, cine=cine, mascara=mascara, voz=voz,
                                detras=[dict(x, tramo=x["tramo"] - a) for x in detras or [] if a <= x["tramo"] < b],
                                _pieza=True)
            piezas.append({"inicio": 0.0, "fin": sum(t["fin"] - t["inicio"] for t in tramos[a:b]), "archivo": f})
            print(f"Cortes {a + 1}-{b} de {len(tramos)} listos.", flush=True)
        if encuadres:
            w, h = (540, 960) if borrador else (1080, 1920)
        else:
            w, h = tamano(info["video"])
            if borrador:
                w, h = max(round(w * 720 / h / 2) * 2, 2), 720
        info2 = {"video": {"resolucion": f"{w}x{h}", "matriz": "bt709", "rango": "tv", "rotacion": 0,
                           "fps": info["video"].get("fps")}}
        return renderizar_plan(video, {"tramos": piezas}, salida, info2, [], False, None, capa, tam_salida, acabado,
                               cierre=cierre, lote=len(piezas), _borrador_final=borrador)
    finally:
        shutil.rmtree(dir_tmp, ignore_errors=True)
