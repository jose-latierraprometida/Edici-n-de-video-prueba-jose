"""Proyectos: cada marca o cliente vive en proyectos/<nombre>/ con su marca.toml y sus looks."""
from dataclasses import dataclass, field
from pathlib import Path
import tomllib

RAIZ = Path(__file__).resolve().parent.parent
PROYECTOS = RAIZ / "proyectos"
LOOKS_GLOBALES = RAIZ / "looks"


@dataclass
class Proyecto:
    nombre: str | None = None
    carpeta: Path | None = None
    marca: dict = field(default_factory=dict)

    @property
    def look_por_defecto(self) -> str:
        return self.marca.get("look", "natural")

    def carpetas_looks(self) -> list[Path]:
        propias = [self.carpeta / "looks"] if self.carpeta else []
        return propias + [LOOKS_GLOBALES]

    def buscar_look(self, nombre: str) -> Path | None:
        for c in self.carpetas_looks():
            p = c / f"{nombre}.toml"
            if p.exists():
                return p
        return None

    def looks(self) -> dict[str, Path]:
        todos = {}
        for c in reversed(self.carpetas_looks()):  # los del proyecto pisan a los globales
            todos.update({p.stem: p for p in sorted(c.glob("*.toml"))})
        return todos

    def salidas(self) -> Path:
        return Path("salidas") / (self.nombre or "general")


def disponibles() -> list[str]:
    return sorted(p.name for p in PROYECTOS.iterdir() if p.is_dir() and not p.name.startswith("_"))


def cargar(nombre: str | None) -> Proyecto:
    if not nombre:
        return Proyecto()
    carpeta = PROYECTOS / nombre
    if not carpeta.is_dir():
        raise SystemExit(f"No existe el proyecto '{nombre}'. Disponibles: {', '.join(disponibles()) or 'ninguno'}. "
                         f"Para crear uno: copia proyectos/_plantilla a proyectos/{nombre}")
    marca = carpeta / "marca.toml"
    datos = tomllib.loads(marca.read_text(encoding="utf-8")) if marca.exists() else {}
    return Proyecto(nombre, carpeta, datos)
