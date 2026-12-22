# Pendientes de Hofman

Estado al 21 dic 2026 (madrugada). Lo trabaja Claude Code en el Mac de Jose (`~/Hofman`).
Reel de prueba: testimonio de Diana para Coloreando Corazones (`IMG_3900.mov`,
carpeta `salidas/coloreando-corazones/IMG_3900/` con guion.txt, acentos.txt, zooms.txt, detras.txt y cierre.txt).
Render de referencia: `reel render IMG_3900.mov --vertical --subtitulos --cierre 4 --musica hofman`.

Reglas de edición de Jose: ver `CLAUDE.md` (ORGÁNICO y CINEMATOGRÁFICO).

## Hecho: reel de testimonio de Coloreando Corazones, aprobado por Jose el 21 dic 2026 (versión 18)

## En curso: carpeta de testimonios de Coloreando Corazones (22 dic 2026)

- Hechos: 6 de día y 2 de noche (IMG_7765 e IMG_7767, ya en zona segura).
- Pasar a la zona segura los 6 de día y el aprobado, junto con las correcciones de Jose a cada uno (volver a armar, no solo mover la cinta).
- Videos de baja calidad (testi 1 y 2, y una selfie): propuesta en foto, el video dentro del arco de la marca. Espera el sí de Jose.
- Dos entrevistas de la mentoría (Camino del Guía): no llevan cierre ni fecha del retiro; falta que Jose diga cuál cierre va.
- Los dos cierres del retiro dicen la fecha distinto («26 o 27» y «26 & 27»): lo define Jose.

## Sigue, en este orden

1. **Intro del episodio 2, voces:** «decido» (segundo 41) no termina. Revisar con espectrograma el final de TODAS las frases del
   intro, la entrada y el paso a la cocina; no fiarse de los tiempos de Whisper.
2. **Intro del episodio 2, color:** bajar un poco el amarillo a todas las tomas (sin dejarlas pálidas) y quitar el rojo de la cara
   en el segundo 23. Un ajuste fijo por persona, no uno medido plano por plano. Mostrar primero una foto.
3. Con el intro aprobado: mismo color en el episodio y los reels del podcast, y copia liviana.
4. **Base gráfica de Hofman:** la calidad de diagramación es común; el concepto visual (formas, texturas, símbolos) es de cada marca.
   Mostrar en imagen quieta antes de animar; pedir a Jose 3 a 5 referencias.

## Hoja de ruta (en orden)

1. ~~Reel de testimonio~~: aprobado.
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
   - **Wan 2.2 GGUF con ComfyUI: FUNCIONA (18 dic 2026).** `python -m hofman.broll.comfy "texto" salida.mp4`.
     ComfyUI en `~/.cache/hofman/comfyui`; generador Q8_0 (5,4 GB), lector umt5 Q5_K_M, revelado por pedazos.
     Clip de 2 s a 480x832 con 20 pasos: 13 min 25 s (~32 s por paso). Calidad buena, sin manchas.
     **Jose lo descartó por lento** (5 s ≈ media hora no sirve para Hofman). B-roll principal = Coverr.
     Prueba acelerada (19 dic, `--turbo`, LoRA Turbo de 4 pasos sin CFG): clip de 5 s en 10 min 38 s
     (4 pasos = 4,3 min; cargar y revelar = ~6 min) y no siguió el texto. **Generación local ABANDONADA.**
5. **Aprendizaje de estilos de referentes:** analizar un video de referencia (ritmo de cortes,
   movimiento de cámara, color, textos y sonido) y guardarlo como perfil en `estilos/`.
6. **Biblioteca profesional de motion graphics en Remotion**, que se amplía recreando animaciones
   de referentes; cada componente con su vista previa.
7. **Módulo de podcast** (sincronizar cámaras, hablantes) y **mapa de calor de momentos**
   (dónde están los mejores momentos para reels).
   **HECHO v1 (19 dic 2026):** `python -m hofman podcast cam1 cam2 --nombres A,B [--render]`.
   Sincroniza por audio, sabe quién habla mirando la boca de cada persona en su cámara, arma
   planos sin cortes nerviosos (cambio ≥ 1,2 s de habla, plano ≥ 2,5 s) y dibuja el mapa de calor
   con 8 candidatos de reel en frases completas. Probado con el bloque IMG_1529 + IMG_6505 (14 min).
   **Color y reacciones (20 dic 2026):** iguala las cámaras por las zonas neutras (`podcast/igualar.py`),
   aplica `looks/podcast.toml` y sale en 10 bits. En monólogos largos mete planos de 2,4 s de quien
   escucha, donde más gesticula (activo por defecto; `--sin-reacciones` lo apaga, `--look ninguno` quita el color).
   Falta: igualar cámaras en Log/HLG, plano general (Osmo) si existe, sacar el reel vertical de un
   momento elegido, y afinar el puntaje (todavía sube algo de charla de producción).

## Hecho en la noche del 20 al 21 dic 2026
- Episodio 2 completo armado desde la carpeta, con tráiler, entrada y paso a la cocina en Remotion.
- Auditoría de podcast y reels: más de 25 fallas corregidas.
- Biblioteca de tomas buscable, la canción entra por su mejor parte, mejor toma, .srt, capítulos.
- Animaciones que caen en la palabra (9 tipos) y reels del podcast ya subtitulados. Falta estrenarlas con foto, celular y gráfico en un video real.
- Conocido y sin resolver: videos a 25 cuadros pueden verse con un leve tirón al pasar a 24; grabadora de sonido externa
  todavía no se usa; dos cámaras iguales en una misma carpeta con relojes muy distintos se toman como una.
  `luts/generados/` pesa cerca de 900 MB, casi todo viejo: borrar solo si Jose dice que sí.

## Hecho el 17 dic 2026
- Google Sans en Coloreando Corazones; música a -20 dBFS con entrada suave y compresión suave.
- Zooms anclados a la cara: A cúspide y B impacto (`zooms.txt`); «respira» apagado (se vio movido).
- Cortes orgánicos y control antes de entregar (`hofman/reels/control.py`).
- Sin desenfoque de fondo ni efectos de sonido por defecto.
- Títulos detrás de la persona (`detras.txt`, `hofman/reels/detras.py`).

## Podcast desde una carpeta (20 dic 2026)
- Modelo construido y ensayado con 3 cámaras simuladas y con 90 s de un bloque real de 33 min.
- Falta: revisar a ojo el reel vertical de prueba; estrenar con el episodio 2 cuando estén los videos de iPhone.
- El ensayo con Aleja usaba enlaces temporales: tras reiniciar el Mac hay que volver a leer la carpeta.
- LUT oficial de DJI en `luts/oficiales/` para color exacto (por ahora se recupera midiendo la imagen).
