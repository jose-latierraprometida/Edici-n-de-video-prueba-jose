---
name: reel
description: Editar un reel con Hofman: transcribir, quitar silencios, muletillas, tartamudeos, tomas repetidas y frases al camarógrafo, revisar el plan y exportar con color. Úsala cuando Jose pida editar, cortar o limpiar un video corto o un reel.
---

# Editar un reel con Hofman

1. **Proyecto:** confirma la marca (`hofman proyectos`).
2. **Cortes:** `hofman --proyecto P reel cortes VIDEO`. Si hay nombres o marcas difíciles, pásalos con `--contexto "A solaz, ..."`. Si Jose usa palmadas para marcar errores, añade `--palmada`. Con dos micrófonos, `--canal 0` o `--canal 1` según quién habla.
3. **Revisa tú el plan** (`salidas/P/VIDEO/plan.json`) antes de mostrarlo:
   - Lee el texto que queda como si fuera el guion final: ¿se entiende?, ¿falta algo?, ¿sobra un intento fallido?
   - En «Para revisar» hay frases parecidas: decide cuál es la mejor toma (normalmente la última, la más fluida y completa) y edita `tramos` en el JSON.
   - Si Whisper escribió mal una palabra, corrígela solo en el texto, sin mover los tiempos.
4. **Muéstrale a Jose** el texto final y la lista de lo quitado, en pocas líneas.
5. **Borrador:** `hofman --proyecto P reel render VIDEO --vertical --borrador` (vertical 9:16, rápido). Saca un fotograma por tramo y revisa que la cara quede bien encuadrada; pídele a Jose que lo vea.
   - `--punch 1.2` para zooms más marcados entre cortes; `--punch 1` sin zoom.
   - Sin `--vertical`, conserva el formato original.
6. **Final:** con su visto bueno, `hofman --proyecto P reel render VIDEO --vertical`.

## Cómo marca Jose sus errores al grabar
- Dice **«corte»**: se descarta el intento en curso (hasta la última pausa larga).
- Dice **«desde el principio»**: se descarta todo lo anterior.
- Frases al camarógrafo («espera», «¿quedó?», «otra vez», «me equivoqué»…): se quitan solas.
- Palmada (con `--palmada`): descarta el intento anterior.
