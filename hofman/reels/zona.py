"""Zona segura de los Reels de Instagram en un video de 1080x1920: lo que los botones, el nombre y el texto de la app no tapan.
Medida más estricta (la que Meta pide en pauta): 14 % arriba, 35 % abajo y 6 % a cada lado. Regla de Jose, 22 dic 2026."""
ANCHO, ALTO = 1080, 1920
ARRIBA, ABAJO, LADO = 270, 1248, 65        # px: los textos van entre ARRIBA y ABAJO, y a LADO px o más de cada borde
CINTA = 78                                 # alto de la cinta, que se apoya en ARRIBA
TITULO = ARRIBA + CINTA + 30               # el título de detrás empieza bajo la cinta
SUBTITULOS = 0.585                         # centro del bloque de subtítulos: con renglón de abajo termina en ABAJO
CARA_MAX = 0.23                            # alto máximo de la cara: el pelo queda bajo la cinta y el mentón encima de los subtítulos
CIERRE_ABAJO = 1560                        # el cierre a pantalla completa puede llegar hasta aquí (publicación normal, no pauta)


def fuera(caja: tuple[float, float, float, float], abajo: int = ABAJO) -> list[str]:
    """Por qué lados se sale una caja (x0, y0, x1, y1) de la zona segura."""
    x0, y0, x1, y1 = caja
    return [n for n, mal in (("izquierda", x0 < LADO), ("arriba", y0 < ARRIBA), ("derecha", x1 > ANCHO - LADO), ("abajo", y1 > abajo)) if mal]
