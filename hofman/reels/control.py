"""Control antes de entregar un reel: errores que Jose ya señaló y no deben volver.

Hofman tiene dos palabras mayores: ORGÁNICO y CINEMATOGRÁFICO. Cada control nace de un error real
(17-dic-2026, reel de Diana). Devuelve avisos en lenguaje simple; lista vacía = todo bien.
"""
from .cortes import AHORRO_MIN

TRAMO_MIN = 0.8        # un plano más corto se siente como un salto
CERCA_MIN = 1.2        # acercamiento mínimo para que un cambio de plano se sienta a propósito
VOZ_AL_INICIO = 0.35   # segundos máximos antes de que se oiga la voz


def gagueos(palabras: list[dict], tramos: list[dict], mapa) -> list[str]:
    """Repeticiones que el texto no muestra: Whisper junta «en… en… en» en un solo «en» larguísimo.
    Una palabra que dura mucho más de lo que se tarda en decirla y suena en varios golpes de voz separados es sospechosa."""
    avisos = []
    for i, w in enumerate(palabras):
        letras = sum(c.isalpha() for c in w["texto"])
        normal = 0.22 + 0.085 * letras
        a, b = w["inicio"], w["fin"]
        if b - a < 1.9 * normal or not any(t["inicio"] < b and a < t["fin"] for t in tramos):
            continue
        golpes = [g for g in mapa.islas_de_voz(a, b, unir=0.05, minimo=0.09)]
        if len(golpes) >= 2:
            avisos.append(f"«{w['texto'].strip()}» ({a:.2f}-{b:.2f} s) dura {b - a:.1f} s y suena en {len(golpes)} golpes de voz: "
                          "puede ser un gagueo o una repetición. Escuchar y ver el espectrograma.")
    return avisos


def revisar_plan(plan: dict, mapa=None) -> list[str]:
    avisos = []
    tramos = plan["tramos"]
    if not tramos:
        return ["El plan no tiene tramos."]
    # 1) Inicio sin voz: ruido o la persona mirando al camarógrafo antes de hablar
    if mapa is not None:
        t0 = tramos[0]
        islas = mapa.islas_de_voz(t0["inicio"], t0["fin"], unir=0.25, minimo=0.12)
        if islas and islas[0][0] - t0["inicio"] > VOZ_AL_INICIO:
            avisos.append(f"El reel empieza con {islas[0][0] - t0['inicio']:.2f} s sin voz "
                          f"(desde {t0['inicio']:.2f} s del original).")
    # 2) Planos demasiado cortos
    for t in tramos:
        d = t["fin"] - t["inicio"]
        if d < TRAMO_MIN:
            avisos.append(f"Plano de {d:.2f} s («{t.get('texto', '')[:40]}»): muy corto, se siente como salto.")
    # 3) Cortes que solo quitan un silencio corto (no ahorran tiempo y vuelven el video brusco)
    for a, b in zip(tramos, tramos[1:]):
        if a.get("parte") == b.get("parte"):
            hueco = b["inicio"] - a["fin"]
            if 0 < hueco < AHORRO_MIN:
                avisos.append(f"Corte de {hueco:.2f} s entre «…{a.get('texto', '')[-25:]}» y "
                              f"«{b.get('texto', '')[:25]}…»: no ahorra tiempo.")
    # 4) Palabras repetidas por solape entre tramos (un pedazo del original sale dos veces)
    vistos = sorted((t["inicio"], t["fin"]) for t in tramos)
    for (a0, a1), (b0, b1) in zip(vistos, vistos[1:]):
        if b0 < a1 - 0.01:
            avisos.append(f"Dos tramos usan el mismo pedazo del original ({b0:.2f}-{min(a1, b1):.2f} s): "
                          "se oiría repetido.")
    # 6) Un corte sobre la misma toma con un acercamiento chiquito parece un salto, no una decisión
    for t in tramos:
        if 1.0 < t.get("cerca", 1.0) < CERCA_MIN:
            avisos.append(f"El corte de «{t.get('texto', '')[:30]}» solo acerca {t['cerca']:.2f}x: parece un error. "
                          f"Usar al menos {CERCA_MIN}x o ninguno.")
    # 5) Palabras cortadas en el borde: hay voz justo en el punto de corte
    if mapa is not None:
        u = mapa.umbral_silencio() + 0.5 * (mapa.voz - mapa.umbral_silencio())
        for t in tramos:
            for nombre, x in (("empieza", t["inicio"]), ("termina", t["fin"])):
                if mapa.en(x) > u:
                    avisos.append(f"El tramo «{t.get('texto', '')[:30]}» {nombre} en plena voz ({x:.2f} s): "
                                  "puede cortar una palabra.")
    return avisos


def revisar_render(opciones: dict) -> list[str]:
    """Opciones del render que Jose descartó."""
    avisos = []
    if opciones.get("efectos"):
        avisos.append("Lleva efectos de sonido sintéticos: Jose pidió solo música.")
    if opciones.get("desenfoque"):
        avisos.append("Lleva desenfoque de fondo: Jose lo descartó (grabará en modo cine).")
    if opciones.get("respira"):
        avisos.append("Lleva «respira»: en la prueba se vio movido.")
    if opciones.get("punch", 1.0) != 1.0:
        avisos.append("Lleva zoom en cada corte (--punch): se veía como cámara temblando.")
    return avisos
