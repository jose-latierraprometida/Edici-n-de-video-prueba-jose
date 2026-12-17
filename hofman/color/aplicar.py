"""Preparar los LUT que se aplican a un video (técnico de cámara + look)."""
from pathlib import Path
import sys

from ..medios import detectar_entrada
from ..proyecto import RAIZ
from .look import Look
from .lut import construir_lut

OFICIALES = RAIZ / "luts" / "oficiales"
GENERADOS = RAIZ / "luts" / "generados"


def luts_para(info: dict, entrada: str, look: Look, lut_tecnico: str | None = None, avisar=True) -> list[Path]:
    if entrada == "auto":
        entrada, nota = detectar_entrada(info)
        if avisar:
            print(f"[color] {Path(info['archivo']).name}: {nota}", file=sys.stderr)
    if entrada == "hdr":
        raise SystemExit(f"{info['archivo']}: video HDR PQ, no soportado. Graba en HLG, LOG o Rec.709.")
    luts = []
    if entrada == "dlogm" or lut_tecnico:
        tecnico = Path(lut_tecnico) if lut_tecnico else next(iter(sorted(OFICIALES.glob("*[Dd]-*[Ll]og*[Mm]*.cube"))), None)
        if not tecnico or not tecnico.exists():
            raise SystemExit("Para D-Log M pon el LUT oficial de DJI (D-Log M a Rec.709) en luts/oficiales/ "
                             "o usa --lut-tecnico RUTA.cube")
        luts.append(tecnico)
        entrada = "rec709"
    cache = GENERADOS / f"{entrada}__{look.nombre}__{abs(hash(repr(look))) % 10**8}.cube"
    if not cache.exists():
        construir_lut(entrada, look, cache)
    luts.append(cache)
    return luts
