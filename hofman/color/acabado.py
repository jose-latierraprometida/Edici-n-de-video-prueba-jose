"""Acabado de cine: mist (difusión tipo Black Pro-Mist), glow en altas luces y grano.

Se define en la sección [acabado] de un look, con valores de 0 a 1 (sutil ≈ 0.1-0.2):
  mist  = 0.15   # niebla suave: baja el microcontraste y abre un halo leve
  glow  = 0.12   # brillo que se escapa de las altas luces (cielo, ventanas, piel brillante)
  grano = 0.10   # grano fino de película, solo en la luz (no en el color)
"""


def filtro(acabado: dict, ancho: int, alto: int) -> str:
    """Cadena de filtros ffmpeg para el acabado (o "" si no hay). Trabaja en RGB de 16 bits."""
    mist = float(acabado.get("mist", 0) or 0)
    glow = float(acabado.get("glow", 0) or 0)
    grano = float(acabado.get("grano", 0) or 0)
    if not (mist or glow or grano):
        return ""
    lado = min(ancho, alto)
    partes = ["format=gbrp16le"]
    if mist or glow:
        n = 1 + bool(mist) + bool(glow)
        partes = [f"format=gbrp16le,split={n}[ac0]" + ("[acm]" if mist else "") + ("[acg]" if glow else "")]
        actual = "[ac0]"
        if mist:
            s = lado * 0.012
            partes.append(f"[acm]gblur=sigma={s:.1f}[acmb]")
            m = min(mist, 1) * 0.5
            # «mix» con pesos (la opacidad de «blend» no es fiable en 16 bits)
            partes.append(f"{actual}[acmb]mix=inputs=2:weights='{1 - m:.3f} {m:.3f}'[acmo]")
            actual = "[acmo]"
        if glow:
            s = lado * 0.03
            # solo lo más claro (sobre ~70 %) se difumina y se suma con «screen»
            k = min(glow, 1) * 0.6
            partes.append(f"[acg]colorlevels=rimin=0.7:gimin=0.7:bimin=0.7,gblur=sigma={s:.1f},"
                          f"colorchannelmixer=rr={k:.3f}:gg={k:.3f}:bb={k:.3f}[acgb]")
            partes.append(f"{actual}[acgb]blend=all_mode=screen[acgo]")
            actual = "[acgo]"
        partes.append(f"{actual}null")
    cadena = ";".join(partes)
    if grano:
        # ruido temporal solo en la luminancia; un poco más grueso que el píxel para que parezca película
        fuerza = max(1, round(grano * 40))
        cadena += f",format=yuv444p10le,noise=c0s={fuerza}:c0f=t,format=gbrp16le"
    return cadena
