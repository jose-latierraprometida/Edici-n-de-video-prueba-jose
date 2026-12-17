# Hofman

Editor de video personal que se maneja hablando con **Claude Code** en tu Mac. Pensado para reels y podcasts, con varios proyectos o marcas.

## Qué hace hoy

- **Color:** convierte Apple Log (iPhone) a imagen normal y aplica un look cinematográfico. También funciona con video normal (Rec.709) y con D-Log M (Osmo) usando el LUT oficial de DJI.
- **Vista previa:** fotogramas antes/después para revisar el color antes de exportar.
- **Exportar LUT `.cube`:** para usar el mismo look en DaVinci, Premiere o Final Cut.
- **Reels (cortes automáticos):** transcribe palabra por palabra y quita silencios, muletillas, tartamudeos, tomas repetidas y frases al camarógrafo. Cada corte cae en el silencio exacto entre palabras gracias al mapa de energía. Di «corte» al grabar para descartar un intento fallido.
- **Conversaciones largas:** con `--largo --dos-mics`, cada «corte» se analiza con varias pistas (turno de quien habla, contenido repetido con otras palabras, «marca») y los dudosos van a una **lista para revisar**; se deciden con `hofman reel decidir`.
- **Vertical 9:16:** sigue la cara (detector YuNet de OpenCV) y alterna zooms entre cortes para que los saltos no se noten.
- **Revisión de audio:** dice si cada micrófono quedó en su pista, si satura, el nivel y el ruido de fondo.

## Instalación en Mac

```bash
brew install ffmpeg python@3.12
```

```bash
git clone https://github.com/jose-latierraprometida/Edici-n-de-video-prueba-jose.git hofman && cd hofman
```

```bash
python3.12 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev,mac]"
brew install node   # para los subtítulos (Remotion); la primera vez Hofman instala lo demás solo
```

Después, abre Claude Code en esa carpeta y pídele lo que necesites, por ejemplo: «revisa el audio de este video» o «colorea este clip con el look de A solaz».

## Comandos

```bash
hofman proyectos
hofman --proyecto asolaz reel cortes VIDEO
hofman --proyecto asolaz reel render VIDEO --vertical --borrador
hofman --proyecto asolaz reel render VIDEO --vertical --subtitulos   # con subtítulos de la marca
hofman info VIDEO
hofman audio VIDEO
hofman --proyecto asolaz color vista VIDEO
hofman --proyecto asolaz color looks VIDEO
hofman --proyecto asolaz color render VIDEO
hofman color lut --entrada applelog --look cine-calido
```

Ajustes rápidos en `vista` y `render`: `--look`, `--exposicion 0.3`, `--temperatura -0.2`, `--tinte 0.1`, `--entrada applelog|rec709|dlogm`.

Los resultados quedan en `salidas/<proyecto>/<video>/`.

## Proyectos

Cada marca o cliente es una carpeta en `proyectos/`:

```
proyectos/asolaz/
  marca.toml      nombre, look por defecto, tipografía y colores
  looks/          looks propios (pisan a los globales con el mismo nombre)
```

Para un proyecto nuevo, copia `proyectos/_plantilla` con otro nombre. Los looks globales están en `looks/`.

## LUT oficiales

- **Apple Log:** no hace falta, Hofman usa la fórmula publicada por Apple. Si prefieres el LUT oficial, pásalo con `--lut-tecnico`.
- **D-Log M (DJI Osmo):** descarga el LUT oficial de DJI (D-Log M a Rec.709) y ponlo en `luts/oficiales/`.

## Pruebas

```bash
pytest -q
```

## Estilos de subtítulos

`estilos/` guarda estilos generales reutilizables (`old-money`, `basico`). Cada marca elige uno en su
`marca.toml` (`[subtitulos] estilo = "old-money"`) y ajusta colores o tamaños encima. Cada estilo tiene una
tipografía normal y otra de acento para las frases de énfasis (`acentos.txt` en la carpeta del reel).
