"""Búsqueda vectorial + recorrido sobre un grafo sintético con vectores conocidos (sin API)."""

import pytest
import relate

from grafo import busqueda, esquema
from grafo.embeddings import DIM
from ingesta.normalizar import consulta_texto_completo, texto_busqueda


def eje(i: int, mezcla: float = 0.0) -> list[float]:
    """Vector unitario en el eje i, opcionalmente inclinado hacia el eje 0."""
    v = [0.0] * DIM
    v[i] = 1.0
    v[0] += mezcla
    return v


CONTRATOS = [  # id, objeto, entidad, proveedor, año, vector
    ("C1", "mantenimiento de vías terciarias", "E1", "P1", 2024, eje(0)),
    ("C2", "mejoramiento de malla vial", "E1", "P2", 2025, eje(1, 0.9)),
    ("C3", "pavimentación de carretera", "E2", "P1", 2024, eje(2, 0.6)),
    ("C4", "suministro de papelería", "E2", "P3", 2024, eje(3)),
    ("C5", "sin vector", "E1", "P3", 2024, None),
    ("C6", "ADECUACION DE VIAS URBANAS", "E2", "P2", 2025, eje(4)),  # sin tildes: el texto la encuentra
]


def cargar_contratos(con, contratos) -> None:
    for cid, objeto, ent, prov, anio, v in contratos:
        con.execute(
            "MERGE (e:Agency {agency_id: $ent}) SET e.name = 'Entidad ' + $ent "
            "MERGE (p:Supplier {document_id: $prov}) SET p.name = 'Proveedor ' + $prov "
            "MERGE (c:Contract {id: $id}) SET c.description = $objeto, c.year = $anio, c.entity_id = $ent, "
            "c.description_search = $busqueda, c.value = 100, c.signed_on = date('2024-01-01'), c.secop_url = '' "
            "MERGE (e)-[:AWARDED]->(c) MERGE (c)-[:AWARDED_TO]->(p)",
            {"id": cid, "objeto": objeto, "ent": ent, "prov": prov, "anio": anio, "busqueda": texto_busqueda(objeto)},
        )
        if v:
            con.execute(f"MATCH (c:Contract {{id: $id}}) SET c.embedding = vector($v, {DIM}, FLOAT32)", {"id": cid, "v": v})


@pytest.fixture
def db(tmp_path):
    con = relate.connect(str(tmp_path / "g"))
    esquema.crear(con)
    cargar_contratos(con, CONTRATOS)
    yield con
    con.close()


def test_orden_por_parecido_y_camino_hasta_entidad_y_proveedor(db):
    filas = busqueda.similares_por_vector(db, eje(0), k=3)
    assert [f["contrato"] for f in filas] == ["C1", "C2", "C3"]
    assert filas[0]["score"] > filas[1]["score"] > filas[2]["score"]
    assert (filas[0]["entidad"], filas[0]["proveedor"]) == ("Entidad E1", "Proveedor P1")


def test_filtros_dentro_de_la_busqueda(db):
    assert [f["contrato"] for f in busqueda.similares_por_vector(db, eje(0), k=3, anio=2025)] == ["C2", "C6"]
    de_e2 = busqueda.similares_por_vector(db, eje(0), k=2, entidad_nit="E2")
    assert [f["contrato"] for f in de_e2] == ["C3", "C4"]


def test_similares_a_un_contrato_sin_clave(db):
    filas = busqueda.similares_a(db, "C1", k=2)
    assert [f["contrato"] for f in filas] == ["C2", "C3"]  # no se devuelve a sí mismo
    with pytest.raises(LookupError):
        busqueda.similares_a(db, "C5", k=2)


def test_normalizacion_para_texto_completo():
    assert texto_busqueda("Mantenimiento de VÍAS; placa-huella") == "mantenimiento de vias placa huella"
    assert consulta_texto_completo("Mantenimiento de las vías") == "mantenimiento vias"
    assert consulta_texto_completo('vías AND NOT "malla" campo:x') == "vias and not malla campo x"
    assert consulta_texto_completo("de la y") == ""


def test_hibrida_fusiona_y_el_texto_encuentra_sin_tildes(db):
    filas, modo = busqueda.buscar(db, "mantenimiento de vías", k=4, vector=eje(0))
    assert modo == "híbrida"
    ids = [f["contrato"] for f in filas]
    assert ids[0] == "C1"  # primero en ambas listas
    assert "C6" in ids  # "VIAS" sin tilde: solo lo trae el texto completo
    c1 = filas[0]
    assert (c1["rango_vector"], c1["rango_texto"]) == (1, 1)
    assert c1["score"] == pytest.approx(2 / 61, abs=1e-5)
    assert (c1["entidad"], c1["proveedor"]) == ("Entidad E1", "Proveedor P1")


def test_hibrida_sin_clave_usa_solo_texto(db):
    filas, modo = busqueda.buscar(db, "vías", k=5)
    assert modo.startswith("solo texto")
    assert {f["contrato"] for f in filas} == {"C1", "C6"}
    assert all(f["rango_vector"] is None for f in filas)


def test_hibrida_aplica_filtros_en_ambas_listas(db):
    filas, _ = busqueda.buscar(db, "vías malla", k=5, vector=eje(0), anio=2025)
    assert {f["contrato"] for f in filas} == {"C2", "C6"}
    filas, _ = busqueda.buscar(db, "vías", k=5, vector=eje(0), entidad_nit="E2")
    assert {f["contrato"] for f in filas} <= {"C3", "C4", "C6"} and "C6" in {f["contrato"] for f in filas}


def test_consulta_solo_con_palabras_vacias_sin_clave(db):
    assert busqueda.buscar(db, "de la", k=5) == ([], "sin consulta")


def test_texto_libre_sin_clave_explica_el_motivo(db):
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        busqueda.similares_por_texto(db, "mantenimiento de vías")
