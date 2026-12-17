# Instalar Hofman en tu Mac

Abre la app **Terminal** (Cmd + Espacio, escribe «Terminal») y pega cada bloque, uno por uno.
Espera a que cada uno termine antes de pegar el siguiente.

## 1. Homebrew (si ya lo tienes, sáltalo)
Pide la contraseña del Mac. Al final puede mostrar dos líneas que empiezan con `echo` o `eval`: cópialas y pégalas también.
```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

## 2. ffmpeg, Node, Python y Git
```bash
brew install ffmpeg node python@3.12 git
```

## 3. Descargar Hofman
```bash
git clone https://github.com/jose-latierraprometida/Edici-n-de-video-prueba-jose.git ~/Hofman
```

## 4. Instalar las librerías (unos minutos)
```bash
cd ~/Hofman && python3.12 -m venv .venv && source .venv/bin/activate && pip install -e ".[mac,cine,dev]"
```

## 5. Comprobar
```bash
cd ~/Hofman && source .venv/bin/activate && python -m hofman --help && pytest -q
```
Debe terminar con algo como «NN passed».

## 6. Abrir Claude Code en Hofman
En la app de Claude del Mac: **Code** → elige la carpeta **Hofman** de tu usuario.
Desde ahí pides las ediciones igual que siempre, con tus videos locales.

## Después
- **Actualizar Hofman** (cuando haya cambios nuevos):
  ```bash
  cd ~/Hofman && git pull && source .venv/bin/activate && pip install -e ".[mac,cine,dev]"
  ```
- **Fuentes con licencia** (p. ej. Stinger): cópialas a `proyectos/<marca>/fuentes/`. Nunca se suben a GitHub.
- La primera vez Hofman descarga solo los modelos (Whisper, segmentación y profundidad).
