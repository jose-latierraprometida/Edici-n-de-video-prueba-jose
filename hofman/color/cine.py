"""Look de cámara de cine: que un video de teléfono se sienta grabado con cámara grande.

Sección [cine] de un look (valores 0 a 1; sutil ≈ 0.2-0.5):
  fondo    = 0.5   # desenfoque del fondo con máscara de persona (lente abierto)
  nitidez  = 0.3   # quita la nitidez artificial del teléfono
  verdes   = 0.3   # verdes menos saturados para que la piel resalte
  halation = 0.15  # halo rojizo de película en los bordes muy claros
  vineta   = 0.25  # bordes un poco más oscuros
Va antes del [acabado] (mist, glow, grano), así el grano queda parejo en todo el cuadro.
"""
import math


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
        s = (4 + 16 * min(g("fondo"), 1)) * u
        partes.append(f"{actual}split[cnf][cnn];[cnf]gblur=sigma={s:.1f}[cnb];"
                      f"{mascara}format=gray,scale={ancho}:{alto},format=gbrp16le[cnm];"
                      f"[cnb][cnn][cnm]maskedmerge[cn1]")
        actual = "[cn1]"
    if g("halation"):
        k = min(g("halation"), 1) * 0.7
        s = 0.006 * lado
        partes.append(f"{actual}split[cnh0][cnh1];[cnh1]colorlevels=rimin=0.78:gimin=0.78:bimin=0.78,"
                      f"gblur=sigma={s:.1f},colorchannelmixer=rr={k:.3f}:gg={k * 0.28:.3f}:bb={k * 0.06:.3f}[cnh2];"
                      f"[cnh0][cnh2]blend=all_mode=screen[cn2]")
        actual = "[cn2]"
    if g("vineta"):
        ang = 0.15 + 0.55 * min(g("vineta"), 1)
        partes.append(f"{actual}vignette=angle={ang:.3f}:eval=init[cn3]")
        actual = "[cn3]"
    partes.append(f"{actual}null{salida}")
    return partes
