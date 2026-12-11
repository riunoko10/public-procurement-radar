"""Catálogo de skills del agente: una por tipo de pregunta, cada una ligada a una herramienta.

Cada skill es una carpeta en `agente/skills/<nombre>/` con dos archivos:

- `SKILL.md`: para el agente. Encabezado YAML (formato Agent Skills que lee
  `deepagents.middleware.skills`) con `name`, `description` y `metadata.include_tools`, que nombra
  la herramienta de la skill. El cuerpo dice cuándo usarla y cómo resumir sus resultados.
- `vista.toml`: para la interfaz. Tipo de vista (`tabla`, `ficha`, ...), columnas, etiquetas,
  formatos, colores y frases. Lo visual sale de aquí y de los datos, nunca del modelo.

`SkillsMiddleware` solo le muestra al modelo la herramienta de una skill después de que lee su
`SKILL.md`, así que el agente siempre conoce las reglas del tipo de pregunta antes de consultar.
Las skills se siembran en el sistema de archivos virtual del agente (`StateBackend`), igual que la
memoria; nada se escribe en disco.
"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent / "skills"
RUTA_VIRTUAL = "/skills/"  # fuente de skills dentro del sistema de archivos del agente
TIPOS_VISTA = {"tabla", "ficha", "linea_tiempo", "barras"}  # los que sabe pintar streamlit/vistas.py
_ENCABEZADO = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_NOMBRE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


@dataclass(frozen=True)
class Skill:
    nombre: str
    descripcion: str
    herramienta: str
    texto: str  # SKILL.md completo, tal como se siembra
    vista: dict = field(hash=False)

    @property
    def ruta_virtual(self) -> str:
        return f"{RUTA_VIRTUAL}{self.nombre}/SKILL.md"


def leer(carpeta: Path) -> Skill:
    """Lee y valida una skill. Lanza ValueError con el problema concreto."""
    texto = (carpeta / "SKILL.md").read_text(encoding="utf-8")
    m = _ENCABEZADO.match(texto)
    if not m:
        raise ValueError(f"{carpeta.name}: SKILL.md sin encabezado YAML")
    meta = yaml.safe_load(m.group(1)) or {}
    nombre = str(meta.get("name", ""))
    if nombre != carpeta.name or not _NOMBRE.match(nombre):
        raise ValueError(f"{carpeta.name}: 'name' debe ser igual a la carpeta (minúsculas y guiones)")
    if not str(meta.get("description", "")).strip():
        raise ValueError(f"{nombre}: falta 'description'")
    herramientas = str((meta.get("metadata") or {}).get("include_tools", "")).split()
    if len(herramientas) != 1:
        raise ValueError(f"{nombre}: metadata.include_tools debe nombrar exactamente una herramienta")
    with (carpeta / "vista.toml").open("rb") as f:
        vista = tomllib.load(f)
    if vista.get("tipo") not in TIPOS_VISTA:
        raise ValueError(f"{nombre}: vista.toml con tipo desconocido {vista.get('tipo')!r}")
    return Skill(nombre, str(meta["description"]).strip(), herramientas[0], texto, vista)


def cargar(raiz: Path = RAIZ) -> dict[str, Skill]:
    """Todas las skills, por nombre de herramienta. Una herramienta no puede tener dos skills."""
    por_herramienta: dict[str, Skill] = {}
    for carpeta in sorted(p for p in raiz.iterdir() if (p / "SKILL.md").exists()):
        skill = leer(carpeta)
        if skill.herramienta in por_herramienta:
            raise ValueError(f"La herramienta {skill.herramienta} tiene dos skills: "
                             f"{por_herramienta[skill.herramienta].nombre} y {skill.nombre}")
        por_herramienta[skill.herramienta] = skill
    return por_herramienta
