---
name: color
description: Colorear videos con Hofman (Apple Log, D-Log M o normal) y revisar el audio de una grabación. Úsala cuando Jose pida colorear, aplicar un look o LUT, comparar looks, exportar un LUT, o revisar si los micrófonos quedaron bien.
---

# Color y revisión técnica con Hofman

1. **Identifica el proyecto** (marca). Si no lo dice, pregunta o lista con `hofman proyectos`.
2. **Revisa el archivo:** `hofman info VIDEO`. Fíjate en bits, fps, primarios y transferencia. Si es HDR, avisa: hay que desactivar HDR en la cámara.
3. **Vista previa:** `hofman --proyecto P color vista VIDEO`. Abre la PNG con Read y descríbela: exposición, piel, balance de blancos. Muéstrasela a Jose.
4. **Ajusta** con `--exposicion`, `--temperatura`, `--tinte` o `--look`, y repite la vista. Para comparar estilos: `color looks`.
5. **Cuando Jose apruebe**, exporta con `color render` usando los mismos parámetros.
6. Si un ajuste le gusta para siempre, guárdalo como look en `proyectos/P/looks/`.

## Audio
`hofman audio VIDEO` y traduce el diagnóstico en acciones concretas (modo estéreo en DJI Mimo, subir o bajar ganancia).

## Varias cámaras
Usa el mismo look en todas y corrige cada una con `--exposicion` y `--temperatura` hasta que coincidan en la vista previa.
