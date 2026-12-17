# Pendientes de Hofman

Estado al 17 dic 2026. Lo trabaja Claude Code en el Mac de Jose (`~/Hofman`).
Reel de prueba: testimonio de Diana para Coloreando Corazones (`IMG_3900.mov`,
carpeta `salidas/coloreando-corazones/IMG_3900/` con guion.txt, acentos.txt y cierre.txt).
Render de referencia: `reel render IMG_3900.mov --vertical --subtitulos --cierre --musica hofman`.

## Pedidos de Jose sobre el reel final (en orden)

1. **Tipografía: Google Sans** en lugar de Playfair Display para los subtítulos de Coloreando Corazones.
   - Cambiar `[subtitulos]` / `[tipografia]` en `proyectos/coloreando-corazones/marca.toml`.
   - Verificar que exista en Google Fonts (hay «Google Sans Flex» y «Google Sans Code»); si
     `hofman/fuentes.py` no la encuentra, usar la variante disponible o el archivo local en
     `proyectos/coloreando-corazones/fuentes/`. Revisar tildes y ñ.
   - Preguntar si los acentos siguen en Pinyon Script o también cambian.

2. **La música casi no se oye.**
   - Hoy: música a -27 dBFS RMS (`hofman/sonido/sonorizar.py`) y compresión lateral fuerte
     (`hofman/sonido/mezcla.py`: ratio 6, threshold 0.02).
   - Subir la música a unos -20 dBFS, bajar la compresión (ratio 2-3) para que se sienta debajo
     de la voz y suba en las pausas y en la tarjeta final. Parámetro `--nivel-musica`.
   - Exportar la música sola (`musica.wav`) para que Jose la escuche y apruebe el carácter.

3. **Zooms fluidos con aceleración** (ease-in / ease-out).
   - Hoy el punch-in alterna de golpe entre tramos (`hofman/reels/encuadre.py`, `filtro_encuadre`).
   - Animar el recorte dentro del tramo con curva suave (smoothstep) en la expresión de `crop`
     sobre `t`: acercamientos lentos y continuos; transiciones de zoom de ~0,4-0,8 s con
     aceleración al inicio y al final, sin saltos. Mantener `--punch` como intensidad.

4. **Textos de acento detrás de la persona** (efecto «texto detrás del sujeto»).
   - Usar la máscara de persona del mapa de foco (`foco.mkv`, plano U, ver `hofman/color/mascara.py`).
   - Orden de capas: fondo → texto de acento → persona encima
     (`maskedmerge(video_con_texto, video_original, persona)`), solo para los grupos de acento.
   - Texto grande, detrás de la cabeza/hombros; los subtítulos normales siguen delante.
   - Mostrar primero un fotograma de prueba antes del render completo.

## Además
- Evitar la doble codificación al agregar la tarjeta final (hoy se codifica dos veces).
- Medir el tiempo de render en el Mac (en la nube: 13 min el reel de 48 s).
- Tarjeta final: «BIO» queda sola en una línea; acortar o achicar.
- Soporte de Apple Log 2 (Jose graba con Blackmagic; por ahora elegir «Apple Log»).
