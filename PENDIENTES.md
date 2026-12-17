# Pendientes de Hofman

Estado al 17 dic 2026 (noche). Lo trabaja Claude Code en el Mac de Jose (`~/Hofman`).
Reel de prueba: testimonio de Diana para Coloreando Corazones (`IMG_3900.mov`,
carpeta `salidas/coloreando-corazones/IMG_3900/` con guion.txt, acentos.txt, zooms.txt, detras.txt y cierre.txt).
Render de referencia: `reel render IMG_3900.mov --vertical --subtitulos --cierre 4 --musica hofman`.

Reglas de edición de Jose: ver `CLAUDE.md` (ORGÁNICO y CINEMATOGRÁFICO).

## Hoja de ruta (en orden)

1. **Revisar la prueba de 15 s de Diana** (Jose). Inicio con voz, cortes orgánicos, sin desenfoque,
   solo música, zoom A en «sanación», título «Coloreando / Corazones» detrás de Diana.
2. **Render completo y medir el tiempo** en el Mac: total, fps, veces la duración, tiempo por paso y
   memoria máxima. Comparar con la nube (12 min 52 s, ~4 fps).
3. **Acabado de la entrega:**
   - Una sola codificación al agregar la tarjeta final (hoy se codifica dos veces).
   - Tarjeta final: «BIO» queda sola en una línea.
   - Soporte de Apple Log 2 (Jose graba con Blackmagic Camera).
4. **B-roll:**
   - Coverr (API, videos de stock gratis): buscar por frase del guion, descargar y montar.
     Necesita la clave de Jose en `~/.config/hofman/claves.toml` (nunca en el repo).
   - Wan 2.2 TI2V-5B local (texto/imagen → video). Si no cabe en 18 GB: GGUF o Wan 2.1 1.3B.
   - **Siguiente intento (aprobado por Jose):** Wan 2.2 en versión comprimida GGUF con ComfyUI.
     La versión completa se quedó sin RAM (18 GB) en el revelado, a los 49 min; Wan 2.1 1.3B sí
     termina pero sale con verdes quemados y manchas. Probar GGUF Q4/Q5 del generador + revelado
     por partes (tiles) o en CPU, a 480x832 y 25-30 pasos. Medir tiempo, memoria y calidad; mandar
     el clip a Jose en el chat. Si tampoco sirve, quedarse con Coverr.
5. **Aprendizaje de estilos de referentes:** analizar un video de referencia (ritmo de cortes,
   movimiento de cámara, color, textos y sonido) y guardarlo como perfil en `estilos/`.
6. **Biblioteca profesional de motion graphics en Remotion**, que se amplía recreando animaciones
   de referentes; cada componente con su vista previa.
7. **Módulo de podcast** (sincronizar cámaras, hablantes) y **mapa de calor de momentos**
   (dónde están los mejores momentos para reels).

## Hecho el 17 dic 2026
- Google Sans en Coloreando Corazones; música a -20 dBFS con entrada suave y compresión suave.
- Zooms anclados a la cara: A cúspide y B impacto (`zooms.txt`); «respira» apagado (se vio movido).
- Cortes orgánicos y control antes de entregar (`hofman/reels/control.py`).
- Sin desenfoque de fondo ni efectos de sonido por defecto.
- Títulos detrás de la persona (`detras.txt`, `hofman/reels/detras.py`).
