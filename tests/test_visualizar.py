"""Subgrafo del patrón de oferentes vinculados ("Ver conexiones"), sobre el grafo sintético de las alertas."""

from collections import Counter

import pytest

from grafo import alertas, visualizar
from tests.test_alertas import CONFIG, CONTACTOS, cargar_alertas


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    import relate

    from grafo import esquema

    con = relate.connect(str(tmp_path_factory.mktemp("visual") / "g"))
    esquema.crear(con)
    cargar_alertas(con)
    yield con
    con.close()


def _etiquetas(vg):
    return Counter(n.properties["label"] for n in vg.nodes)


def _rels(vg):
    caption = {n.id: n.caption for n in vg.nodes}
    return sorted((caption[r.source], r.caption, caption[r.target]) for r in vg.relationships)


def test_par_con_contacto_procesos_entidades_y_contrato_ganado(db):
    vg = visualizar.subgrafo_oferentes(db, ["P2", "P1"], ["X1", "X1b"])
    assert _etiquetas(vg) == {"Supplier": 2, "Contact": 1, "Agency": 2, "Tender": 2, "Contract": 1}
    assert _rels(vg) == sorted([
        ("Proveedor P1", "HAS_CONTACT", "email: a***@uno.co"),
        ("Proveedor P2", "HAS_CONTACT", "email: a***@uno.co"),
        ("Entidad E1", "PUBLISHED", "Proceso X1\n2025-03-01"),
        ("Entidad E2", "PUBLISHED", "Proceso X1b\n2025-04-01"),
        ("Proveedor P1", "BID_ON", "Proceso X1\n2025-03-01"),
        ("Proveedor P2", "BID_ON", "Proceso X1\n2025-03-01"),
        ("Proveedor P1", "BID_ON", "Proceso X1b\n2025-04-01"),
        ("Proveedor P2", "APPLIED_TO", "Proceso X1b\n2025-04-01"),
        ("Proceso X1\n2025-03-01", "RESULTED_IN", "Contract\nCOP 0"),
        ("Contract\nCOP 0", "AWARDED_TO", "Proveedor P1"),
    ])
    assert len({r.id for r in vg.relationships}) == len(vg.relationships)


def test_solo_los_procesos_pedidos_y_los_contratos_del_par(db):
    vg = visualizar.subgrafo_oferentes(db, ["P1", "P2"], ["X1b"])
    assert _etiquetas(vg) == {"Supplier": 2, "Contact": 1, "Agency": 1, "Tender": 1}
    vg = visualizar.subgrafo_oferentes(db, ["P3", "P4"], ["X2"])  # lo ganó un tercero (P9): sin contrato
    assert _etiquetas(vg) == {"Supplier": 2, "Contact": 2, "Agency": 1, "Tender": 1}


def test_representante_y_gestor(db):
    vg = visualizar.subgrafo_oferentes(db, ["P15", "P16"], ["X9"])
    assert _etiquetas(vg)["LegalRepresentative"] == 1
    assert ("Representative\nAna Pérez", "REPRESENTS", "Proveedor P16") in _rels(vg)
    vg = visualizar.subgrafo_oferentes(db, ["P5", "P6"], ["X3"])  # contacto de gestor: no se dibuja
    assert "Contact" not in _etiquetas(vg)


def test_desde_la_ficha_y_sin_secretos_en_el_html(db):
    fichas = alertas.oferentes_vinculados(db, config=CONFIG)["fichas"]
    textos = [visualizar.html(visualizar.SUBGRAFOS["oferentes_vinculados"](db, f), "400px") for f in fichas]
    assert all("<html" in t.lower() for t in textos)
    todo = "".join(textos)
    for secreto in [f'"{k[0]}"' for k in CONTACTOS] + ['"hash-r1"', "embedding", "objeto_busqueda", "gestor"]:
        assert secreto not in todo
    assert "a***@uno.co" in todo and "Ana P" in todo


def test_vinculados_en_entidad_con_entidades_y_contratos(db):
    vg = visualizar.subgrafo_vinculados(db, ["V2", "V1"], ["CV1", "CV2", "CV4"])
    assert _etiquetas(vg) == {"Supplier": 2, "Contact": 2, "Agency": 2, "Contract": 3}
    assert ("Entidad E1", "AWARDED", "Contract\nCOP 100") in _rels(vg)
    assert ("Contract\nCOP 400", "AWARDED_TO", "Proveedor V2") in _rels(vg)
    ficha = alertas.vinculados_entidad(db, config=CONFIG)["fichas"][0]
    texto = visualizar.html(visualizar.SUBGRAFOS["vinculados_entidad"](db, ficha), "400px")
    assert "v***@uno.co" in texto and '"kv1"' not in texto and "embedding" not in texto


def test_iconos_por_etiqueta_y_por_tipo_de_contacto(db):
    import xml.etree.ElementTree as ET

    from grafo.configuracion import cargar as cargar_configuracion

    for svg in visualizar.CARPETA_ICONOS.glob("*.svg"):
        ET.parse(svg)  # SVG bien formado
    tipos = set(cargar_configuracion()["senales"]["fuerza"]) - {"representative"}
    assert all(visualizar.icono(e) for e in visualizar.ETIQUETAS)
    assert len({visualizar.icono("Contact", t) for t in tipos} | {visualizar.icono("Contact")}) == len(tipos) + 1
    vg = visualizar.subgrafo_oferentes(db, ["P3", "P4"], ["X2"])
    assert all(n.icon and n.icon.startswith("data:image/svg+xml") for n in vg.nodes)
    correo = next(n for n in vg.nodes if n.properties.get("contact_type") == "email")
    assert correo.icon == visualizar.icono("Contact", "email")
