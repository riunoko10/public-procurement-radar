"""Herramienta de búsqueda vectorial del agente y lector del grafo, sobre el grafo sintético (sin API)."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from agente import herramientas
from grafo import embeddings
from grafo.lector import LectorGrafo
from tests.test_busqueda import eje


@pytest.fixture
def buscar(lector):
    return herramientas.crear_herramientas(lector)[0]


def test_parecidos_a_un_contrato_con_el_camino(buscar):
    filas = buscar.invoke({"contrato_id": "C1", "k": 2})
    assert [f["contrato"] for f in filas] == ["C2", "C3"]  # no se devuelve a sí mismo
    assert filas[0]["score"] > filas[1]["score"]
    assert (filas[0]["entidad"], filas[0]["proveedor"]) == ("Entidad E1", "Proveedor P2")
    assert set(filas[0]) == {"contrato", "score", "objeto", "valor", "fecha_firma", "entidad",
                             "entidad_nit", "proveedor", "proveedor_documento", "url_secop"}


def test_consulta_de_texto_usa_su_propia_cache(buscar, monkeypatch):
    rutas = []

    def codificar_falso(textos, cliente=None, ruta_cache=None):
        rutas.append(ruta_cache)
        return {textos[0]: eje(0)}, None

    monkeypatch.setattr(embeddings, "codificar", codificar_falso)
    filas = buscar.invoke({"consulta": "mantenimiento de vías", "k": 3})
    assert [f["contrato"] for f in filas] == ["C1", "C2", "C3"]
    assert rutas == [herramientas.RUTA_CACHE_CONSULTAS]


def test_filtro_por_entidad(buscar):
    filas = buscar.invoke({"contrato_id": "C1", "k": 5, "entidad_nit": "E2"})
    assert {f["entidad_nit"] for f in filas} == {"E2"}


def test_k_acotado_al_maximo_de_la_configuracion(lector, monkeypatch):
    monkeypatch.setattr(herramientas, "cargar_configuracion", lambda: {"agente": {"max_resultados": 2, "max_filas_cypher": 5}})
    buscar = herramientas.crear_herramientas(lector)[0]
    assert len(buscar.invoke({"contrato_id": "C1", "k": 100})) == 2
    assert len(buscar.invoke({"contrato_id": "C1", "k": 0})) == 1


def test_errores_como_texto(buscar):
    assert "OPENAI_API_KEY" in buscar.invoke({"consulta": "vías"})
    assert "no existe o no tiene vector" in buscar.invoke({"contrato_id": "C5"})
    assert "exactamente uno" in buscar.invoke({})
    assert "exactamente uno" in buscar.invoke({"consulta": "vías", "contrato_id": "C1"})


def test_lector_atiende_varios_hilos_con_una_sola_conexion(lector):
    contar = lambda db: db.execute("MATCH (c:Contract) RETURN count(c) AS n").data()[0]["n"]  # noqa: E731
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _: lector.ejecutar(contar), range(8))) == [6] * 8
    assert lector.aperturas == 1


def test_lector_sin_grafo_indica_el_archivo_del_repositorio(tmp_path):
    with pytest.raises(FileNotFoundError, match="radar.rl"):
        LectorGrafo(tmp_path / "no-existe")


@pytest.fixture
def oferentes(lector_alertas):
    return next(t for t in herramientas.crear_herramientas(lector_alertas) if t.name == "buscar_oferentes_vinculados")


def test_oferentes_vinculados_devuelve_fichas(oferentes):
    r = oferentes.invoke({})
    assert r["senal"] == "oferentes_vinculados" and r["total"] == 4
    assert [f["prioridad"] for f in r["fichas"]] == ["alta", "media", "media", "baja"]
    assert len(oferentes.invoke({"k": 1})["fichas"]) == 1


def test_oferentes_vinculados_filtros_y_vacio(oferentes):
    assert [p["nit"] for p in oferentes.invoke({"nit": "P16"})["fichas"][0]["proveedores"]] == ["P15", "P16"]
    assert oferentes.invoke({"entidad_nit": "E2"})["total"] == 3
    assert "No se encontraron" in oferentes.invoke({"nit": "P5"})


def test_oferentes_vinculados_por_nombre(oferentes):
    r = oferentes.invoke({"entidad": "entidad e2"})
    assert r["total"] == 3 and r["filtros"] == {"entidades": ["Entidad E2"]}
    # "proveedor p1" coincide con P1 y P10 a P16: pares P1-P2 y P15-P16 (los demás no son señal).
    r = oferentes.invoke({"proveedor": "Proveedor P1"})
    assert [[p["nit"] for p in f["proveedores"]] for f in r["fichas"]] == [["P1", "P2"], ["P15", "P16"]]
    assert "No encontré ninguna entidad" in oferentes.invoke({"entidad": "Girardot"})
    assert "filtro por proveedores: Proveedor P5" in oferentes.invoke({"proveedor": "proveedor p5"})
    assert oferentes.invoke({"entidad": "Girardot", "entidad_nit": "E2"})["total"] == 3  # el NIT manda


def test_busqueda_por_nombre_de_entidad(buscar):
    filas = buscar.invoke({"contrato_id": "C1", "k": 5, "entidad": "e2"})
    assert {f["entidad_nit"] for f in filas} == {"E2"}
    # "entidad" coincide con E1 y E2 (todas): una búsqueda por entidad, unidas por score, da lo mismo
    # que buscar sin filtro.
    filas = buscar.invoke({"contrato_id": "C1", "k": 3, "entidad": "entidad"})
    assert filas == buscar.invoke({"contrato_id": "C1", "k": 3})
    assert "No encontré ninguna entidad" in buscar.invoke({"contrato_id": "C1", "entidad": "Girardot"})


@pytest.fixture
def vinculados(lector_alertas):
    return next(t for t in herramientas.crear_herramientas(lector_alertas) if t.name == "buscar_vinculados_entidad")


def test_vinculados_entidad_filtros_por_nombre_y_vacio(vinculados):
    r = vinculados.invoke({})
    assert r["senal"] == "vinculados_entidad" and r["total"] == 2
    r = vinculados.invoke({"entidad": "entidad e1"})
    assert r["total"] == 1 and r["filtros"] == {"entidades": ["Entidad E1"]}
    assert "No se encontraron proveedores vinculados con contratos en la misma entidad" in vinculados.invoke({"nit": "V3"})


def test_antecedentes_sancion_por_nombre_y_vacio(lector_alertas):
    antecedentes = next(t for t in herramientas.crear_herramientas(lector_alertas)
                        if t.name == "buscar_antecedentes_sancion")
    r = antecedentes.invoke({})
    assert r["senal"] == "antecedente_sancion" and r["total"] == 2
    assert [f["proveedor"]["nit"] for f in antecedentes.invoke({"entidad": "Entidad E2"})["fichas"]] == ["S1"]
    assert "No se encontraron proveedores con antecedente" in antecedentes.invoke({"nit": "S3"})


def test_concentracion_y_fraccionamiento_por_nombre(lector_alertas):
    h = {t.name: t for t in herramientas.crear_herramientas(lector_alertas)}
    r = h["buscar_concentracion"].invoke({"entidad": "Entidad E3"})
    assert r["total"] == 1 and r["umbral"] == 40 and r["filtros"] == {"entidades": ["Entidad E3"]}
    assert "No se encontraron proveedores que concentren" in h["buscar_concentracion"].invoke({"entidad_nit": "E4"})
    assert h["buscar_fraccionamiento"].invoke({"proveedor": "Proveedor F1"})["total"] == 1
    assert "No se encontraron grupos" in h["buscar_fraccionamiento"].invoke({"nit": "F2"})


def test_consultar_grafo_lee_rechaza_y_sanea(lector_alertas):
    consultar = next(t for t in herramientas.crear_herramientas(lector_alertas) if t.name == "consultar_grafo")
    r = consultar.invoke({"cypher": "MATCH (e:Agency) RETURN e.agency_id AS nit ORDER BY nit LIMIT 2;"})
    assert r == {"columnas": ["nit"], "filas": [{"nit": "E1"}, {"nit": "E2"}], "truncado": False}
    assert "Solo se permiten consultas de lectura" in consultar.invoke({"cypher": "CREATE (n:Agency) RETURN n LIMIT 1"})
    assert "etiqueta desconocida" in consultar.invoke({"cypher": "MATCH (x:Empresa) RETURN x LIMIT 1"})
    assert "Agrega LIMIT" in consultar.invoke({"cypher": "MATCH (x:Agency) RETURN x"})
    filas = consultar.invoke({"cypher": "MATCH (c:Contract {id: 'CF1a'}) RETURN c LIMIT 1"})["filas"]
    assert "embedding" not in filas[0]["c"]
