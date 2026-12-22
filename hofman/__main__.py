"""Hofman desde la terminal:  python -m hofman <comando> ...

Opción común: --proyecto NOMBRE (carpeta en proyectos/) para usar la marca y los looks de ese proyecto.

  proyectos                          Lista los proyectos
  reel cortes VIDEO                  Transcribe y propone los cortes (plan.json + resumen)
  reel decidir VIDEO --id X ...      Acepta, rechaza o ajusta un «corte» de la lista para revisar
  reel render VIDEO [--borrador]     Exporta el video con los cortes del plan y el color
  info VIDEO                         Datos técnicos (códec, fps, color, canales, peso)
  audio VIDEO                        ¿Cada micrófono en su pista? Niveles, saturación, ruido
  color vista VIDEO [--look X]       Fotogramas antes/después para revisar el color
  color looks VIDEO                  El mismo fotograma con todos los looks
  color render VIDEO [--look X]      Exporta el video con el color aplicado
  color lut --entrada E --look X     Exporta el LUT .cube (para DaVinci, Premiere, etc.)
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from .audio.revisar import revisar
from .color.look import ENTRADAS, Look
from .color.lut import construir_lut
from .color.aplicar import luts_para
from .color import proceso
from .medios import detectar_entrada, resumen
from . import proyecto as proy

RAIZ = proy.RAIZ


def _salidas(video: Path, args) -> Path:
    d = Path(args.salida) if args.salida else proy.cargar(args.proyecto).salidas() / video.stem
    d.mkdir(parents=True, exist_ok=True)
    return d


def cargar_look(nombre: str | None, args) -> Look:
    p = proy.cargar(args.proyecto)
    nombre = nombre or p.look_por_defecto
    ruta = Path(nombre) if nombre.endswith(".toml") else p.buscar_look(nombre)
    if not ruta or not ruta.exists():
        raise SystemExit(f"No existe el look '{nombre}'. Disponibles: {', '.join(p.looks())}")
    return Look.desde_toml(ruta).con(exposicion=args.exposicion, temperatura=args.temperatura, tinte=args.tinte)


def preparar(video: Path, args, look: Look):
    """Devuelve (info, luts) para aplicar al video."""
    info = resumen(video)
    return info, luts_para(info, args.entrada, look, args.lut_tecnico)


def _instantes(dur: float, n: int):
    return [dur * (0.1 + 0.8 * i / max(n - 1, 1)) for i in range(n)] if n > 1 else [dur / 2]


def cmd_proyectos(a):
    for n in proy.disponibles():
        p = proy.cargar(n)
        print(f"{n}: {p.marca.get('nombre', n)} (look: {p.look_por_defecto}; looks: {', '.join(p.looks())})")


def cmd_info(a):
    print(json.dumps(resumen(Path(a.video)), ensure_ascii=False, indent=2))


def cmd_audio(a):
    r = revisar(Path(a.video), a.pista)
    print(json.dumps(r, ensure_ascii=False, indent=2))


def cmd_vista(a):
    video = Path(a.video)
    look = cargar_look(a.look, a)
    info, luts = preparar(video, a, look)
    d = _salidas(video, a)
    fotos = [proceso.fotograma(video, t, d / f"_vista_{i}.png", luts, info, acabado=look.acabado)
             for i, t in enumerate(_instantes(info["duracion_s"], a.n))]
    final = proceso.mosaico(fotos, d / f"vista_{look.nombre}.png")
    for f in fotos:
        f.unlink()
    print(final)


def cmd_looks(a):
    video = Path(a.video)
    info0 = resumen(video)
    t = a.t if a.t is not None else info0["duracion_s"] / 2
    d = _salidas(video, a)
    fotos = []
    for nombre, ruta in proy.cargar(a.proyecto).looks().items():
        look = cargar_look(str(ruta), a)
        info, luts = preparar(video, a, look)
        fotos.append(proceso.fotograma(video, t, d / f"look_{look.nombre}.png", luts, info, ancho=640, comparar=False))
    print("\n".join(map(str, fotos)))


def cmd_render(a):
    video = Path(a.video)
    look = cargar_look(a.look, a)
    info, luts = preparar(video, a, look)
    salida = Path(a.o) if a.o else _salidas(video, a) / f"{video.stem}_{look.nombre}.mov"
    proceso.renderizar(video, salida, luts, info, a.desde, a.duracion)
    print(salida)


def _carpeta_reel(video: Path, a) -> Path:
    """Carpeta del reel. Dos videos distintos con el mismo nombre (IMG_0001.mov de dos celulares) no comparten
    carpeta: el segundo usa NOMBRE_<huella>. origen.json recuerda de qué video es cada una."""
    from .reels.archivos import firma, guardar_json
    f = firma(video)

    def es_de_este(d: Path) -> bool:
        o = d / "origen.json"
        if o.exists():
            return json.loads(o.read_text(encoding="utf-8")).get("firma") == f
        t = d / "transcripcion.json"  # carpeta de antes, sin origen.json
        if not t.exists():
            return True
        try:
            ws = json.loads(t.read_text(encoding="utf-8")).get("palabras") or []
        except ValueError:
            return True
        return not ws or ws[-1]["fin"] <= resumen(video)["duracion_s"] + 1.5
    d = _salidas(video, a)
    if not es_de_este(d):
        if a.salida:
            raise SystemExit(f"{d} ya es la carpeta de otro video. Usa otra con --salida "
                             "(si es el mismo video exportado de nuevo, borra su origen.json).")
        print(f"Ojo: {d} es de otro video con el mismo nombre.")
        d = d.with_name(f"{d.name}_{f[:6]}")
        d.mkdir(parents=True, exist_ok=True)
        print(f"Este va en {d}")
    if not (d / "origen.json").exists():
        guardar_json(d / "origen.json", {"firma": f, "archivo": str(video.resolve())})
    return d


def cmd_reel_cortes(a):
    from .medios import exigir
    from .reels.archivos import guardar_json
    from .reels.transcribir import cargar_o_transcribir, quitar_inventadas
    from .reels.energia import MapaEnergia
    from .reels.cortes import planificar
    video = Path(a.video)
    info = exigir(video)
    d = _carpeta_reel(video, a)
    t = cargar_o_transcribir(video, d, modelo=a.modelo, contexto=a.contexto, idioma=a.idioma)
    idioma = t.get("idioma") or "es"
    mapa = MapaEnergia.desde_audio(video, a.canal)
    # «i»: lugar de cada palabra en la transcripción, para que los subtítulos salgan del plan
    palabras = mapa.afinar_palabras([dict(w, i=i) for i, w in enumerate(t["palabras"])])
    palabras, inventadas = quitar_inventadas(palabras, t.get("frases") or [], mapa)
    if not palabras:
        raise SystemExit("No oí a nadie hablando en este video, así que no hay reel que cortar. "
                         "Revisa el micrófono con: hofman audio VIDEO")
    seguras = sorted(w.get("prob", 1.0) for w in palabras)
    if seguras[len(seguras) // 2] < 0.5:
        print(f"Ojo: la transcripción salió muy dudosa. ¿Se habla otro idioma? Se usó «{idioma}»; "
              "prueba con --idioma auto (o en, pt…).")
    if a.dos_mics:
        from .reels.energia import asignar_hablantes
        palabras = asignar_hablantes(palabras, video)
    ruta_dec = d / "decisiones.json"
    decisiones = json.loads(ruta_dec.read_text(encoding="utf-8")) if ruta_dec.exists() else {}
    opciones = dict(palmadas=mapa.palmadas(palabras) if a.palmada else None,
                    quitar_repetidas=not a.conservar_repetidas, largo=a.largo, decisiones=decisiones, idioma=idioma)
    if (d / "guion.txt").exists():
        from .reels.guion import leer_guion, planificar_guion
        partes = leer_guion(d / "guion.txt")
        print(f"Usando guion.txt ({len(partes)} partes, en ese orden).")
        plan = planificar_guion(palabras, mapa, partes, **opciones)
    else:
        plan = planificar(palabras, mapa, duracion_total=info["duracion_s"], **opciones)
    for x in plan["tramos"]:
        x["palabras"]["total"] = len(t["palabras"])  # contando las inventadas, que siguen en la transcripción
    if inventadas:
        plan["descartes"].append({"motivo": "texto inventado donde no suena nada",
                                  "texto": " ".join(w["texto"] for w in inventadas),
                                  "inicio": inventadas[0]["inicio"], "fin": inventadas[-1]["fin"]})
    plan["opciones"] = {"largo": a.largo, "dos_mics": a.dos_mics, "palmada": a.palmada, "canal": a.canal,
                        "conservar_repetidas": a.conservar_repetidas}
    guardar_json(d / "plan.json", plan)
    print(f"Plan: {d / 'plan.json'}")
    print(f"Duración: {plan['duracion_original_s']} s -> {plan['duracion_final_s']} s")
    from .reels.control import gagueos, revisar_plan
    avisos = revisar_plan(plan, mapa) + gagueos(t["palabras"], plan["tramos"], mapa)
    print("Control: todo bien." if not avisos else "Control — revisar antes de entregar:\n  - " + "\n  - ".join(avisos))
    print("Queda:")
    for x in plan["tramos"]:
        print(f"  {x['inicio']:7.2f}-{x['fin']:7.2f}  {x['texto']}")
    if plan["descartes"]:
        print("Se quita:")
        for x in plan["descartes"]:
            print(f"  {x['inicio']:7.2f}-{x['fin']:7.2f}  [{x['motivo']}] {x['texto']}")
    if plan["tomas"]:
        print("Tomas repetidas:")
        for x in plan["tomas"]:
            print(f"  {_mmss(x['tomas'][0]['inicio'])}  {x['motivo']}")
            for n, y in enumerate(x["tomas"], 1):
                print(f"      {'→' if n == x['elegida'] else ' '} toma {n}: {_mmss(y['inicio'])}-{_mmss(y['fin'])}")
            print(f"      Cambiar: hofman reel decidir VIDEO --id {x['id']} --toma N | --rechazar (dejar todas)")
    _imprimir_revisar(plan)


def _mmss(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def _imprimir_revisar(plan):
    if not plan.get("revisar"):
        return
    print(f"\nPARA REVISAR ({len(plan['revisar'])}):")
    for n, x in enumerate(plan["revisar"], 1):
        if x.get("tipo") == "corte":
            estado = "se aplicó" if x["aplicado"] else "NO se aplicó todavía"
            print(f"\n  [{n}] «{x.get('orden', 'corte')}» en {_mmss(x['marca_s'])} · confianza {x['confianza']} ({x['fuente']}) · {estado}")
            print(f"      Antes:         …{x['contexto_antes']}")
            print(f"      Se quitaría:   {x['se_quitaria']}  (desde {_mmss(x['sugerencia']['inicio'])})")
            print(f"      Después:       {x['contexto_despues']}…")
            for k, v in x.get("alternativas", {}).items():
                print(f"      Otra opción ({k}): desde {_mmss(v['inicio'])}: «{v['desde']}…»")
            print(f"      Decidir: hofman reel decidir VIDEO --id {x['id']} --aceptar | --rechazar | --desde SEGUNDO")
        else:
            print(f"\n  [{n}] {_mmss(x['inicio'])}-{_mmss(x['fin'])} [{x['motivo']}] {x['texto']}")


def cmd_reel_decidir(a):
    from .medios import exigir
    video = Path(a.video)
    exigir(video)
    d = _carpeta_reel(video, a)
    ruta = d / "decisiones.json"
    from .reels.archivos import guardar_json
    if not (d / "plan.json").exists():
        raise SystemExit(f"Todavía no hay plan en {d}. Primero: hofman reel cortes {video}")
    dec = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    dec[a.id] = ("aceptar" if a.aceptar else "rechazar" if a.rechazar else a.toma if a.toma is not None
                 else float(a.desde))
    guardar_json(ruta, dec)
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    op = plan.get("opciones", {})
    print(f"Decisión guardada ({a.id}: {dec[a.id]}). Recalculando el plan…")
    a2 = argparse.Namespace(video=a.video, salida=a.salida, proyecto=a.proyecto, modelo=None, contexto=None, idioma=None,
                            canal=op.get("canal"), palmada=op.get("palmada", False),
                            conservar_repetidas=op.get("conservar_repetidas", False),
                            largo=op.get("largo", False), dos_mics=op.get("dos_mics", False))
    cmd_reel_cortes(a2)


class _Pasos:
    """Mide cuánto tarda cada paso del render y lo imprime al final."""
    def __init__(self):
        import time
        self.t, self.inicio, self.lista = time.perf_counter, time.perf_counter(), []

    def __call__(self, nombre):
        pasos = self
        class _P:
            def __enter__(s):
                s.a = pasos.t()
            def __exit__(s, *e):
                pasos.lista.append((nombre, pasos.t() - s.a))
        return _P()

    def informe(self, dur_video: float | None = None, fps: float | None = None):
        total = self.t() - self.inicio
        print("Tiempos: " + " · ".join(f"{n} {x:.1f} s" for n, x in self.lista) + f" · total {total:.1f} s")
        if dur_video:
            print(f"Tiempos: {total / dur_video:.1f} veces la duración del video"
                  + (f", {dur_video * fps / total:.1f} fps de salida" if fps else ""))


def _revisar_musica(a, dur: float):
    """Los errores de la música salen antes del render, no después de esperar varios minutos."""
    if a.musica == "hofman":
        from .sonido.musica import TONALIDADES
        if a.tono not in TONALIDADES:
            raise SystemExit(f"No existe el tono «{a.tono}». Opciones: {', '.join(TONALIDADES)}")
    elif a.musica == "pista":
        if not a.pista:
            raise SystemExit("Falta --pista con la canción.")
        if not Path(a.pista).is_file():
            raise SystemExit(f"No encuentro la canción: {a.pista}")
        try:
            r = resumen(Path(a.pista))
        except subprocess.CalledProcessError:
            r = {"audio": []}
        if not r["audio"]:
            raise SystemExit(f"{a.pista} no es un archivo de sonido que se pueda leer.")
        queda = r["duracion_s"] - (a.pista_desde or 0)
        if queda <= 1:
            raise SystemExit(f"--pista-desde {a.pista_desde or 0:g} cae al final de la canción ({r['duracion_s']:.0f} s).")
        if queda < dur - 0.5:
            print(f"Control: la canción dura {queda:.0f} s desde ese punto y el reel {dur:.0f} s: "
                  "Hofman la repetirá empatando en un compás.")


def _ritmo(fps: float | None) -> float:
    """Todo reel sale a 30 cuadros por segundo o menos. Una toma a 60 (o irregular, 52) se iba a tirones y descuadraba arco y cinta."""
    return 30.0 if not fps or fps > 31 else fps


def cmd_reel_render(a):
    from .medios import exigir, tamano
    from .reels.render import renderizar_plan
    pasos = _Pasos()
    video = Path(a.video)
    exigir(video)
    d = _carpeta_reel(video, a)
    ruta_plan = Path(a.plan) if a.plan else d / "plan.json"
    if not ruta_plan.exists():
        raise SystemExit(f"No hay plan en {ruta_plan}. Primero: hofman reel cortes {video}")
    plan = json.loads(ruta_plan.read_text(encoding="utf-8"))
    if not plan["tramos"]:
        raise SystemExit("El plan quedó vacío: no hay nada que exportar. Revisa lo que se quitó en plan.json.")
    if a.cierre_video:
        if not Path(a.cierre_video).is_file():
            raise SystemExit(f"No encuentro el cierre {a.cierre_video}.")
        a.cierre = resumen(Path(a.cierre_video))["duracion_s"] - _portal(d).get("solape", 0.0)
    _revisar_musica(a, sum(t["fin"] - t["inicio"] for t in plan["tramos"]) + (a.cierre or 0))
    look = cargar_look(a.look, a)
    info, luts = preparar(video, a, look)
    info["video"]["fps"] = _ritmo(info["video"].get("fps"))
    if a.aislar:
        from .sonido.aislar import aislar
        with pasos("voz aislada"):
            video = aislar(video.resolve(), d / "voz_aislada.mov", a.canal_voz)
    if (d / "piel.cube").exists():                       # corrección de la piel de esta persona, encima del look
        luts = [*luts, d / "piel.cube"]
    encuadres = None
    if a.vertical:
        from .reels.caras import cargar_o_detectar
        from .reels.encuadre import planificar_encuadre
        with pasos("caras"):
            muestras = cargar_o_detectar(video, info, d / "caras.json")
        if not any(m["caras"] for m in muestras):
            print("Control: no vi ninguna cara; el encuadre queda fijo en el centro.")
        w, h = tamano(info["video"])
        from .reels.encuadre import leer_zooms, respira_de, ubicar_zooms
        eventos = {}
        zooms = leer_zooms(d / "zooms.txt")
        respira = respira_de(zooms)
        if respira:
            print(f"Respira: zoom lento 1,0-{respira['zoom']} en ciclos de {respira['periodo']:.0f} s")
        if any(z["tipo"] != "respira" for z in zooms):
            from .reels.subtitulos import palabras_en_salida
            trans = json.loads((d / "transcripcion.json").read_text(encoding="utf-8"))
            zoom_max = 1.5 if min(w, h) >= 2160 else 1.3  # más allá, un video 1080p se ve borroso
            eventos = ubicar_zooms(zooms, palabras_en_salida(trans["palabras"], plan["tramos"]),
                                   plan["tramos"], zoom_max)
            print(f"Zooms: {len(eventos)} ({', '.join(z.get('alias', z['tipo']) for z in eventos.values())})")
        encuadres = planificar_encuadre(plan["tramos"], muestras, w, h, punch=a.punch,
                                        fps=round(info["video"].get("fps") or 30, 3), eventos=eventos,
                                        respira=respira, acercar=a.acercar, abiertos=_con_titulo(d, plan))
        (d / "encuadre.json").write_text(json.dumps(encuadres, indent=1))
    with pasos("títulos detrás"):
        detras = _titulos_detras(video, d, plan, info, a, encuadres, luts) if a.vertical else []
    capa = tam = None
    if a.subtitulos:
        with pasos("subtítulos (Remotion)"):
            capa, tam = _capa_subtitulos(video, d, plan, info, a, detras)
    from .reels.control import revisar_render
    from .color.cine import usa_mascara
    avisos = revisar_render({"efectos": a.efectos, "desenfoque": usa_mascara(look.cine), "punch": a.punch,
                             "respira": bool(a.vertical and encuadres and encuadres[0].get("respira"))})
    for x in avisos:
        print("Control:", x)
    sufijo = ("_vertical" if a.vertical else "") + ("_subs" if a.subtitulos else "") + ("_borrador" if a.borrador else "")
    salida = Path(a.o) if a.o else d / f"{video.stem}_reel{sufijo}.mov"
    cierre = None
    if a.cierre:
        with pasos("tarjeta final (Remotion)"):
            cierre = (Path(a.cierre_video) if a.cierre_video else _tarjeta(video, d, a), a.cierre,
                      _portal(d).get("solape", 0.0) if a.cierre_video else 0.0, _portal(d).get("luz", True))
    from .reels.energia import filtro_voz
    op = plan.get("opciones") or {}
    voz = filtro_voz(video, plan["tramos"], op.get("canal"), op.get("dos_mics", False))
    if voz:
        print("Voz: venía separada por canales; la centro para que suene en los dos oídos.")
    with pasos("video (ffmpeg)"):
        hecho = renderizar_plan(video, plan, salida, info, luts, borrador=a.borrador, encuadres=encuadres,
                                capa=capa, tam_salida=tam, acabado=look.acabado, cine=look.cine,
                                mascara=_mascara(video, d, info, look, plan["tramos"]), detras=detras,
                                cierre=cierre, voz=voz)
    if a.musica:
        from .sonido.sonorizar import sonorizar
        final = Path(hecho).with_name(Path(hecho).stem + f"_{a.musica}.mp4")
        with pasos("música"):
            hecho = sonorizar(Path(hecho), d, plan, a.musica, final, pista=a.pista, pista_desde=a.pista_desde,
                          estilo_musica=a.tono, efectos=a.efectos and not a.sin_efectos, nivel_musica=a.nivel_musica)
    dur = sum(t["fin"] - t["inicio"] for t in plan["tramos"]) + (a.cierre or 0)
    pasos.informe(dur, round(info["video"].get("fps") or 30, 3))
    print(hecho)


def _con_titulo(d: Path, plan: dict) -> set[int]:
    """Tramos con un título detrás de la persona: necesitan el aire de arriba."""
    from .reels.cortes import normal as _normal
    f = d / "detras.txt"
    frases = [_normal(x.removeprefix("arco:").replace("/", " ")) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.exists() else []
    return {i for i, t in enumerate(plan["tramos"]) if any(" ".join(x.split()) in " ".join(_normal(t.get("texto", "")).split()) for x in frases)}


def _mascara(video: Path, d: Path, info: dict, look, tramos: list[dict]):
    """Máscara de persona para desenfocar el fondo. Se calcula solo en los tramos del plan
    (y se completa si un render posterior usa tramos nuevos)."""
    from .color.cine import usa_mascara
    if not usa_mascara(look.cine):
        return None
    from .color.mascara import generar
    return generar(video, info, d / "foco.mkv", tramos=tramos)


def _tarjeta(video: Path, d: Path, a) -> Path:
    """Dibuja la tarjeta final (transparente). El render la pone encima en el mismo paso."""
    from .reels import cierre as ci, subtitulos as st
    marca = proy.cargar(a.proyecto)
    lineas = ci.lineas_de(d, marca.marca)
    if not lineas:
        raise SystemExit(f"No hay texto para el cierre: crea {d / 'cierre.txt'} (ver hofman/reels/cierre.py).")
    estilo = st.estilo_de(marca, a.estilo)
    v = resumen(video)["video"]
    w, h = (int(n) for n in v["resolucion"].split("x"))
    if abs(v.get("rotacion") or 0) in (90, 270) or a.vertical:
        w, h = min(w, h), max(w, h)
    base = 1080 if h > w else 1920
    lw, lh = base, round(base * h / w / 2) * 2
    print(f"Cierre: {len(lineas)} líneas, {a.cierre:.1f} s")
    return ci.renderizar_tarjeta(lineas, estilo, lw, lh, round(v.get("fps") or 30, 3), a.cierre,
                                 d / f"cierre_{lw}x{lh}.mov")


def _cierre(video: Path, d: Path, a) -> Path:
    """Agrega la tarjeta final (cierre.txt del reel o [cierre] de la marca)."""
    from .color.proceso import codificador
    from .reels import cierre as ci, subtitulos as st
    marca = proy.cargar(a.proyecto)
    lineas = ci.lineas_de(d, marca.marca)
    if not lineas:
        raise SystemExit(f"No hay texto para el cierre: crea {d / 'cierre.txt'} (ver hofman/reels/cierre.py).")
    estilo = st.estilo_de(marca, a.estilo)
    inf = resumen(video)
    v = inf["video"]
    w, h = (int(n) for n in v["resolucion"].split("x"))
    base = 1080 if h > w else 1920
    lw, lh = base, round(base * h / w / 2) * 2
    fps = round(v.get("fps") or 30, 3)
    tarjeta = ci.renderizar_tarjeta(lineas, estilo, lw, lh, fps, a.cierre, d / "cierre.mov")
    enc = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"] if a.borrador
           else codificador())
    dur = float(inf["duracion_s"])
    salida = video.with_name(video.stem + "_cierre.mov")
    print(f"Cierre: {len(lineas)} líneas, {a.cierre:.1f} s")
    return ci.anexar(video, tarjeta, dur, a.cierre, salida, enc, w, h)


def _portal(d: Path) -> dict:
    """portal.json: el arco de detrás se vuelve el cierre. `medidas` del arco y `solape` (cuánto antes de acabar la toma empieza el cierre)."""
    f = d / "portal.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _titulos_detras(video, d, plan, info, a, encuadres, luts) -> list[dict]:
    """Títulos de detras.txt: dónde van, su máscara de persona, color legible y la imagen."""
    from .reels import detras as dt
    titulos, arcos = dt.leer(d / "detras.txt"), dt.leer_arcos(d / "detras.txt")
    if not titulos and not arcos:
        return []
    from .reels.subtitulos import palabras_en_salida
    from .reels.encuadre import filtro_encuadre
    from .color.mascara import persona
    from .fuentes import ttf
    trans = json.loads((d / "transcripcion.json").read_text(encoding="utf-8"))
    palabras = palabras_en_salida(trans["palabras"], plan["tramos"])
    marca = proy.cargar(a.proyecto)
    letra = marca.marca.get("tipografia") or {}
    lista = lambda x: x if isinstance(x, list) else [x]
    familias, pesos = lista(letra.get("detras") or letra.get("titulos", "Google Sans")), lista(letra.get("detras_peso", 700))
    fuente = [ttf(f, pesos[min(i, len(pesos) - 1)]) for i, f in enumerate(familias)]      # una letra por renglón
    colores = (marca.marca.get("colores") or {"blanco": "#FFFFFF", "negro": "#141414"})
    w, h = (540, 960) if a.borrador else (1080, 1920)
    out = []
    for n, x in enumerate(dt.ubicar(titulos, palabras, plan["tramos"])):
        k, t = x["tramo"], plan["tramos"][x["tramo"]]
        m = persona(video, info, t["inicio"] - 0.5, t["fin"] + 0.5, d / f"persona_{t['inicio']:.2f}_v2.mkv")
        sw, sh = 1080, 1920
        v = info["video"]
        sw, sh = (int(q) for q in v["resolucion"].split("x"))
        if abs(v.get("rotacion") or 0) in (90, 270):
            sw, sh = sh, sw
        filtro = f"scale={sw}:{sh}," + filtro_encuadre(encuadres[k]) + (",scale=540:960" if a.borrador else "")
        local0, local1 = x["inicio"] - x["desde_tramo"], x["fin"] - x["desde_tramo"]
        desde = t["inicio"] - (t["inicio"] - 0.5)
        techo = dt.techo_persona(m, desde + local0, local1 - local0, filtro, w, h)
        # color: contraste con el fondo real de la zona del título (un fotograma del plano)
        foto = d / f"detras_{n}_fondo.png"
        from .color.proceso import cadena_color
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t['inicio'] + local0 + 0.3:.3f}",
                        "-i", str(video), "-frames:v", "1", "-vf",
                        cadena_color(luts, info["video"].get("matriz"), info["video"].get("rango"))
                        + "," + filtro_encuadre(encuadres[k]) + (",scale=540:960" if a.borrador else ""),
                        str(foto)], check=True)
        color = letra.get("detras_color") or dt.color_legible(foto, colores, (0, int(0.08 * h), w, max(techo, int(0.3 * h))))
        if letra.get("detras_js"):               # letra propia de la marca, dibujada por su .js (en fuentes/)
            png = dt.dibujar_js(x["renglones"], marca.carpeta / "fuentes" / letra["detras_js"], letra["detras_nombre"], w, h, color, techo,
                                d / f"detras_{n}.png", letra.get("detras_ancho", 0.82), letra.get("detras_asoma", 0.35),
                                letra.get("detras_junta", 0.35), letra.get("detras_opciones"))
        else:
            png = dt.dibujar(x["renglones"], fuente, w, h, color, techo, d / f"detras_{n}.png",
                             letra.get("detras_ancho"), letra.get("detras_espacio"),
                             letra.get("detras_asoma", 0.35), letra.get("detras_junta", 0.10))
        if letra.get("detras_claro"):
            dt.aclarar(png, foto, letra["detras_claro"])
        print(f"Título detrás: «{' / '.join(x['renglones'])}» de {x['inicio']:.2f} a {x['fin']:.2f} s, "
              f"color {color}, cabeza en la fila {techo}")
        out.append({**x, "png": png, "inicio": local0, "fin": local1, "mascara": m,
                    "mascara_desde": t["inicio"] - 0.5})
    simbolo = dt.arco_de(proy.cargar(a.proyecto).marca, arcos)
    for x in dt.ubicar([f.split() for f in arcos], palabras, plan["tramos"]):
        from .podcast.trailer import dibujar
        from .reels.subtitulos import publico_minimo
        t, fps = plan["tramos"][x["tramo"]], round(info["video"].get("fps") or 30, 3)
        m = persona(video, info, t["inicio"] - 0.5, t["fin"] + 0.5, d / f"persona_{t['inicio']:.2f}_v2.mkv")
        portal = _portal(d)
        arco = {"medidas": portal["medidas"]} if portal else {}
        from .color.proceso import cadena_color
        foto = d / "arco_fondo.png"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t['inicio'] + x['inicio'] - x['desde_tramo'] + 0.3:.3f}",
                        "-i", str(video), "-frames:v", "1", "-vf", cadena_color(luts, info["video"].get("matriz"), info["video"].get("rango"))
                        + "," + filtro_encuadre(encuadres[x["tramo"]]), str(foto)], check=True)
        capa = dibujar("Arco", {"desde": round((x["inicio"] - x["desde_tramo"]) * fps), **dt.tinta_de_arco(simbolo, foto), **arco},
                       round((t["fin"] - t["inicio"]) * fps), d / "arco.mov", alfa=True, publico=publico_minimo([]))
        out.append({**x, "png": capa, "indices": [], "inicio": 0.0, "fin": t["fin"] - t["inicio"], "corte": True,
                    "mascara": m, "mascara_desde": t["inicio"] - 0.5})
    dt.guardar(out and [{k2: str(v2) if isinstance(v2, Path) else v2 for k2, v2 in o.items()} for o in out]
               or [], d / "detras.json")
    return out


def _capa_subtitulos(video, d, plan, info, a, detras=None):
    """Prepara la capa de subtítulos del reel. Devuelve (ruta, (ancho, alto) del video final)."""
    from .reels import subtitulos as st
    trans = json.loads((d / "transcripcion.json").read_text(encoding="utf-8"))
    estilo = st.estilo_de(proy.cargar(a.proyecto), a.estilo)
    duracion = sum(t["fin"] - t["inicio"] for t in plan["tramos"])
    palabras = st.palabras_en_salida(trans["palabras"], plan["tramos"])
    if detras:
        from .reels.detras import quitar_de_subtitulos
        palabras = quitar_de_subtitulos(palabras, detras)
    acentos = st.leer_acentos(d / "acentos.txt")
    st.marcar_acentos(palabras, acentos)
    grupos = st.agrupar(palabras, estilo["max_palabras"], estilo["max_letras"], estilo["pausa_corte"], duracion)
    if estilo.get("acento_origen") == "canva" and any(g["acento"] for g in grupos):
        st.asignar_imagenes_canva(grupos, d)
    (d / "subtitulos.json").write_text(json.dumps(grupos, ensure_ascii=False, indent=1), encoding="utf-8")
    w, h = (int(n) for n in info["video"]["resolucion"].split("x"))
    if abs(info["video"].get("rotacion") or 0) in (90, 270):
        w, h = h, w
    if a.vertical:
        w, h = (540, 960) if a.borrador else (1080, 1920)
    elif a.borrador:
        w, h = round(w * 720 / h / 2) * 2, 720
    # Remotion dibuja a 1080 de ancho (vertical) o 1920 (horizontal); ffmpeg lo escala al tamaño final.
    base = 1080 if h > w else 1920
    lw, lh = base, round(base * h / w / 2) * 2
    fps = round(info["video"].get("fps") or 30, 3)
    n_ac = sum(g["acento"] for g in grupos)
    print(f"Subtítulos: {len(grupos)} grupos ({n_ac} de acento), fuente {estilo['fuente']}"
          + (f" + {estilo['acento_fuente']}" + (" (Canva)" if estilo.get("acento_origen") == "canva" else "")
             if n_ac else "") + ". Dibujando con Remotion…")
    capa = st.renderizar_capa(grupos, estilo, lw, lh, fps, duracion, d / f"subs_{lw}x{lh}.mov")
    return capa, (w, h)


def cmd_broll_buscar(a):
    from .broll import coverr
    for v in coverr.buscar(a.consulta, vertical=True if a.vertical else None):
        print(f"{v['id']}  {v['duracion'] or 0:5.1f} s  {v['aspecto'] or ''}  {v['titulo']}")


def cmd_broll_bajar(a):
    from .broll import coverr
    print(coverr.bajar(a.id, Path(a.o)))


def cmd_estilo_analizar(a):
    from .estilos.analizar import analizar, guardar
    perfil = analizar(Path(a.video), a.nombre)
    r, m, c = perfil["ritmo"], perfil["movimiento"], perfil["color"]
    print(f"Ritmo: {r['cortes_por_minuto']} cortes/min, plano mediano {r['plano_mediano_s']} s")
    if m:
        print(f"Movimiento: {m['movimiento_medio']} {m['unidad']}, zoom en {m['parte_con_zoom'] * 100:.0f} % del tiempo")
    print(f"Color: luz {c['luz_media']}, contraste {c['contraste']}, saturación {c['saturacion']}, "
          f"temperatura {c['temperatura']:+}, paleta {' '.join(x['color'] for x in c['paleta'][:4])}")
    print(f"Texto en pantalla (aprox.): {perfil['texto']['parte_con_texto_aprox'] * 100:.0f} % del tiempo")
    if perfil["sonido"]:
        print(f"Sonido: {perfil['sonido']}")
    print(guardar(perfil, Path(a.carpeta)))


def cmd_podcast(a):
    """Podcast multicámara: sincroniza, detecta quién habla, mapa de calor y edición."""
    import numpy as np
    from .podcast import calor, multicam
    from .reels.transcribir import cargar_o_transcribir
    camaras = [Path(c) for c in a.camaras]
    carpeta = Path(a.salida or f"salidas/podcast/{camaras[0].stem}")
    audio = Path(a.audio) if a.audio else camaras[0]
    pasos = _Pasos()
    with pasos("sincronía y quién habla"):
        d = multicam.analizar(camaras, carpeta, audio)
    for c in d["camaras"][1:]:
        aviso = f"  ⚠ {c['aviso']}" if c.get("aviso") else ""
        print(f"{Path(c['archivo']).name}: desfase {c['desfase_s']:+.2f} s, confianza {c['confianza']}{aviso}")
    pl = multicam.planos(np.array(d["quien"]), reacciones=not a.sin_reacciones, movs=d["movs"])
    (carpeta / "planos.json").write_text(json.dumps(pl))
    print(f"{len(pl)} planos")
    with pasos("transcripción"):
        cargar_o_transcribir(audio, carpeta, contexto=a.contexto)
    nombres = a.nombres.split(",") if a.nombres else [c.stem for c in camaras]
    with pasos("mapa de calor"):
        r = calor.mapa(audio, carpeta, a.momentos, nombres, a.titulo or f"Podcast — {camaras[0].stem}")
    print("Mejores momentos para reels:")
    for i, m in enumerate(r["momentos"], 1):
        print(f" {i}. {calor._hms(m['inicio'])}–{calor._hms(m['fin'])} ({m['duracion']} s)  {m['texto'][:90]}…")
    print(carpeta / "mapa_calor.png")
    if a.render:
        sal = carpeta / f"{camaras[0].stem}_podcast.mp4"
        luts = None
        if a.look != "ninguno":
            from .podcast.igualar import igualar
            with pasos("igualar cámaras y color"):
                look, datos = cargar_look(a.look, a), [resumen(c) for c in camaras]
                if all(detectar_entrada(i)[0] == "rec709" for i in datos):
                    looks = igualar(camaras, look)
                else:
                    print("  ⚠ hay cámaras en Log/HLG: se aplica el look sin igualar entre cámaras")
                    looks = [look] * len(camaras)
                luts = [luts_para(i, "auto", l)[-1] for i, l in zip(datos, looks)]
        with pasos("render"):
            multicam.renderizar(d, pl, sal, desde=a.desde or 0.0, hasta=a.hasta, alto=a.alto, luts=luts)
        print(sal)
    pasos.informe()


def cmd_episodio(a):
    """Podcast completo desde una carpeta. Ver hofman/podcast/episodio.py"""
    from .podcast import calor, carpeta, episodio, repaso
    T = Path(a.trabajo)
    pr = proy.cargar(a.proyecto)
    if a.paso == "leer":
        print(carpeta.resumen_texto(carpeta.leer(Path(a.carpeta), T)))
    elif a.paso == "preparar":
        nombres = dict(x.split("=", 1) for x in a.nombres.split(",")) if a.nombres else None
        for i in episodio.preparar(Path(a.carpeta) if a.carpeta else None, T, a.bloques, nombres, a.contexto):
            print(f"Leer completo: {T}/bloque_{i}/lectura.txt  →  decidir en {T}/decisiones.json")
    elif a.paso == "armar":
        ensayo = a.desde is not None or a.hasta is not None      # un ensayo nunca pisa la versión completa
        sal = Path(a.o or T / (f"ensayo_{int(a.desde or 0)}.mp4" if ensayo else "episodio.mp4"))
        nombre = a.look or (pr.look_por_defecto if a.proyecto else "podcast")
        with episodio.ocupado(T):
            r = episodio.armar(T, sal, cargar_look(nombre, a), a.bloques, a.alto, a.desde, a.hasta, not a.sin_escuchar,
                               pr.marca, str(pr.carpeta / "fuentes") if pr.carpeta else "")
        D = T / "ensayo" if ensayo or a.bloques else T
        print(episodio.informe(r))
        mm = calor.mapa(sal, D, 8, None, a.titulo or "Episodio")
        for i, m in enumerate(mm["momentos"], 1):
            print(f"  reel {i}. {calor._hms(m['inicio'])}–{calor._hms(m['fin'])}  {m['texto'][:80]}…")
        v = repaso.video(D, sal.with_name(sal.stem + "_repaso.mp4"))
        print(sal, v or "(sin puntos para revisar)")
        if r["errores"]:
            raise SystemExit("NO ENTREGAR: el control encontró errores.")
    elif a.paso == "responder":
        resp = {int(k): v.lower().startswith("s") for k, v in (x.split("=") for x in a.respuestas)}
        print(repaso.responder(T, resp), "respuestas aplicadas; volver a armar")
    elif a.paso == "reel":
        from .reels.subtitulos import estilo_de
        t0, t1 = episodio.ajustar_a_palabras(episodio._leer(T / "transcripcion.json")["palabras"], a.desde, a.hasta)
        v = episodio.reel(T, t0, t1, Path(a.o or T / f"reel_{int(a.desde)}.mp4"), cargar_look(a.look or "podcast", a))
        ws, final, callar = episodio.palabras_de(T, t0, t1), v.with_name(v.stem + "_subtitulado.mp4"), []
        capas, efectos = [], None
        if a.animar:
            pedidos = json.loads(Path(a.animar).read_text(encoding="utf-8"))
            v, callar, capas = episodio.animar_reel(v, ws, pedidos, t1 - t0, pr.marca, str(pr.carpeta / "fuentes") if pr.carpeta else "")
            final = v
        if not a.sin_subtitulos:
            v = episodio.subtitular(v, ws, t1 - t0, estilo_de(pr), callar, final if final != v else v.with_name(v.stem + "_subtitulado.mp4"))
        golpes = episodio._leer(T / "piezas.json", {}).get("foley") or []
        if capas and golpes and not a.sin_efectos:      # golpes grabados de verdad, uno por elemento
            from .sonido import foley
            efectos = foley.para_animaciones(capas, t1 - t0, [tuple(g) for g in golpes])
        print(v if a.musica == "no" else episodio.musicalizar(v, t1 - t0, a.musica, efectos=efectos))
    elif a.paso == "entrega":
        from .podcast import entrega
        for p in entrega.preparar(T, Path(a.o or T / "entrega"), a.titulo or "episodio"):
            print(p)
    elif a.paso == "animar":
        from .podcast import trailer
        guion = json.loads((T / "piezas.json").read_text(encoding="utf-8"))
        for que in a.respuestas or list(guion):
            print(trailer.hacer(que, guion, T, cargar_look(a.look or "podcast", a), pr.marca, pr.carpeta, T / "piezas" / f"{que}.mp4"))


def cmd_lut(a):
    look = cargar_look(a.look, a)
    salida = Path(a.o or f"salidas/luts/{a.entrada}_a_{look.nombre}.cube")
    print(construir_lut(a.entrada, look, salida, a.tamano))


def main(argv=None):
    p = argparse.ArgumentParser(prog="hofman", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--proyecto", help="carpeta en proyectos/ (marca y looks)")
    sub = p.add_subparsers(dest="cmd", required=True)
    from . import cli_animar, cli_tomas
    cli_tomas.registrar(sub)
    cli_animar.registrar(sub)
    s = sub.add_parser("proyectos"); s.set_defaults(f=cmd_proyectos)

    s = sub.add_parser("info"); s.add_argument("video"); s.set_defaults(f=cmd_info)
    s = sub.add_parser("audio"); s.add_argument("video"); s.add_argument("--pista", type=int, default=0); s.set_defaults(f=cmd_audio)

    color = sub.add_parser("color").add_subparsers(dest="sub", required=True)

    def comunes(s, video=True):
        if video:
            s.add_argument("video")
            s.add_argument("--entrada", default="auto", choices=["auto", *ENTRADAS, "dlogm"])
            s.add_argument("--lut-tecnico", help="LUT oficial de la cámara (LOG a Rec.709)")
            s.add_argument("--salida", help="carpeta de salida (por defecto salidas/<video>/)")
        s.add_argument("--look", help="nombre del look (por defecto, el de la marca del proyecto)")
        s.add_argument("--proyecto", default=argparse.SUPPRESS, help="carpeta en proyectos/")
        s.add_argument("--exposicion", type=float, help="ajuste en pasos, ej. 0.3 o -0.5")
        s.add_argument("--temperatura", type=float, help="-1 frío ... 1 cálido")
        s.add_argument("--tinte", type=float, help="-1 verde ... 1 magenta")

    s = color.add_parser("vista"); comunes(s); s.add_argument("--n", type=int, default=3); s.set_defaults(f=cmd_vista)
    s = color.add_parser("looks"); comunes(s); s.add_argument("--t", type=float, help="segundo del fotograma"); s.set_defaults(f=cmd_looks)
    s = color.add_parser("render"); comunes(s); s.add_argument("-o"); s.add_argument("--desde", type=float); s.add_argument("--duracion", type=float); s.set_defaults(f=cmd_render)
    s = color.add_parser("lut"); comunes(s, video=False); s.add_argument("--entrada", required=True, choices=ENTRADAS)
    s.add_argument("-o"); s.add_argument("--tamano", type=int, default=65); s.set_defaults(f=cmd_lut)

    br = sub.add_parser("broll", help="B-roll de stock (Coverr)").add_subparsers(dest="sub", required=True)
    s = br.add_parser("buscar"); s.add_argument("consulta"); s.add_argument("--vertical", action="store_true")
    s.set_defaults(f=cmd_broll_buscar)
    s = br.add_parser("bajar"); s.add_argument("id"); s.add_argument("-o", required=True)
    s.set_defaults(f=cmd_broll_bajar)
    s = sub.add_parser("podcast", help="podcast multicámara: quién habla, mapa de calor y edición")
    s.add_argument("camaras", nargs="+", help="un video por persona; el primero es la referencia de tiempo")
    s.add_argument("--audio", help="audio principal (por defecto, el de la primera cámara)")
    s.add_argument("--nombres", help="nombres en el orden de las cámaras, separados por coma")
    s.add_argument("--salida"); s.add_argument("--titulo"); s.add_argument("--contexto")
    s.add_argument("--momentos", type=int, default=8)
    s.add_argument("--sin-reacciones", action="store_true", help="sin planos cortos de quien escucha en monólogos largos")
    s.add_argument("--look", default="podcast", help="look de color, con cámaras igualadas («ninguno» = original)")
    s.add_argument("--render", action="store_true", help="armar el video editado")
    s.add_argument("--desde", type=float); s.add_argument("--hasta", type=float)
    s.add_argument("--alto", type=int, default=1080)
    s.set_defaults(f=cmd_podcast, exposicion=None, temperatura=None, tinte=None)
    s = sub.add_parser("episodio", help="podcast completo desde una carpeta con varias cámaras")
    s.add_argument("paso", choices=["leer", "preparar", "armar", "responder", "reel", "animar", "entrega"])
    s.add_argument("respuestas", nargs="*", help="responder: 1=si 2=no · animar: trailer entrada paso (guion en T/piezas.json)")
    s.add_argument("--carpeta", help="carpeta con todos los videos"); s.add_argument("--trabajo", required=True)
    s.add_argument("--bloques", type=int, nargs="+"); s.add_argument("--nombres", help="1=Susi,2=Nati (número de cámara)")
    s.add_argument("--contexto"); s.add_argument("--look"); s.add_argument("--titulo"); s.add_argument("-o")
    s.add_argument("--alto", type=int, default=1080); s.add_argument("--desde", type=float); s.add_argument("--hasta", type=float)
    s.add_argument("--sin-escuchar", action="store_true", help="no volver a transcribir el resultado (solo ensayos)")
    s.add_argument("--sin-subtitulos", action="store_true", help="reel: dejarlo limpio")
    s.add_argument("--sin-efectos", action="store_true", help="reel: animaciones sin sonido")
    s.add_argument("--musica", default="emotiva", help="reel: ruta de una canción, un estilo propio (emotiva, intima…) o «no»")
    s.add_argument("--animar", help="reel: JSON con animaciones que caen en la palabra (ver «animar --tipos»)")
    s.set_defaults(f=cmd_episodio, exposicion=None, temperatura=None, tinte=None)
    es = sub.add_parser("estilo", help="aprender el estilo de un video de referencia").add_subparsers(dest="sub", required=True)
    s = es.add_parser("analizar"); s.add_argument("video"); s.add_argument("--nombre")
    s.add_argument("--carpeta", default="estilos/referentes", help="dónde guardar el perfil")
    s.set_defaults(f=cmd_estilo_analizar)
    reel = sub.add_parser("reel").add_subparsers(dest="sub", required=True)
    s = reel.add_parser("cortes"); s.add_argument("video")
    s.add_argument("--salida"); s.add_argument("--proyecto", default=argparse.SUPPRESS)
    s.add_argument("--modelo", help="modelo de Whisper (por defecto large-v3-turbo)")
    s.add_argument("--contexto", help="nombres o palabras difíciles, para que Whisper los escriba bien")
    s.add_argument("--idioma", help="idioma del video: es (por defecto), en, pt… o auto para reconocerlo")
    s.add_argument("--canal", type=int, choices=[0, 1], help="0 izquierdo, 1 derecho (si hay dos micrófonos)")
    s.add_argument("--palmada", action="store_true", help="una palmada descarta el intento anterior")
    s.add_argument("--conservar-repetidas", action="store_true",
                   help="no elegir entre tomas de la misma frase: dejarlas todas")
    s.add_argument("--largo", action="store_true",
                   help="conversación/podcast: los «corte» dudosos no se aplican, van a la lista para revisar")
    s.add_argument("--dos-mics", action="store_true", help="dos micrófonos en estéreo: usa los turnos de cada uno")
    s.set_defaults(f=cmd_reel_cortes)
    s = reel.add_parser("decidir"); s.add_argument("video"); s.add_argument("--id", required=True)
    s.add_argument("--salida"); s.add_argument("--proyecto", default=argparse.SUPPRESS)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--aceptar", action="store_true"); g.add_argument("--rechazar", action="store_true")
    g.add_argument("--desde", type=float, help="segundo exacto donde empieza lo que se quita")
    g.add_argument("--toma", type=int, help="tomas repetidas: número de la toma que se queda")
    s.set_defaults(f=cmd_reel_decidir)
    s = reel.add_parser("render"); comunes(s); s.add_argument("--plan"); s.add_argument("-o")
    s.add_argument("--borrador", action="store_true", help="baja resolución y rápido, para revisar")
    s.add_argument("--vertical", action="store_true", help="9:16 siguiendo la cara, con zoom entre cortes")
    s.add_argument("--subtitulos", action="store_true", help="subtítulos con el estilo de la marca (Remotion)")
    s.add_argument("--musica", choices=["hofman", "pista", "instagram", "voz"],
                   help="sonido final: música de Hofman, una pista con licencia, sin música (para Instagram) o solo voz")
    s.add_argument("--pista", help="canción con licencia para --musica pista")
    s.add_argument("--pista-desde", type=float, help="segundo de la canción donde empezar (si no lo dices, Hofman escoge la mejor parte)")
    s.add_argument("--tono", default="emotiva", help="carácter de la música de Hofman: emotiva, esperanza, intima")
    s.add_argument("--efectos", action="store_true",
                   help="agregar efectos sintéticos (golpe al inicio, brillo en acentos); apagados por defecto")
    s.add_argument("--sin-efectos", action="store_true", help=argparse.SUPPRESS)  # compatibilidad
    s.add_argument("--nivel-musica", type=float, default=-20,
                   help="nivel de la música de Hofman en dBFS antes de mezclar (más alto = se oye más; antes -27)")
    s.add_argument("--cierre", type=float, nargs="?", const=4.5, help="tarjeta final de N segundos (cierre.txt)")
    s.add_argument("--aislar", action="store_true", help="quita retumbe, roces y golpes de micrófono mezclados con la voz")
    s.add_argument("--canal-voz", type=int, choices=(0, 1), help="con --aislar y un micrófono por canal: el canal limpio")
    s.add_argument("--cierre-video", help="cierre ya animado (video): va completo al final, con la música del reel")
    s.add_argument("--acercar", type=float, default=1.14,
                   help="cuánto puede acercarse el encuadre para no dejar aire encima del pelo (1 = nada)")
    s.add_argument("--estilo", help="estilo de subtítulos de estilos/ (p. ej. old-money); por defecto, el de la marca")
    s.add_argument("--punch", type=float, default=1.0,
                   help="zoom fijo en tramos alternos (1 = sin zoom). Los zooms animados van en zooms.txt")
    s.set_defaults(f=cmd_reel_render)

    argv = list(sys.argv[1:] if argv is None else argv)
    for i, x in enumerate(argv[:-1]):  # «--cierre VIDEO»: el video no es la duración de la tarjeta
        if x == "--cierre" and "render" in argv and not argv[i + 1].replace(".", "", 1).isdigit():
            argv[i] = "--cierre=4.5"
    a = p.parse_args(argv)
    a.proyecto = getattr(a, "proyecto", None)
    a.f(a)


if __name__ == "__main__":
    main()
