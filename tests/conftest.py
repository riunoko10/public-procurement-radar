"""Aislamiento: las pruebas nunca usan la clave real de OpenAI ni la caché de vectores del proyecto."""

import pytest
import relate

from agente import herramientas
from grafo import embeddings, esquema
from grafo.lector import LectorGrafo


@pytest.fixture(autouse=True)
def sin_openai(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENIA_LLM_MODEL", raising=False)
    monkeypatch.setattr(embeddings, "RUTA_ENV", tmp_path / "no-existe.env")
    monkeypatch.setattr(embeddings, "RUTA_CACHE", tmp_path / "cache_embeddings.npz")
    monkeypatch.setattr(herramientas, "RUTA_CACHE_CONSULTAS", tmp_path / "cache_consultas.npz")


@pytest.fixture
def lector(tmp_path_factory):
    """LectorGrafo sobre el grafo sintético de tests/test_busqueda.py (contratos con vectores conocidos)."""
    from tests.test_busqueda import CONTRATOS, cargar_contratos

    ruta = tmp_path_factory.mktemp("grafo") / "g"
    with relate.connect(str(ruta)) as db:
        esquema.crear(db)
        cargar_contratos(db, CONTRATOS)
    lec = LectorGrafo(ruta)
    yield lec
    lec.cerrar()


@pytest.fixture
def lector_alertas(tmp_path_factory):
    """LectorGrafo sobre el grafo sintético de tests/test_alertas.py (proveedores vinculados y procesos)."""
    from tests.test_alertas import cargar_alertas

    ruta = tmp_path_factory.mktemp("grafo_alertas") / "g"
    with relate.connect(str(ruta)) as db:
        esquema.crear(db)
        cargar_alertas(db)
    lec = LectorGrafo(ruta)
    yield lec
    lec.cerrar()
