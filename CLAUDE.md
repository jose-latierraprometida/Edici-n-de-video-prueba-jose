# Hofman

Editor de video personal de Jose, operado desde Claude Code en su Mac (MacBook Pro M3 Pro, 18 GB). Todo en español.

## Principios
- **Modular por proyecto:** nada atado a una marca. Marca, looks y ajustes de cada cliente viven en `proyectos/<nombre>/`.
- Herramientas locales y gratuitas: ffmpeg, Python + numpy. Más adelante: mlx-whisper, MediaPipe, Remotion.
- Antes de exportar algo largo, mostrar una vista previa y esperar el visto bueno.

## Estructura
- `hofman/color/` transferencias (Apple Log, Rec.709), looks y LUT `.cube`; `proceso.py` aplica con ffmpeg.
- `hofman/audio/revisar.py` revisión técnica de pistas de micrófono.
- `hofman/reels/` transcripción (mlx-whisper en Mac, faster-whisper en otros), mapa de energía, motor de cortes y render.
- `hofman/podcast/` (en progreso) sincronización de cámaras y detección de hablantes.
- `hofman/proyecto.py` carga de proyectos. `looks/` looks globales.
- CLI: `python -m hofman --help`.

## Grabación habitual
- Podcast: 2 iPhone 17 Pro (Blackmagic Camera) + Osmo Action 4 general; DJI Mic Mini en estéreo al iPhone 1.
- 4K, 30 fps, 1/60, balance de blancos fijo en Kelvin. HEVC. LOG opcional (Apple Log / D-Log M).

## Pruebas
`pytest -q` (genera clips sintéticos en Apple Log con ffmpeg).
