"""Lectura de configuracion.toml (raíz del repositorio)."""

import tomllib
from pathlib import Path

RUTA = Path(__file__).resolve().parent.parent / "configuracion.toml"


def cargar(ruta: Path | None = None) -> dict:
    with (ruta or RUTA).open("rb") as f:
        return tomllib.load(f)
