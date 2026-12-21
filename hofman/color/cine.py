"""Look de cámara de cine: que un video de teléfono se sienta grabado con cámara grande.

Sección [cine] de un look (valores 0 a 1; sutil ≈ 0.2-0.5):
  fondo    = 0.5   # desenfoque del fondo según la distancia (persona + profundidad)
  caida    = 0.6   # cómo crece el desenfoque con la distancia: menor = más gradual
  nitidez  = 0.3   # quita la nitidez artificial del teléfono
  verdes   = 0.3   # verdes menos saturados para que la piel resalte
  halation = 0.15  # halo rojizo de película en los bordes muy claros
  vineta   = 0.25  # bordes un poco más oscuros
Va antes del [acabado] (mist, glow, grano), así el grano queda parejo en todo el cuadro.
"""
import math

from .acabado import difuminar


def usa_mascara(cine: dict | None) -> bool:
    return bool(cine) and float(cine.get("fondo", 0) or 0) > 0


def filtro(cine: dict, ancho: int, alto: int, entrada: str, mascara: str | None, salida: str) -> list[str]:
    """Partes de filter_complex que leen `entrada` (y `mascara`) y dejan el resultado en `salida`."""
    g = lambda k: float(cine.get(k, 0) or 0)
    lado = min(ancho, alto)
    u = lado / 1080
    partes = []
    cad = ["format=gbrp16le"]
    if g("nitidez"):
        cad.append(f"gblur=sigma={(0.3 + 0.9 * g('nitidez')) * u:.2f}")
    if g("verdes"):
        v = min(g("verdes"), 1)
        cad.append(f"huesaturation=saturation={-0.45 * v:.3f}:intensity={-0.04 * v:.3f}:colors=g")
    actual = "[cn0]"
    partes.append(f"{entrada}{','.join(cad)}{actual}")
    if g("fondo") and mascara:
        partes += _fondo(actual, mascara, "[cn1]", g("fondo"), ancho, alto, u, float(cine.get("caida", 0.6)))
        actual = "[cn1]"
    if g("halation"):
        k = min(g("halation"), 1) * 0.7
        s = 0.006 * lado
        partes.append(f"{actual}split[cnh0][cnh1];[cnh1]colorlevels=rimin=0.78:gimin=0.78:bimin=0.78,"
                      f"{difuminar(s, ancho, alto)},colorchannelmixer=rr={k:.3f}:gg={k * 0.28:.3f}:bb={k * 0.06:.3f}[cnh2];"
                      f"[cnh0][cnh2]blend=all_mode=screen[cn2]")
        actual = "[cn2]"
    if g("vineta"):
        ang = 0.15 + 0.55 * min(g("vineta"), 1)
        partes.append(f"{actual}vignette=angle={ang:.3f}:eval=init[cn3]")
        actual = "[cn3]"
    partes.append(f"{actual}null{salida}")
    return partes


def _fondo(entrada: str, mapa: str, salida: str, fuerza: float, ancho: int, alto: int, u: float,
           caida: float = 0.6) -> list[str]:
    """Desenfoque en dos niveles guiado por el mapa de foco (Y) y la persona (U).

    El fondo se desenfoca «sin la persona» (promedio ponderado: desenfoque(img·w) / desenfoque(w),
    con w = fondo), así los bordes claros de la persona no se derraman sobre el fondo (sin halo).
    """
    f = min(fuerza, 1)
    s1, s2 = (2 + 5 * f) * u, (5 + 18 * f) * u
    p = [f"{mapa}format=yuv444p,scale={ancho}:{alto},format=yuv444p,extractplanes=u+v[fu][fv]",
         "[fu]split[fu1][fu2]",
         "[fu1]negate,format=gbrp16le,split=4[w1][w2][w3][w4]",
         # foco = máx(persona, cercanía^caída)
         f"[fv]lut=c0='255*pow(val/255,{caida:.3f})'[fc];[fu2][fc]blend=all_mode=lighten,split[fya][fyb]",
         "[fya]lut=c0='clip(2*val,0,255)',format=gbrp16le[fa]",
         "[fyb]lut=c0='clip(2*val-255,0,255)',format=gbrp16le[fb]",
         f"{entrada}split=3[nit][x1][x2]"]
    for k, (s, wa, wb) in enumerate(((s1, "[w1]", "[w2]"), (s2, "[w3]", "[w4]")), start=1):
        p.append(f"[x{k}]{wa}blend=all_mode=multiply,gblur=sigma={s:.1f}[p{k}]")
        p.append(f"{wb}gblur=sigma={s:.1f},split[d{k}a][d{k}b]")
        p.append(f"[p{k}][d{k}a]blend=all_mode=darken,format=gbrp[n{k}]")
        # la división de ffmpeg se desborda en 16 bits; en 8 bits es exacta y el fondo ya va desenfocado
        p.append(f"[d{k}b]format=gbrp[e{k}];[n{k}][e{k}]blend=all_mode=divide,format=gbrp16le[l{k}]")
    p.append("[l2][l1][fa]maskedmerge[cerca]")
    p.append(f"[cerca][nit][fb]maskedmerge{salida}")
    return p
