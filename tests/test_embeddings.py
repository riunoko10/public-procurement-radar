"""Embeddings con un cliente de OpenAI simulado: qué se envía, lotes, caché y ausencia de clave."""

import os
from types import SimpleNamespace

import numpy as np
import pytest

from grafo import embeddings


class ClienteFalso:
    """Imita client.embeddings.create(input=[...], model=...) y registra lo que recibe."""

    def __init__(self):
        self.recibidos: list[list[str]] = []
        self.embeddings = self

    def create(self, input, model):  # noqa: A002
        assert model == embeddings.MODELO
        self.recibidos.append(list(input))
        datos = []
        for i, texto in enumerate(input):
            v = [0.0] * embeddings.DIM_MODELO  # la API devuelve el vector completo
            v[sum(texto.encode()) % embeddings.DIM] = 1.0
            datos.append(SimpleNamespace(index=i, embedding=v))
        return SimpleNamespace(data=datos, usage=SimpleNamespace(total_tokens=3 * len(input)))


def test_deduplica_usa_cache_y_parte_en_lotes(monkeypatch):
    monkeypatch.setattr(embeddings, "LOTE", 2)
    cliente = ClienteFalso()
    textos = ["vías", "aseo", "vías", "", "   ", "software"]
    vectores, uso = embeddings.codificar(textos, cliente=cliente)
    assert set(vectores) == {"vías", "aseo", "software"}  # sin vacíos ni repetidos
    assert all(len(v) == embeddings.DIM for v in vectores.values())
    assert [len(lote) for lote in cliente.recibidos] == [2, 1]
    assert (uso.textos, uso.llamadas, uso.tokens, uso.en_cache) == (3, 2, 9, 0)

    _, uso2 = embeddings.codificar(textos, cliente=cliente)  # segunda vez: todo sale de la caché
    assert uso2.llamadas == 0 and uso2.en_cache == 3
    assert len(cliente.recibidos) == 2


def test_reducir_toma_los_primeros_valores_y_renormaliza():
    completo = np.arange(1, embeddings.DIM_MODELO + 1, dtype=np.float32)
    corto = embeddings.reducir(completo)
    assert corto.shape == (embeddings.DIM,)
    assert abs(float(np.linalg.norm(corto)) - 1) < 1e-3  # redondeo a float16
    np.testing.assert_allclose(corto * np.linalg.norm(completo[: embeddings.DIM]), completo[: embeddings.DIM], rtol=1e-3)
    assert not embeddings.reducir(np.zeros(embeddings.DIM_MODELO)).any()  # vector nulo: sin dividir por cero


def test_reducir_redondea_a_float16_sin_cambiar_el_coseno():
    rng = np.random.default_rng(0)
    a, b = rng.normal(size=(2, embeddings.DIM_MODELO)).astype(np.float32)
    ca, cb = embeddings.reducir(a), embeddings.reducir(b)
    np.testing.assert_array_equal(ca, ca.astype(np.float16).astype(np.float32))  # exacto en float16
    exacto = a[: embeddings.DIM] @ b[: embeddings.DIM] / np.linalg.norm(a[: embeddings.DIM]) / np.linalg.norm(b[: embeddings.DIM])
    assert abs(float(ca @ cb) - float(exacto)) < 1e-3


def test_cache_guarda_el_vector_completo(tmp_path):
    ruta = tmp_path / "c.npz"
    embeddings.codificar(["vías"], cliente=ClienteFalso(), ruta_cache=ruta)
    with np.load(ruta) as z:
        assert z["vectores"].shape == (1, embeddings.DIM_MODELO)


def test_sin_clave_no_falla_y_no_inventa_vectores():
    vectores, uso = embeddings.codificar(["mantenimiento de vías"])
    assert vectores == {} and uso.sin_vector == 1 and uso.llamadas == 0


def test_clave_desde_env_sin_imprimirla(monkeypatch, tmp_path, capsys):
    ruta = tmp_path / ".env"
    ruta.write_text('OTRA=1\nOPENAI_API_KEY="sk-prueba-123"\n', encoding="utf-8")
    monkeypatch.setattr(embeddings, "RUTA_ENV", ruta)
    assert embeddings.clave_api() == "sk-prueba-123"
    assert "sk-prueba" not in capsys.readouterr().out


@pytest.mark.skipif(os.environ.get("RADAR_PRUEBA_VIVA") != "1", reason="prueba con la API real: RADAR_PRUEBA_VIVA=1")
def test_api_real_devuelve_vectores_reducidos(monkeypatch, tmp_path):
    from pathlib import Path

    monkeypatch.setattr(embeddings, "RUTA_ENV", Path(".env"))
    vectores, uso = embeddings.codificar(["mantenimiento de vías"], ruta_cache=tmp_path / "c.npz")
    v = vectores["mantenimiento de vías"]
    assert len(v) == embeddings.DIM and uso.llamadas == 1
    assert abs(float(np.linalg.norm(v)) - 1) < 1e-3  # redondeo a float16
