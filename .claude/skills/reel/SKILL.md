---
name: reel
description: "Editar un reel con Hofman: transcribir, quitar silencios, muletillas, tartamudeos, tomas repetidas y frases al camarógrafo, revisar el plan y exportar con color. Úsala cuando Jose pida editar, cortar o limpiar un video corto o un reel."
---

# Editar un reel con Hofman

1. **Proyecto:** confirma la marca (`hofman proyectos`).
2. **Cortes:** `hofman --proyecto P reel cortes VIDEO`. Si hay nombres o marcas difíciles, pásalos con `--contexto "A solaz, ..."`. Si Jose usa palmadas para marcar errores, añade `--palmada`. Con dos micrófonos, `--canal 0` o `--canal 1` según quién habla. Otro idioma: `--idioma en` (o `auto`). Si repitió una frase, Hofman escoge la mejor toma y dice por qué; para otra: `reel decidir VIDEO --id toma-… --toma N`.
3. **Revisa tú el plan** (`salidas/P/VIDEO/plan.json`) antes de mostrarlo:
   - Lee el texto que queda como si fuera el guion final: ¿se entiende?, ¿falta algo?, ¿sobra un intento fallido?
   - En «Para revisar» hay frases parecidas: decide cuál es la mejor toma (normalmente la última, la más fluida y completa) y edita `tramos` en el JSON.
   - Si Whisper escribió mal una palabra, corrígela solo en el texto, sin mover los tiempos.
4. **Muéstrale a Jose** el texto final y la lista de lo quitado, en pocas líneas.
5. **Borrador:** `hofman --proyecto P reel render VIDEO --vertical --borrador` (vertical 9:16, rápido). Saca un fotograma por tramo y revisa que la cara quede bien encuadrada; pídele a Jose que lo vea.
   - `--punch 1.2` para zooms más marcados entre cortes; `--punch 1` sin zoom.
   - Sin `--vertical`, conserva el formato original.
   - **Subtítulos:** añade `--subtitulos`. Grupos de 2 a 3 palabras con la palabra activa resaltada, con el estilo de `[subtitulos]` en `proyectos/P/marca.toml`. Antes, revisa en la transcripción que las palabras estén bien escritas (nombres propios, marcas) y corrige `transcripcion.json` si hace falta. Los grupos quedan en `subtitulos.json`.
   - **Estilos generales:** `estilos/*.toml` (old-money, basico…) se reutilizan entre marcas; una marca elige uno con `estilo = "..."` en `[subtitulos]` y ajusta lo que quiera debajo. Para probar uno sin tocar la marca: `--estilo old-money`. Para crear un estilo nuevo, copia uno y cambia fuentes (de Google Fonts, uso comercial libre) y colores.
   - **Acentos:** cada marca tiene una tipografía normal y otra de acento (`[tipografia] acento` en marca.toml; A solaz: Stinger). Propón a Jose 1 a 3 frases de énfasis por reel (la idea central, un remate, una cifra) y, con su visto bueno, escríbelas en `acentos.txt` de la carpeta del reel, una por línea, tal como se dicen. Salen solas en pantalla, más grandes y con la fuente de acento. Si la fuente no está en Google Fonts, el archivo va en `proyectos/P/fuentes/` (no se sube a GitHub).
   - **Acentos hechos en Canva** (`acento_origen = "canva"` en marca.toml; A solaz lo usa porque Stinger está licenciada por Canva): por cada frase de acento, en orden, crea con el conector de Canva un diseño Instagram Story (1080x1920), con un único texto centrado: la frase tal cual, en la fuente de acento (A solaz: Stinger Wide, negrita, color `acento_color`, tamaño ~110, en una línea si cabe), sin fondo ni otros elementos. Exporta en PNG con `transparent_background` y guárdalo como `<carpeta del reel>/acentos/1.png`, `2.png`… Si falta alguno, el render dice cuál. Exportar con fondo transparente requiere Canva Pro. Pon a los diseños el título «Hofman acento – <reel> – n» para encontrarlos.
6. **Final:** con su visto bueno, `hofman --proyecto P reel render VIDEO --vertical --subtitulos`.

## Conversaciones largas (podcast, entrevistas)
Usa `reel cortes VIDEO --largo --dos-mics` (dos micrófonos en estéreo). Con `--largo`, un «corte» solo se aplica
solo si la confianza es alta; los dudosos quedan en **PARA REVISAR** sin borrar nada.

Para cada elemento de la lista:
1. Lee «Antes», «Se quitaría» y «Después» como lo haría un editor: ¿lo dicho después del «corte» reemplaza a lo que se quitaría?
   ¿La sugerencia empieza en el lugar correcto o alguna «Otra opción» es mejor?
2. Muéstraselo a Jose en pocas líneas: minuto, qué se quitaría y tu recomendación.
3. Aplica lo que decida: `hofman reel decidir VIDEO --id ID --aceptar` · `--rechazar` · `--desde SEGUNDO`.
Las decisiones quedan en `decisiones.json` y se respetan al recalcular.

## Cómo marca Jose sus errores al grabar
- Dice **«corte»**: se descarta el intento en curso (hasta la última pausa larga).
- Dice **«desde el principio»**: se descarta todo lo anterior.
- Frases al camarógrafo («espera», «¿quedó?», «otra vez», «me equivoqué»…): se quitan solas.
- Palmada (con `--palmada`): descarta el intento anterior.
- **«Marca»** antes de un intento dudoso: si luego dice «corte», se borra exactamente desde «marca». Solo cuenta como orden si va sola, entre pausas; en una frase normal («mi marca») se queda.
- Para saber desde dónde borrar, Hofman combina: «marca», repetición literal, mismo contenido dicho con otras palabras, turno de quien habla (dos micrófonos) y la última pausa.
