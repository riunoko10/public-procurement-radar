"""Cypher de solo lectura del agente: validación, corte de filas y saneado (grafo sintético de las alertas)."""

import pytest

from grafo import consulta
from tests.test_alertas import cargar_alertas

HASH = "0123456789abcdef0123456789abcdef"  # forma de ingesta/privacidad.py::hash_valor


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    import relate

    from grafo import esquema

    con = relate.connect(str(tmp_path_factory.mktemp("consulta") / "g"))
    esquema.crear(con)
    cargar_alertas(con)  # incluye contratos con vector (fraccionamiento)
    con.execute("MATCH (x:Supplier {document_id: 'V1'}) MERGE (k:Contact {id: $h}) "
                "SET k.contact_type = 'email', k.value_masked = 'q***@x.co', k.is_intermediary = false "
                "MERGE (x)-[:HAS_CONTACT]->(k)", {"h": HASH})
    con.execute("MERGE (f:Official {document_id: $h}) SET f.document_masked = '79***12', f.name = 'Ana'",
                {"h": "f" * 32})
    yield con
    con.close()


def test_lectura_con_columnas_y_filas(db):
    r = consulta.ejecutar_seguro(db, "MATCH (e:Agency) RETURN e.agency_id AS nit, e.name AS nombre ORDER BY nit LIMIT 2")
    assert r == {"columnas": ["nit", "nombre"], "truncado": False,
                 "filas": [{"nit": "E1", "nombre": "Entidad E1"}, {"nit": "E2", "nombre": "Entidad E2"}]}


def test_corte_de_filas(db):
    r = consulta.ejecutar_seguro(db, "MATCH (p:Supplier) RETURN p.name AS n LIMIT 100", max_filas=3)
    assert len(r["filas"]) == 3 and r["truncado"] is True


@pytest.mark.parametrize("cypher, mensaje", [
    ("CREATE (n:Supplier {name: 'x'}) RETURN n LIMIT 1", "Solo se permiten consultas de lectura"),
    ("MATCH (p:Supplier) WITH p LIMIT 1 DETACH DELETE p", "Solo se permiten consultas de lectura"),
    ("MATCH (p:Supplier) SET p.name = 'x' RETURN p LIMIT 1", "Solo se permiten consultas de lectura"),
    ("MATCH (p:Provedor) RETURN p LIMIT 1", "etiqueta desconocida"),
    ("MATCH (p:Supplier)-[:OFRETO]->(x) RETURN x LIMIT 1", "tipo de relación desconocida"),
    ("MATCH (p:Supplier) RETURN p.nombr LIMIT 1", "propiedad desconocida"),
    ("MATCH (p RETURN p LIMIT 1", "no es válida"),
    ("MATCH (p:Supplier) RETURN p", "Agrega LIMIT"),
])
def test_rechazos_con_mensaje_para_el_modelo(db, cypher, mensaje):
    with pytest.raises(consulta.ConsultaRechazada, match=mensaje):
        consulta.ejecutar_seguro(db, cypher)
    assert db.execute("MATCH (p:Supplier {name: 'x'}) RETURN count(p) AS n").data()[0]["n"] == 0


def test_nodos_sin_vectores_ni_hashes(db):
    r = consulta.ejecutar_seguro(db, "MATCH (c:Contract {id: 'CF1a'})-[a:AWARDED_TO]->(p:Supplier) "
                                     "RETURN c, a, c.embedding AS v LIMIT 1")
    fila = r["filas"][0]
    assert fila["c"]["labels"] == ["Contract"] and fila["c"]["id"] == "CF1a"
    assert "embedding" not in fila["c"] and fila["v"] == "[vector omitted]"
    assert fila["a"]["type"] == "AWARDED_TO"


def test_contacto_funcionario_y_hash_proyectado(db):
    r = consulta.ejecutar_seguro(db, "MATCH (k:Contact {value_masked: 'q***@x.co'}) RETURN k, k.id AS id LIMIT 1")
    assert r["filas"][0] == {"k": {"labels": ["Contact"], "contact_type": "email", "value_masked": "q***@x.co",
                                   "is_intermediary": False}, "id": consulta.OCULTO}
    r = consulta.ejecutar_seguro(db, "MATCH (f:Official) RETURN f, f.document_id AS doc, "
                                     "{d: f.document_id} AS m LIMIT 1")
    fila = r["filas"][0]
    assert fila["f"] == {"labels": ["Official"], "document_masked": "79***12", "name": "Ana"}
    assert fila["doc"] == consulta.OCULTO and fila["m"] == {"d": consulta.OCULTO}
    texto = repr(consulta.ejecutar_seguro(db, "MATCH (n) RETURN n LIMIT 500", max_filas=500))
    assert HASH not in texto and "f" * 32 not in texto and "embedding" not in texto


def test_caminos_y_fechas(db):
    r = consulta.ejecutar_seguro(db, "MATCH ruta = (e:Agency)-[:AWARDED]->(c:Contract {id: 'CS1a'}) "
                                     "RETURN ruta, c.signed_on AS f LIMIT 1")
    fila = r["filas"][0]
    assert [n["labels"] for n in fila["ruta"]["nodes"]] == [["Agency"], ["Contract"]]
    assert fila["f"] == "2025-03-01"
