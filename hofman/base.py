"""Base gráfica de Hofman: diagramaciones favoritas que cada marca viste con su letra, colores y símbolo.

    [base]  en marca.toml (todo opcional):  papel, luz, sombra, tinta, acento (colores) · titulos, cuerpo (letras) · sello (0 = letra limpia)
"""
from __future__ import annotations

import json
from pathlib import Path


def portico(marca: dict, carpeta: Path, textos: dict, salida: Path, cuadro: list[int] | None = None, segundos: float = 9.0) -> Path:
    """Cierre «Pórtico» 1080x1920. textos: antetitulo, titulo (lista), bajada, destacado, sub, detalle, accion, firma.
    cuadro = [n…]: solo esas imágenes quietas, para aprobar el diseño antes de animar."""
    from .podcast.trailer import dibujar
    from .reels.subtitulos import _fuentes_publicas, publico_minimo
    b, t, c = marca.get("base", {}), marca.get("tipografia", {}), marca.get("colores", {})
    tit = b.get("titulos", t.get("titulos", "Archivo"))
    cue = b.get("cuerpo", t.get("cuerpo", tit))
    fuentes = [f for x in dict.fromkeys((tit, cue)) for f in _fuentes_publicas(x, str(Path(carpeta) / "fuentes"))]
    logo = Path(carpeta) / "logo" / "trazos.json"
    colores = {"papel": b.get("papel", c.get("crema", c.get("marfil", "#E4DECD"))), "luz": b.get("luz", c.get("durazno", "#E3CDA9")),
               "sombra": b.get("sombra", "#A39382"), "tinta": b.get("tinta", c.get("texto", c.get("negro", "#2B2520"))),
               "acento": b.get("acento", c.get("borgona", "#A3553A"))}
    props = {"fuentes": fuentes, "titulos": tit, "cuerpo": cue, "peso": b.get("peso", 600), "sello": b.get("sello", 2.4), "colores": colores,
             "simbolo": json.loads(logo.read_text()).get("simbolo") if logo.exists() else None, **textos}
    return dibujar("Portico", props, int(round(segundos * 30)), Path(salida), cuadro, publico=publico_minimo([f["archivo"] for f in fuentes]))
