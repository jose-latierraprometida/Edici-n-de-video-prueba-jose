# Reporte de la noche — 17 dic 2026

Jose, esto es lo que hice mientras dormías. Todo quedó guardado y subido a GitHub (rama `main`); las
66 pruebas pasan. No subí videos, fuentes ni claves; no borré nada; no publiqué nada.

## Para ver primero

| Qué | Dónde |
|---|---|
| Reel completo de Diana (59,8 s con la tarjeta final) | `salidas/coloreando-corazones/IMG_3900/IMG_3900_reel_completo_v2_hofman.mp4` |
| Solo el momento «Coloreando / Corazones» detrás de Diana | `salidas/coloreando-corazones/IMG_3900/prueba_titulo_detras_v3_hofman.mp4` |
| Prueba de 15 s (la de ayer) | `salidas/coloreando-corazones/IMG_3900/IMG_3900_prueba15s_hofman.mp4` |
| Vistas previas de motion graphics | `salidas/mg/MG-*.mp4` |
| B-roll generado en el Mac (prueba, calidad todavía mala) | `salidas/broll/wan21_prueba_niebla_320.mp4` |

## 0. Título «Coloreando / Corazones» detrás de Diana — hecho

- Cuando dice «Coloreando Corazones», aparece arriba, grande (92 % del ancho), en dos renglones, y
  Diana queda **delante**: su cabeza tapa un poco el borde de abajo de «Corazones», pero las dos palabras
  se leen completas.
- El color lo elige Hofman entre los colores de la marca, el de más contraste con el cielo real del
  plano: salió el negro de la marca (#141414). El marfil no se leía sobre ese cielo nublado.
- Entra con un fundido de 0,3 s y se va con el corte a «La verdad…».
- Esas dos palabras ya no salen en los subtítulos (el título ya las dice).
- Primera versión: quedaba un halo claro alrededor del pelo. Lo corregí con un borde de máscara más firme (v3).
- Se pide con un archivo `detras.txt` en la carpeta del reel: `Coloreando / Corazones` (la «/» separa renglones).

## 1. PENDIENTES.md — hecho

Quedó con tu hoja de ruta en orden (1 al 7) y lo ya hecho al final.

## 2. Render completo de Diana — hecho

**Tiempos (Mac M3 Pro):**

| Paso | Tiempo |
|---|---|
| Títulos detrás (máscara de Diana solo en ese plano) | 1,1 s (la máscara ya estaba calculada; la primera vez tarda ~15 s) |
| Subtítulos (Remotion) | 45,4 s |
| Tarjeta final (Remotion) | 5,4 s |
| Video (ffmpeg: cortes, color, zooms, título, subtítulos y tarjeta) | 162,6 s |
| Música | 7,0 s |
| **Total** | **222 s = 3 min 42 s** |

- **8,0 fps** de salida; **3,7 veces** la duración del video (59,8 s).
- **Memoria máxima: 1,9 GB** (el proceso más grande).
- **Contra la nube (12 min 52 s, ~4 fps): 3,5 veces más rápido y el doble de fps.**
- Las caras ya estaban detectadas de antes (`caras.json`); en un video nuevo suma ese paso.

**Los 4 cortes que caen en la voz** (Diana habla de corrido, sin pausa entre las palabras). En todos elegí
cortar justo en el borde de la palabra completa, que es lo más natural: la frase termina entera y la
palabra que sigue no alcanza a asomarse.
1. 89,5 s: termina en «…de soltar muchas **cosas**» (sin el «porque» que sigue).
2. 105,6 s: termina en «…muy **agradecida**» (sin el «con» que sigue).
3. 121,8 s: empieza en «**es** un sueño…» (sin el «porque» de antes).
4. 155,8 s: termina en «**gracias**» (sin el «igual, gracias» del camarógrafo).

**Revisé por dentro:** el audio arranca con voz en 0,1 s; el título aparece; la tarjeta final se ve bien
(ver punto 3); color Rec.709 correcto.

## 3. Acabado de la entrega

- **Una sola codificación: hecho.** La tarjeta final ahora va en el mismo paso del video. Además el
  código viejo de la tarjeta tenía un error (repetía una etiqueta del filtro) que hizo fallar el primer
  render de esta noche; el camino nuevo no lo usa.
- **«BIO» sola en una línea: hecho.** La acción se parte por «·»: «RESERVA TU CUPO» y «LINK EN LA BIO»
  quedan cada una entera en su renglón, y los renglones largos se reparten parejos.
- **Apple Log 2: bloqueado, no lo inventé.** Apple todavía no publica la fórmula ni los colores de
  Apple Log 2 (solo aparece el nombre en su documentación; los foros dicen que el documento técnico
  llega después). Implementarlo sin esa fuente sería inventar. **Opciones para ti:**
  a) esperamos el documento de Apple; b) grabas una carta de color en Apple Log 2 y en Apple Log y
  calibro con eso; c) mientras tanto grabas en Apple Log (el 1, que Hofman ya soporta).

## 4. B-roll

- **Coverr: listo para tu clave.** `python -m hofman broll buscar "niebla en montañas" --vertical` y
  `python -m hofman broll bajar <id> -o clip.mp4`. La clave va en `~/.config/hofman/claves.toml`
  (fuera del repo):

  ```toml
  [coverr]
  api_key = "TU_CLAVE"
  ```

  Ojo: con la clave gratis (Demo), Coverr pide un enlace «Videos by Coverr» en algún lugar de la app
  (no en cada video) y permite 50 consultas por hora. Hay una contradicción en su documentación sobre
  cómo sacar la clave (una página dice «Perfil → API», otra dice escribir a team@coverr.co).
- **B-roll generado en el Mac (Wan): funciona de punta a punta, pero la calidad todavía no sirve.**
  - Bajé Wan 2.2 TI2V-5B (34 GB) y las piezas de Wan 2.1 1.3B (6 GB), los dos con licencia Apache 2.0
    (uso libre), en `~/.cache/huggingface` (fuera del repo). Corren en un entorno aparte,
    `~/.cache/hofman/wan-venv`, para no tocar el de Hofman.
  - **Wan 2.2 5B no cabe en 18 GB:** 2-2,5 min por paso, 14 GB de memoria de intercambio, y tras 49 min
    se quedó sin memoria al pasar el resultado a video. No probé la versión GGUF (necesita ComfyUI u
    otra herramienta aparte; queda pendiente).
  - **Wan 2.1 1.3B sí corre:** 2 s de video (33 cuadros, 320x576) en ~4,6 min de generación + 2,6 min
    para pasarlo a video en la CPU. A 480x832 se atascó por falta de memoria.
  - Encontré y arreglé 3 errores de memoria: el codificador de texto (11 GB) no se liberaba nunca; el
    paso final ahora corre en otro proceso; y los resultados intermedios se guardan, así que si algo
    falla no se pierde la generación.
  - **Resultado:** `salidas/broll/wan21_prueba_niebla_320.mp4`. Se ven las montañas y la niebla, pero
    con verdes quemados y manchas. Posibles causas (sin confirmar): resolución por debajo de la del
    entrenamiento (480x832), pocos pasos (20), usar el codificador de texto del 2.2 con el modelo 2.1, o
    el soporte de la GPU del Mac (MPS) en este tipo de modelos.
  - **Mi opinión:** con 18 GB, generar B-roll de buena calidad en el Mac va a ser lento (minutos por
    segundo de video) y frágil. Coverr (stock real) es el camino rápido; lo generado sirve para tomas
    que no existan en stock.

## 5. Estilos de referentes y motion graphics — empezados

- **`python -m hofman estilo analizar <video> --nombre <referente>`** mide ritmo de cortes (también
  los «jump cuts»), movimiento de cámara, color (luz, contraste, saturación, temperatura y paleta),
  texto en pantalla (aproximado) y sonido (volumen, rango y tempo). Guarda el perfil en `estilos/referentes/`.
- Lo probé con el reel de Diana: 9 cortes/min, plano mediano 5,9 s, zoom el 7 % del tiempo, −14 LUFS.
  Encontró los 7 cortes reales.
- **No tenía un video de un referente tuyo**: lo probé con «destacada 5.mp4» de Descargas (resultó ser
  casi una imagen fija). **Necesito que me pases 1-3 reels de referentes** para hacer los primeros perfiles de verdad.
- **Motion graphics (Remotion, `remotion/src/mg/`):** RevelarTitulo (las palabras suben desde una
  ranura), Subrayado (la línea se dibuja debajo), TercioInferior (nombre y rol con barra) y Contador
  (número que cuenta, ej. «+20 proyectos»). Vistas previas en `salidas/mg/`, ya con Google Sans.

## Lo que necesita tu decisión

1. Revisar el reel completo y la prueba del título (¿tamaño, color negro, cuánto lo tapa la cabeza?).
2. Apple Log 2: opción a, b o c (punto 3).
3. Clave de Coverr cuando quieras.
4. 1-3 reels de referentes para los perfiles de estilo.
5. B-roll generado: ¿sigo intentando mejorar Wan en el Mac (GGUF/ComfyUI, más pasos, 480x832 con
   menos cuadros), o lo dejamos en pausa y usamos Coverr?
6. ¿Qué frases del testimonio de Diana que quedaron fuera quieres meter? (ver lista del chat:
   «el mejor regalo que como seres humanos…», «todas las familias deberían…», «a veces tenemos miedos…»,
   «no se lo pueden perder»).

## Lo que falló esta noche (y cómo quedó)

- El primer render completo falló en la tarjeta final (código viejo de dos codificaciones con una
  etiqueta repetida). Arreglado con la codificación única; el segundo render salió bien.
- El ajuste fino de los bordes del guion había vuelto a correr el inicio a antes de la voz (143,51 s).
  Lo detecté al probar el título y lo arreglé: el reel vuelve a empezar en «sanación».
- El detector de cortes del analizador de estilos no veía los jump cuts; lo cambié (ahora encuentra los 7).
- Wan: ver sección 4.

## Commits de esta noche (rama main)

Títulos detrás de la persona · PENDIENTES nuevo · tarjeta final en el mismo paso, «BIO», tiempos por paso
y B-roll · estilos de referentes · detector de cortes y movimiento · motion graphics (2) · Wan liviano.
