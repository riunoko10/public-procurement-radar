"""Consultas de alerta sobre grafos sintéticos pequeños (sin API)."""

import pytest

from grafo import alertas
from grafo.configuracion import cargar as cargar_configuracion
from grafo.embeddings import DIM
from tests.test_busqueda import eje

CONFIG = cargar_configuracion()


@pytest.mark.parametrize("tipos, esperado", [
    ({"address"}, "baja"),
    ({"email"}, "media"),
    ({"phone"}, "media"),
    ({"representative"}, "media"),
    ({"email", "phone"}, "alta"),
    ({"representative", "address"}, "alta"),
])
def test_prioridad(tipos, esperado):
    assert alertas.prioridad(tipos, CONFIG) == esperado


def test_prioridad_sale_de_la_configuracion():
    config = {**CONFIG, "prioridad": {"fuerza_media": 1}}
    assert alertas.prioridad({"address"}, config) == "media"
    config = {**CONFIG, "senales": {**CONFIG["senales"], "senales_para_nivel_alto": 3}}
    assert alertas.prioridad({"email", "phone"}, config) == "media"


def test_prioridad_sin_vinculo_o_desconocido_falla():
    with pytest.raises(ValueError, match="al menos un vínculo"):
        alertas.prioridad(set(), CONFIG)
    with pytest.raises(ValueError, match="sin fuerza"):
        alertas.prioridad({"fax"}, CONFIG)


# --- Oferentes vinculados -------------------------------------------------------------------------
# Cada par de proveedores es un caso. Contactos: (id, tipo, parcial, gestor, [proveedores]).
# Procesos: (id, entidad, fecha, [(proveedor, relación)], ganador o None).

CONTACTOS = [
    ("k1", "email", "a***@uno.co", False, ["P1", "P2"]),                    # media
    ("k2", "email", "b***@dos.co", False, ["P3", "P4"]),                    # alta: correo + teléfono
    ("k3", "phone", "300***12", False, ["P3", "P4"]),
    ("k4", "email", "g***@gestor.co", True, ["P5", "P6"]),                  # gestor: no cuenta
    ("k5", "address", "CL 1 ***", False, ["P7", "P8"]),                    # baja
    ("k6", "email", "c***@tres.co", False, ["P9", "P10"]),                  # procesos distintos
    ("k7", "email", "d***@cuatro.co", False, ["P11", "P12"]),               # P11 integra a P12
]
REPRESENTANTES = [
    ("rsin", False, None, "Nombre Repetido", ["P13", "P14"]),                # sin documento: no cuenta
    ("hash-r1", True, "12***89", "Ana Pérez", ["P15", "P16"]),               # representante: media
]
PROCESOS = [
    ("X1", "E1", "2025-03-01", [("P1", "BID_ON"), ("P2", "BID_ON")], "P1"),
    ("X1b", "E2", "2025-04-01", [("P1", "BID_ON"), ("P2", "APPLIED_TO")], None),
    ("X2", "E1", "2025-03-02", [("P3", "BID_ON"), ("P4", "APPLIED_TO")], "P9"),  # ganó un tercero
    ("X3", "E1", "2025-03-03", [("P5", "BID_ON"), ("P6", "BID_ON")], None),
    ("X4", "E2", "2025-03-04", [("P7", "BID_ON"), ("P8", "BID_ON")], "P8"),
    ("X5", "E1", "2025-03-05", [("P9", "BID_ON")], None),
    ("X6", "E1", "2025-03-06", [("P10", "BID_ON")], None),
    ("X7", "E1", "2025-03-07", [("P11", "BID_ON"), ("P12", "BID_ON")], None),
    ("X8", "E1", "2025-03-08", [("P13", "BID_ON"), ("P14", "BID_ON")], None),
    ("X9", "E2", "2025-03-09", [("P15", "BID_ON"), ("P16", "BID_ON")], None),
]


# --- Vinculados en la misma entidad: proveedores V*, sin ofertas (no cambian los casos de arriba) ---
CONTACTOS_V = [
    ("kv1", "email", "v***@uno.co", False, ["V1", "V2"]),                   # alta: correo + teléfono,
    ("kv2", "phone", "310***45", False, ["V1", "V2"]),                    # en E1 y en E2
    ("kv3", "email", "w***@dos.co", False, ["V3", "V4"]),                   # entidades distintas
    ("kv4", "email", "g***@gestor2.co", True, ["V5", "V6"]),                # gestor: no cuenta
    ("kv5", "email", "z***@cons.co", False, ["V7", "V8"]),                  # V7 integra a V8
]
REPRESENTANTES_V = [("hash-rv", True, "45***01", "Luis Gómez", ["V9", "V10"])]  # media, en E2
# (id, entidad, proveedor, fecha de firma, valor)
CONTRATOS_V = [
    ("CV1", "E1", "V1", "2025-02-01", 100), ("CV2", "E1", "V2", "2025-02-10", 200),
    ("CV3", "E2", "V1", "2025-03-01", 300), ("CV4", "E2", "V2", "2025-03-05", 400),
    ("CV5", "E1", "V3", "2025-02-01", 100), ("CV6", "E2", "V4", "2025-02-01", 100),
    ("CV7", "E1", "V5", "2025-02-01", 100), ("CV8", "E1", "V6", "2025-02-01", 100),
    ("CV9", "E1", "V7", "2025-02-01", 100), ("CV10", "E1", "V8", "2025-02-01", 100),
    ("CV11", "E2", "V9", "2025-04-01", 100), ("CV12", "E2", "V10", "2025-04-02", 100),
]

# --- Antecedente de sanción: proveedores S* ---------------------------------------------------------
SANCIONES = [  # (id, proveedor, fecha de firmeza, valor)
    ("s1a", "S1", "2016-05-01", 1000), ("s1b", "S1", "2020-01-01", 2000),
    ("s2", "S2", "2025-06-01", 500),   # S2 firmó un contrato antes y otro después
    ("s3", "S3", "2025-12-01", 500),   # S3 solo firmó antes: no es señal
]
CONTRATOS_S = [
    ("CS1a", "E1", "S1", "2025-03-01", 100), ("CS1b", "E2", "S1", "2025-05-01", 300),
    ("CS2a", "E1", "S2", "2025-03-01", 100), ("CS2b", "E1", "S2", "2025-07-01", 200),
    ("CS3", "E1", "S3", "2025-03-01", 100), ("CS4", "E1", "S4", "2025-03-01", 100),  # S4: sin sanción
]

# --- Fraccionamiento: proveedores F*, vectores de tests/test_busqueda.py::eje --------------------------
# (id, entidad, proveedor, fecha, valor, objeto, vector)
CONTRATOS_F = [
    ("CF1a", "E1", "F1", "2025-02-01", 10, "Suministro de papelería", eje(1)),          # grupo de 3
    ("CF1b", "E1", "F1", "2025-02-15", 20, "Suministro de papelería II", eje(1, 0.1)),
    ("CF1c", "E1", "F1", "2025-03-01", 30, "Suministro de papelería III", eje(1, 0.05)),
    ("CF1d", "E1", "F1", "2025-06-01", 40, "Suministro de papelería IV", eje(1)),       # 92 días: fuera
    ("CF1e", "E1", "F1", "2025-02-10", 50, "Mantenimiento de vehículos", eje(2)),       # otro objeto
    ("CF2a", "E1", "F2", "2025-02-01", 10, "Aseo", eje(3)), ("CF2b", "E1", "F2", "2025-02-05", 10, "Aseo", eje(3)),
    ("CF3a", "E1", "F3", "2025-02-01", 10, "Lote 1", eje(4)),                           # lotes de un proceso
    ("CF3b", "E1", "F3", "2025-02-01", 10, "Lote 2", eje(4)), ("CF3c", "E1", "F3", "2025-02-01", 10, "Lote 3", eje(4)),
    ("CF4a", "E1", "F4", "2025-02-01", 10, "Convenio", eje(5)),                         # interadministrativos
    ("CF4b", "E1", "F4", "2025-02-02", 10, "Convenio", eje(5)), ("CF4c", "E1", "F4", "2025-02-03", 10, "Convenio", eje(5)),
]

# --- Concentración: entidades E3 (10 contratos) y E4 (3), proveedores C* ----------------------------
CONTRATOS_C = (
    [(f"CC1-{i}", "E3", "C1", "2025-05-01", 200) for i in range(3)]                        # 60 %: sale
    + [(f"CC2-{i}", "E3", "C2", "2025-05-01", v) for i, v in enumerate([100] + [50] * 6)]  # 40 %: no
    + [(f"CC3-{i}", "E4", "C3", "2025-05-01", 100) for i in range(3)]                      # E4 tiene 3
)


def _proveedores(con, nits) -> None:
    con.execute("UNWIND $ps AS p MERGE (x:Supplier {document_id: p}) SET x.name = 'Proveedor ' + p",
                {"ps": sorted(nits)})


def _contactos(con, contactos) -> None:
    for kid, tipo, parcial, gestor, ps in contactos:
        con.execute("MERGE (k:Contact {id: $id}) SET k.contact_type = $tipo, k.value_masked = $parcial, "
                    "k.is_intermediary = $gestor WITH k UNWIND $ps AS p MATCH (x:Supplier {document_id: p}) "
                    "MERGE (x)-[:HAS_CONTACT]->(k)",
                    {"id": kid, "tipo": tipo, "parcial": parcial, "gestor": gestor, "ps": ps})


def _representantes(con, representantes) -> None:
    for doc, con_doc, parcial, nombre, ps in representantes:
        con.execute("MERGE (r:LegalRepresentative {document_id: $doc}) SET r.has_document = $con_doc, "
                    "r.document_masked = $parcial, r.name = $nombre, r.is_company = false "
                    "WITH r UNWIND $ps AS p MATCH (x:Supplier {document_id: p}) MERGE (r)-[:REPRESENTS]->(x)",
                    {"doc": doc, "con_doc": con_doc, "parcial": parcial, "nombre": nombre, "ps": ps})


def _contratos(con, contratos) -> None:
    """Contratos adjudicados directamente (sin proceso): (id, entidad, proveedor, fecha, valor[, objeto, vector])."""
    for c in contratos:
        cid, ent, prov, fecha, valor = c[:5]
        objeto = c[5] if len(c) > 5 else f"Objeto del contrato {cid}"
        con.execute("MATCH (e:Agency {agency_id: $ent}), (x:Supplier {document_id: $prov}) "
                    "MERGE (c:Contract {id: $id}) SET c.signed_on = date($fecha), c.value = $valor, "
                    "c.description = $objeto, c.entity_id = $ent, c.procurement_method = 'Mínima cuantía', "
                    "c.secop_url = 'https://secop/contrato/' + $id "
                    "MERGE (e)-[:AWARDED]->(c) MERGE (c)-[:AWARDED_TO]->(x)",
                    {"id": cid, "ent": ent, "prov": prov, "fecha": fecha, "valor": valor, "objeto": objeto})
        if len(c) > 6:
            con.execute(f"MATCH (c:Contract {{id: $id}}) SET c.embedding = vector($v, {DIM}, FLOAT32)",
                        {"id": cid, "v": c[6]})


def cargar_alertas(con) -> None:
    """Grafo sintético de las alertas (también lo usan las pruebas de la herramienta y de la interfaz)."""
    _proveedores(con, {f"P{i}" for i in range(1, 17)} | {f"V{i}" for i in range(1, 11)}
                 | {f"S{i}" for i in range(1, 5)} | {f"F{i}" for i in range(1, 5)} | {"C1", "C2", "C3"})
    for e in ("E1", "E2", "E3", "E4"):
        con.execute("MERGE (e:Agency {agency_id: $e}) SET e.name = 'Entidad ' + $e", {"e": e})
    _contactos(con, CONTACTOS + CONTACTOS_V)
    _representantes(con, REPRESENTANTES + REPRESENTANTES_V)
    con.execute("MATCH (a:Supplier {document_id: 'V7'}), (b:Supplier {document_id: 'V8'}) "
                "SET b:Consortium MERGE (a)-[:MEMBER_OF]->(b)")
    _contratos(con, CONTRATOS_V + CONTRATOS_S + CONTRATOS_F + CONTRATOS_C)
    con.execute("MATCH (e:Agency {agency_id: 'E1'}) MERGE (p:Tender {id: 'XF3'}) MERGE (e)-[:PUBLISHED]->(p) "
                "WITH p MATCH (c:Contract) WHERE c.id STARTS WITH 'CF3' MERGE (p)-[:RESULTED_IN]->(c)")
    con.execute("MATCH (c:Contract) WHERE c.id STARTS WITH 'CF4' "
                "SET c.method_justification = 'Contratos o convenios Interadministrativos (con valor)'")
    for sid, prov, fecha, valor in SANCIONES:
        con.execute("MATCH (x:Supplier {document_id: $prov}) MERGE (s:Sanction {id: $id}) "
                    "SET s.date = date($fecha), s.amount = $valor, s.reason = 'Resolución ' + $id "
                    "MERGE (x)-[:HAS_SANCTION_RECORD]->(s)", {"id": sid, "prov": prov, "fecha": fecha, "valor": valor})
    con.execute("MATCH (a:Supplier {document_id: 'P11'}), (b:Supplier {document_id: 'P12'}) "
                "SET b:Consortium MERGE (a)-[:MEMBER_OF]->(b)")
    for pid, ent, fecha, oferentes, ganador in PROCESOS:
        con.execute("MATCH (e:Agency {agency_id: $ent}) MERGE (p:Tender {id: $id}) "
                    "SET p.name = 'Proceso ' + $id, p.published_on = date($fecha), "
                    "p.secop_url = 'https://secop/proceso/' + $id MERGE (e)-[:PUBLISHED]->(p)",
                    {"id": pid, "ent": ent, "fecha": fecha})
        for prov, rel in oferentes:
            con.execute(f"MATCH (x:Supplier {{document_id: $prov}}), (p:Tender {{id: $id}}) "
                        f"MERGE (x)-[:{rel}]->(p)", {"prov": prov, "id": pid})
        if ganador:
            con.execute("MATCH (e:Agency)-[:PUBLISHED]->(p:Tender {id: $id}), (g:Supplier {document_id: $g}) "
                        "MERGE (c:Contract {id: 'C-' + $id}) SET c.secop_url = 'https://secop/contrato/' + $id "
                        "MERGE (p)-[:RESULTED_IN]->(c) MERGE (e)-[:AWARDED]->(c) MERGE (c)-[:AWARDED_TO]->(g)",
                        {"id": pid, "g": ganador})


@pytest.fixture
def db(tmp_path):
    import relate

    from grafo import esquema

    con = relate.connect(str(tmp_path / "g"))
    esquema.crear(con)
    cargar_alertas(con)
    yield con
    con.close()


def _pares(resultado):
    return [tuple(p["nit"] for p in f["proveedores"]) for f in resultado["fichas"]]


def test_solo_pares_vinculados_en_el_mismo_proceso_y_por_prioridad(db):
    r = alertas.oferentes_vinculados(db, config=CONFIG)
    assert r["senal"] == "oferentes_vinculados"
    # Fuera: gestor (P5-P6), procesos distintos (P9-P10), consorcio (P11-P12), representante sin documento (P13-P14).
    assert _pares(r) == [("P3", "P4"), ("P1", "P2"), ("P15", "P16"), ("P7", "P8")]
    assert [f["prioridad"] for f in r["fichas"]] == ["alta", "media", "media", "baja"]
    assert r["total"] == 4


def test_ficha_con_vinculos_procesos_y_ganadores(db):
    fichas = {tuple(p["nit"] for p in f["proveedores"]): f for f in alertas.oferentes_vinculados(db, config=CONFIG)["fichas"]}

    f = fichas[("P1", "P2")]  # OFERTO y PROPONENTE_EN cuentan los dos
    assert f["n_procesos"] == 2
    assert [p["proceso"] for p in f["procesos"]] == ["X1b", "X1"]  # más reciente primero
    assert f["vinculos"] == [{"tipo": "email", "valor_parcial": "a***@uno.co"}]
    assert [(p["nit"], p["ganados"]) for p in f["proveedores"]] == [("P1", 1), ("P2", 0)]
    x1 = f["procesos"][1]
    assert (x1["ganador"], x1["contrato"], x1["url_secop"]) == ("Proveedor P1", "C-X1", "https://secop/contrato/X1")
    sin_contrato = f["procesos"][0]  # sin contrato: enlace al proceso
    assert (sin_contrato["ganador"], sin_contrato["url_secop"]) == (None, "https://secop/proceso/X1b")

    f = fichas[("P3", "P4")]  # el correo (más fuerte) primero; ganó un tercero
    assert [v["tipo"] for v in f["vinculos"]] == ["email", "phone"]
    assert f["procesos"][0]["ganador"] == "Proveedor P9"
    assert [p["ganados"] for p in f["proveedores"]] == [0, 0]

    f = fichas[("P15", "P16")]
    assert f["vinculos"] == [{"tipo": "representative", "nombre": "Ana Pérez", "documento_parcial": "12***89"}]


def test_filtros_por_entidad_y_por_proveedor(db):
    r = alertas.oferentes_vinculados(db, entidades=["E2"], config=CONFIG)
    assert _pares(r) == [("P1", "P2"), ("P15", "P16"), ("P7", "P8")]
    assert [p["proceso"] for p in r["fichas"][0]["procesos"]] == ["X1b"]  # solo los procesos de E2
    assert _pares(alertas.oferentes_vinculados(db, proveedores=["P16"], config=CONFIG)) == [("P15", "P16")]
    assert alertas.oferentes_vinculados(db, proveedores=["P5"], config=CONFIG)["fichas"] == []
    # Varios NIT: basta con que uno del par esté en la lista.
    assert _pares(alertas.oferentes_vinculados(db, proveedores=["P2", "P8"], config=CONFIG)) == [("P1", "P2"), ("P7", "P8")]
    assert alertas.oferentes_vinculados(db, entidades=["E1", "E2"], config=CONFIG)["total"] == 4


def test_limites_de_fichas_y_procesos(db):
    r = alertas.oferentes_vinculados(db, limite=1, max_procesos=1, config=CONFIG)
    assert r["total"] == 4 and _pares(r) == [("P3", "P4")]
    r = alertas.oferentes_vinculados(db, proveedores=["P1"], max_procesos=1, config=CONFIG)
    assert r["fichas"][0]["n_procesos"] == 2 and len(r["fichas"][0]["procesos"]) == 1


def test_no_expone_hashes_ni_ids_de_contacto(db):
    texto = repr(alertas.oferentes_vinculados(db, config=CONFIG))
    for secreto in [k[0] for k in CONTACTOS] + ["hash-r1", "rsin"]:
        assert f"'{secreto}'" not in texto


def test_con_varios_ganadores_enlaza_el_contrato_del_par(db):
    db.execute("MATCH (e:Agency)-[:PUBLISHED]->(p:Tender {id: 'X1'}), (g:Supplier {document_id: 'P9'}) "
               "MERGE (c:Contract {id: 'C-A-otro'}) SET c.secop_url = 'https://secop/contrato/otro' "
               "MERGE (p)-[:RESULTED_IN]->(c) MERGE (e)-[:AWARDED]->(c) MERGE (c)-[:AWARDED_TO]->(g)")
    x1 = alertas.oferentes_vinculados(db, proveedores=["P1"], config=CONFIG)["fichas"][0]["procesos"][1]
    assert x1["ganador"] == "Proveedor P1, Proveedor P9"
    assert (x1["contrato"], x1["url_secop"]) == ("C-X1", "https://secop/contrato/X1")


# --- Vinculados en la misma entidad ---------------------------------------------------------------

def test_vinculados_entidad_solo_pares_con_entidad_en_comun(db):
    r = alertas.vinculados_entidad(db, config=CONFIG)
    assert r["senal"] == "vinculados_entidad"
    # Fuera: entidades distintas (V3-V4), gestor (V5-V6), consorcio (V7-V8) y los P* (sin contratos en común).
    assert _pares(r) == [("V1", "V2"), ("V10", "V9")]
    assert [f["prioridad"] for f in r["fichas"]] == ["alta", "media"]


def test_vinculados_entidad_ficha_con_entidades_y_contratos(db):
    f = alertas.vinculados_entidad(db, config=CONFIG)["fichas"][0]
    assert [v["tipo"] for v in f["vinculos"]] == ["email", "phone"]
    assert (f["entidades"], f["n_entidades"], f["n_contratos"]) == (["Entidad E1", "Entidad E2"], 2, 4)
    assert [(p["nit"], p["n_contratos"]) for p in f["proveedores"]] == [("V1", 2), ("V2", 2)]
    assert [c["contrato"] for c in f["contratos"]] == ["CV4", "CV3", "CV2", "CV1"]  # más reciente primero
    c = f["contratos"][0]
    assert (c["entidad"], c["proveedor"], c["valor"], c["fecha_firma"], c["url_secop"]) == (
        "Entidad E2", "Proveedor V2", 400, "2025-03-05", "https://secop/contrato/CV4")


def test_vinculados_entidad_filtros_y_limites(db):
    r = alertas.vinculados_entidad(db, entidades=["E1"], config=CONFIG)
    assert _pares(r) == [("V1", "V2")] and r["fichas"][0]["n_contratos"] == 2
    assert _pares(alertas.vinculados_entidad(db, proveedores=["V9"], config=CONFIG)) == [("V10", "V9")]
    assert alertas.vinculados_entidad(db, proveedores=["V3"], config=CONFIG)["fichas"] == []
    r = alertas.vinculados_entidad(db, limite=1, max_contratos=1, config=CONFIG)
    assert r["total"] == 2 and len(r["fichas"]) == 1
    assert r["fichas"][0]["n_contratos"] == 4 and len(r["fichas"][0]["contratos"]) == 1


def test_vinculados_entidad_sin_secretos(db):
    texto = repr(alertas.vinculados_entidad(db, config=CONFIG))
    for secreto in [k[0] for k in CONTACTOS_V] + ["hash-rv"]:
        assert f"'{secreto}'" not in texto


# --- Antecedente de sanción -----------------------------------------------------------------------

def test_antecedente_solo_contratos_despues_de_la_sancion(db):
    r = alertas.antecedentes_sancion(db)
    assert r["senal"] == "antecedente_sancion" and r["total"] == 2
    # S2 primero: su sanción es la más reciente. S3 (solo antes) y S4 (sin sanción) no salen.
    assert [f["proveedor"]["nit"] for f in r["fichas"]] == ["S2", "S1"]
    s2 = r["fichas"][0]
    assert [c["contrato"] for c in s2["contratos"]] == ["CS2b"]
    assert (s2["fecha_sancion"], s2["n_contratos"], s2["valor_total"], s2["anios"]) == ("2025-06-01", 1, 200, 0.1)


def test_antecedente_ficha_con_todas_las_sanciones_y_anios(db):
    s1 = alertas.antecedentes_sancion(db, proveedores=["S1"])["fichas"][0]
    assert [s["fecha"] for s in s1["sanciones"]] == ["2020-01-01", "2016-05-01"]  # sin ventana de tiempo
    assert s1["sanciones"][0] == {"fecha": "2020-01-01", "valor": 2000, "motivo": "Resolución s1b"}
    assert (s1["fecha_sancion"], s1["anios"], s1["n_contratos"]) == ("2020-01-01", 5.2, 2)
    c = s1["contratos"][0]
    assert (c["contrato"], c["entidad"], c["fecha_firma"], c["fecha_sancion"], c["anios_desde_sancion"],
            c["url_secop"]) == ("CS1b", "Entidad E2", "2025-05-01", "2020-01-01", 5.3, "https://secop/contrato/CS1b")


def test_antecedente_filtros_y_limites(db):
    r = alertas.antecedentes_sancion(db, entidades=["E2"])
    assert [f["proveedor"]["nit"] for f in r["fichas"]] == ["S1"] and r["fichas"][0]["n_contratos"] == 1
    assert alertas.antecedentes_sancion(db, proveedores=["S3", "S4"])["fichas"] == []
    r = alertas.antecedentes_sancion(db, limite=1, max_contratos=1)
    assert r["total"] == 2 and len(r["fichas"]) == 1
    r = alertas.antecedentes_sancion(db, proveedores=["S1"], max_contratos=1)
    assert r["fichas"][0]["n_contratos"] == 2 and len(r["fichas"][0]["contratos"]) == 1


# --- Fraccionamiento ------------------------------------------------------------------------------

def test_fraccionamiento_grupo_de_contratos_parecidos_y_cercanos(db):
    r = alertas.fraccionamiento(db, config=CONFIG)
    # Fuera: F2 (solo 2), F3 (lotes de un mismo proceso), F4 (interadministrativos).
    assert r["senal"] == "fraccionamiento" and r["total"] == 1
    f = r["fichas"][0]
    assert (f["entidad"]["nit"], f["proveedor"]["nit"]) == ("E1", "F1")
    # CF1d queda a 92 días y CF1e tiene otro objeto.
    assert [c["contrato"] for c in f["contratos"]] == ["CF1a", "CF1b", "CF1c"]
    assert (f["n_contratos"], f["valor_total"], f["desde"], f["hasta"], f["dias"]) == (3, 60, "2025-02-01", "2025-03-01", 28)
    assert 0.99 < f["similitud_minima"] <= 1 and f["modalidades"] == ["Mínima cuantía"]
    assert f["contratos"][0]["url_secop"] == "https://secop/contrato/CF1a"


def test_fraccionamiento_umbrales_de_la_configuracion(db):
    def con(**cambios):
        return {**CONFIG, "fraccionamiento": {**CONFIG["fraccionamiento"], **cambios}}
    assert alertas.fraccionamiento(db, config=con(min_contratos=2))["total"] == 2           # entra F2
    assert alertas.fraccionamiento(db, config=con(excluir_justificacion=[]))["total"] == 2  # entra F4
    assert [c["contrato"] for c in alertas.fraccionamiento(db, config=con(dias=100))["fichas"][0]["contratos"]] == [
        "CF1a", "CF1b", "CF1c", "CF1d"]
    # Escala de Relate: (1 + coseno) / 2; CF1a-CF1c tiene coseno 0,99875, o sea 0,99938.
    assert alertas.fraccionamiento(db, config=con(similitud_minima=0.9999))["total"] == 0


def test_fraccionamiento_filtros_y_sin_vectores_en_la_salida(db):
    assert alertas.fraccionamiento(db, entidades=["E2"], config=CONFIG)["total"] == 0
    assert alertas.fraccionamiento(db, proveedores=["F1"], config=CONFIG)["total"] == 1
    r = alertas.fraccionamiento(db, max_contratos=2, config=CONFIG)
    assert r["fichas"][0]["n_contratos"] == 3 and len(r["fichas"][0]["contratos"]) == 2
    assert "embedding" not in repr(r)


def test_grupos_por_componentes():
    pares = [{"a": "1", "b": "2"}, {"a": "2", "b": "3"}, {"a": "4", "b": "5"}]
    assert sorted(map(sorted, alertas._grupos(pares))) == [["1", "2", "3"], ["4", "5"]]


# --- Concentración --------------------------------------------------------------------------------

def test_concentracion_sobre_el_umbral_y_con_minimo_de_contratos(db):
    r = alertas.concentracion(db, config=CONFIG)
    # C2 tiene justo 40 % (no pasa de 40); C3 tiene 100 % pero E4 solo tiene 3 contratos. E1 y E2 no pasan.
    assert (r["senal"], r["total"], r["umbral"]) == ("concentracion", 1, 40)
    f = r["fichas"][0]
    assert (f["entidad"]["nit"], f["proveedor"]["nit"]) == ("E3", "C1")
    assert (f["porcentaje"], f["valor"], f["valor_entidad"], f["n_contratos"], f["n_contratos_entidad"]) == (
        60.0, 600, 1000, 3, 10)
    assert f["contratos"][0]["url_secop"].startswith("https://secop/contrato/CC1-")


def test_concentracion_umbrales_filtros_y_limites(db):
    def con(**cambios):
        return {**CONFIG, "concentracion": {**CONFIG["concentracion"], **cambios}}
    r = alertas.concentracion(db, config=con(umbral_porcentaje=30))
    assert [f["proveedor"]["nit"] for f in r["fichas"]] == ["C1", "C2"] and r["umbral"] == 30
    assert [f["proveedor"]["nit"] for f in alertas.concentracion(db, config=con(min_contratos_entidad=3))["fichas"]] == [
        "C3", "C1"]
    assert alertas.concentracion(db, entidades=["E4"], config=CONFIG)["total"] == 0
    assert alertas.concentracion(db, proveedores=["C2"], config=CONFIG)["total"] == 0
    r = alertas.concentracion(db, max_contratos=1, config=CONFIG)
    assert r["fichas"][0]["n_contratos"] == 3 and len(r["fichas"][0]["contratos"]) == 1
