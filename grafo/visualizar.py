"""Vista gráfica del grafo con neo4j-viz (vía relate.viz): esquema y un caso de ejemplo.

Uso:
    uv run python -m grafo.visualizar                                  # datos/grafo/radar, caso por defecto
    uv run python -m grafo.visualizar --proveedores 860009174 860009578
    uv run python -m grafo.visualizar --grafo <ruta> --salida <carpeta>

Escribe dos HTML independientes (se abren en el navegador, sin servidor) en datos/grafo/visual/:
  esquema.html  un nodo por etiqueta y una flecha por tipo de relación, con sus conteos
  caso.html     dos proveedores con contacto en común: contratos, entidades, ciudades,
                procesos ofertados, representantes, contactos y antecedentes de sanción

Los vectores (embedding) y la copia de búsqueda del objeto no se copian al HTML.
"""

import argparse
import math
from functools import cache
from pathlib import Path

import relate
from neo4j_viz import Node, Relationship, VisualizationGraph, icons_from_directory
from relate.viz import to_visualization_graph

from grafo import embeddings
from grafo.lector import ruta_por_defecto

ETIQUETAS = ["Agency", "Tender", "Contract", "Supplier", "LegalRepresentative", "Contact", "Sanction", "Municipality",
             "Amendment", "Official"]
COLORES = {"Agency": "#4C8EDA", "Tender": "#FFC454", "Contract": "#F79767", "Supplier": "#57C7E3",
           "LegalRepresentative": "#C990C0", "Contact": "#8DCC93", "Sanction": "#F16667", "Municipality": "#D9C8AE",
           "Amendment": "#A5ABB6", "Official": "#ECB5C9"}
OCULTAS = {"embedding", "description_search"}  # el vector pesa embeddings.DIM números por contrato
# Iconos propios (SVG de líneas negras, 24x24): uno por etiqueta y, para Contact, uno por tipo
# (email, phone, address). Van incrustados en el HTML como data URI.
CARPETA_ICONOS = Path(__file__).resolve().parent / "iconos"


@cache
def _iconos() -> dict[str, str]:
    return icons_from_directory(CARPETA_ICONOS)


def icono(etiqueta: str, tipo_contacto: str | None = None) -> str | None:
    """Data URI del icono de un nodo: el del tipo de contacto si lo hay; si no, el de su etiqueta."""
    return _iconos().get(tipo_contacto) or _iconos().get(etiqueta)


def _corto(texto, n=40) -> str:
    texto = str(texto or "")
    return texto if len(texto) <= n else texto[: n - 1] + "…"


def _titulo(etiqueta: str, p: dict) -> str:
    if etiqueta == "Contract":
        return f"{_corto(p.get('description'), 32)}\nCOP {(p.get('value') or 0):,.0f}"
    if etiqueta == "Contact":
        return f"{p.get('contact_type')}: {p.get('value_masked')}"
    if etiqueta == "Sanction":
        return f"Prior sanction record\n{p.get('date')}"
    return _corto(p.get("name") or p.get("document_id") or etiqueta)


def esquema(db) -> VisualizationGraph:
    """Meta-grafo: cada etiqueta es un nodo; cada tipo de relación, una flecha con su conteo."""
    nodos = []
    for etq in ETIQUETAS:
        n = db.execute(f"MATCH (n:{etq}) RETURN count(n) AS n").data()[0]["n"]
        props = db.execute(f"MATCH (n:{etq}) WITH n LIMIT 500 UNWIND keys(n) AS k "
                           "RETURN collect(DISTINCT k) AS ks").data()[0]["ks"]
        props = sorted(f"embedding (vector {embeddings.DIM})" if k == "embedding" else k for k in props)
        nodos.append(Node(id=etq, caption=f"{etq}\n{n:,}", size=12 + 6 * math.log10(max(n, 1)),
                          color=COLORES[etq], icon=icono(etq), caption_align="bottom",
                          properties={"nodes": n, "properties": props}))
    rels = [Relationship(source=r["a"], target=r["b"], caption=f"{r['t']} ({r['n']:,})",
                         properties={"type": r["t"], "relationships": r["n"]})
            for r in db.execute("MATCH (a)-[r]->(b) RETURN labels(a)[0] AS a, type(r) AS t, "
                                "labels(b)[0] AS b, count(*) AS n ORDER BY t").data()]
    return VisualizationGraph(nodes=nodos, relationships=rels)


CASO = """
MATCH (p:Supplier) WHERE p.document_id IN $docs
OPTIONAL MATCH r1 = (p)-[:HAS_CONTACT]->(:Contact)
OPTIONAL MATCH r2 = (p)-[:HAS_SANCTION_RECORD]->(:Sanction)
OPTIONAL MATCH r3 = (:LegalRepresentative)-[:REPRESENTS]->(p)
OPTIONAL MATCH r4 = (:Municipality)<-[:LOCATED_IN]-(:Agency)-[:AWARDED]->(:Contract)-[:AWARDED_TO]->(p)
OPTIONAL MATCH r5 = (p)-[:BID_ON]->(:Tender)
RETURN p, collect(DISTINCT r1) AS contactos, collect(DISTINCT r2) AS sanciones,
       collect(DISTINCT r3) AS representantes, collect(DISTINCT r4) AS contratos, collect(DISTINCT r5) AS ofertas
"""


def caso(db, documentos: list[str]) -> VisualizationGraph:
    vg = to_visualization_graph(db.execute(CASO, {"docs": documentos}))
    for n in vg.nodes:
        etq = n.properties["labels"][0]
        n.properties = {k: v for k, v in n.properties.items() if k not in OCULTAS}
        n.caption, n.color = _titulo(etq, n.properties), COLORES.get(etq)
        n.size = {"Supplier": 30, "Agency": 26, "Contact": 20, "Sanction": 22}.get(etq, 16)
        n.icon, n.caption_align = icono(etq, n.properties.get("contact_type")), "bottom"
    # to_visualization_graph arma el legend con la paleta de Neo4j; se rehace con COLORES
    presentes = {n.properties["labels"][0] for n in vg.nodes}
    vg.set_legend(nodes={e: COLORES[e] for e in ETIQUETAS if e in presentes})
    return vg


# --- Subgrafo del patrón de una señal (botón "Ver conexiones" de la ficha) ------------------------
# Las propiedades de cada nodo se eligen una a una (nunca hashes, Contacto.id, vectores ni
# objeto_busqueda) y los ids son elementId, no claves del grafo.

SUBGRAFO_VINCULOS = """
CALL () {
  MATCH (a:Supplier {document_id: $a})-[:HAS_CONTACT]->(k:Contact)<-[:HAS_CONTACT]-(b:Supplier {document_id: $b})
  WHERE k.is_intermediary = false
  RETURN elementId(k) AS id, 'Contact' AS etiqueta, k.contact_type AS tipo, k.value_masked AS parcial,
         null AS nombre, elementId(a) AS ia, elementId(b) AS ib
  UNION ALL
  MATCH (a:Supplier {document_id: $a})<-[:REPRESENTS]-(r:LegalRepresentative)-[:REPRESENTS]->(b:Supplier {document_id: $b})
  WHERE r.has_document = true
  RETURN elementId(r) AS id, 'LegalRepresentative' AS etiqueta, 'representative' AS tipo,
         r.document_masked AS parcial, r.name AS nombre, elementId(a) AS ia, elementId(b) AS ib
}
RETURN id, etiqueta, tipo, parcial, nombre, ia, ib ORDER BY etiqueta, tipo, id
"""

SUBGRAFO_PROCESOS = """
MATCH (x:Supplier)-[r:BID_ON|APPLIED_TO]->(p:Tender)<-[:PUBLISHED]-(e:Agency)
WHERE x.document_id IN $nits AND p.id IN $procesos
RETURN elementId(x) AS x, x.document_id AS nit, x.name AS proveedor, collect(DISTINCT type(r)) AS tipos,
       elementId(p) AS p, p.id AS proceso, p.name AS nombre, toString(p.published_on) AS fecha,
       p.secop_url AS url_proceso, elementId(e) AS e, e.agency_id AS entidad_nit, e.name AS entidad
ORDER BY proceso, nit
"""

SUBGRAFO_GANADOS = """
MATCH (p:Tender)-[:RESULTED_IN]->(c:Contract)-[:AWARDED_TO]->(x:Supplier)
WHERE p.id IN $procesos AND x.document_id IN $nits
RETURN elementId(p) AS p, elementId(c) AS c, c.id AS contrato, c.value AS valor, c.secop_url AS url_secop,
       elementId(x) AS x ORDER BY contrato
"""


SUBGRAFO_CONTRATOS = """
MATCH (e:Agency)-[:AWARDED]->(c:Contract)-[:AWARDED_TO]->(x:Supplier)
WHERE c.id IN $contratos AND x.document_id IN $nits
RETURN elementId(e) AS e, e.agency_id AS entidad_nit, e.name AS entidad, elementId(c) AS c, c.id AS contrato,
       c.value AS valor, toString(c.signed_on) AS fecha_firma, c.secop_url AS url_secop,
       elementId(x) AS x, x.document_id AS nit, x.name AS proveedor
ORDER BY contrato
"""


class _Subgrafo:
    """Nodos y relaciones sin repetir, con las propiedades elegidas una a una."""

    def __init__(self):
        self.nodos: dict[str, Node] = {}
        self.rels: dict[str, Relationship] = {}

    def nodo(self, id_, etiqueta, caption, size, **props):
        if id_ not in self.nodos:
            self.nodos[id_] = Node(id=id_, caption=caption, size=size, color=COLORES[etiqueta], caption_align="bottom",
                                   icon=icono(etiqueta, props.get("contact_type")),
                                   properties={"label": etiqueta, **{k: v for k, v in props.items() if v is not None}})

    def rel(self, origen, destino, tipo):
        id_ = f"{origen}|{tipo}|{destino}"  # varias filas repiten la misma relación (p. ej. PUBLISHED)
        if id_ not in self.rels:
            self.rels[id_] = Relationship(id=id_, source=origen, target=destino, caption=tipo, properties={"type": tipo})

    def proveedor(self, id_, nombre, nit):
        self.nodo(id_, "Supplier", _corto(nombre), 30, name=nombre, document_id=nit)

    def entidad(self, id_, nombre, nit):
        self.nodo(id_, "Agency", _corto(nombre), 24, name=nombre, agency_id=nit)

    def contrato(self, id_, contrato, valor, url_secop, **props):
        self.nodo(id_, "Contract", f"Contract\nCOP {(valor or 0):,.0f}", 18, id=contrato, value=valor,
                  secop_url=url_secop, **props)

    def vinculos(self, db, a: str, b: str) -> None:
        """Lo que une al par: contactos que no son de gestor y representantes con documento."""
        for v in db.execute(SUBGRAFO_VINCULOS, {"a": a, "b": b}).data():
            if v["etiqueta"] == "Contact":
                self.nodo(v["id"], "Contact", f"{v['tipo']}: {v['parcial']}", 22, contact_type=v["tipo"],
                          value_masked=v["parcial"])
                self.rel(v["ia"], v["id"], "HAS_CONTACT")
                self.rel(v["ib"], v["id"], "HAS_CONTACT")
            else:
                self.nodo(v["id"], "LegalRepresentative", f"Representative\n{_corto(v['nombre'], 28)}", 22,
                          name=v["nombre"], document_masked=v["parcial"])
                self.rel(v["id"], v["ia"], "REPRESENTS")
                self.rel(v["id"], v["ib"], "REPRESENTS")

    def grafo(self) -> VisualizationGraph:
        vg = VisualizationGraph(nodes=list(self.nodos.values()), relationships=list(self.rels.values()))
        presentes = {n.properties["label"] for n in vg.nodes}
        vg.set_legend(nodes={e: COLORES[e] for e in ETIQUETAS if e in presentes})
        return vg


def subgrafo_oferentes(db, nits: list[str], procesos: list[str]) -> VisualizationGraph:
    """Patrón de un par de oferentes vinculados: los dos proveedores, lo que los une (contactos que no
    son de gestor y representantes con documento), los procesos en común con su entidad y los
    contratos que ganó alguno de los dos en esos procesos."""
    a, b = sorted(nits)
    g = _Subgrafo()
    g.vinculos(db, a, b)
    for f in db.execute(SUBGRAFO_PROCESOS, {"nits": [a, b], "procesos": list(procesos)}).data():
        g.proveedor(f["x"], f["proveedor"], f["nit"])
        g.entidad(f["e"], f["entidad"], f["entidad_nit"])
        g.nodo(f["p"], "Tender", f"{_corto(f['nombre'], 28)}\n{f['fecha'] or ''}".strip(), 18, id=f["proceso"],
               name=f["nombre"], published_on=f["fecha"], secop_url=f["url_proceso"])
        g.rel(f["e"], f["p"], "PUBLISHED")
        for tipo in sorted(f["tipos"]):
            g.rel(f["x"], f["p"], tipo)
    for r in db.execute(SUBGRAFO_GANADOS, {"nits": [a, b], "procesos": list(procesos)}).data():
        g.contrato(r["c"], r["contrato"], r["valor"], r["url_secop"])
        g.rel(r["p"], r["c"], "RESULTED_IN")
        g.rel(r["c"], r["x"], "AWARDED_TO")
    return g.grafo()


def subgrafo_vinculados(db, nits: list[str], contratos: list[str]) -> VisualizationGraph:
    """Patrón de un par vinculado en la misma entidad: los dos proveedores, lo que los une, las
    entidades en común y los contratos de la ficha (Entidad -AWARDED-> Contrato -AWARDED_TO-> Proveedor)."""
    a, b = sorted(nits)
    g = _Subgrafo()
    g.vinculos(db, a, b)
    for f in db.execute(SUBGRAFO_CONTRATOS, {"nits": [a, b], "contratos": list(contratos)}).data():
        g.proveedor(f["x"], f["proveedor"], f["nit"])
        g.entidad(f["e"], f["entidad"], f["entidad_nit"])
        g.contrato(f["c"], f["contrato"], f["valor"], f["url_secop"], signed_on=f["fecha_firma"])
        g.rel(f["e"], f["c"], "AWARDED")
        g.rel(f["c"], f["x"], "AWARDED_TO")
    return g.grafo()


# Subgrafo de cada señal a partir de su ficha (clave: el campo "senal" del resultado de la alerta).
SUBGRAFOS = {
    "oferentes_vinculados": lambda db, ficha: subgrafo_oferentes(
        db, [p["nit"] for p in ficha["proveedores"]], [p["proceso"] for p in ficha["procesos"]]),
    "vinculados_entidad": lambda db, ficha: subgrafo_vinculados(
        db, [p["nit"] for p in ficha["proveedores"]], [c["contrato"] for c in ficha["contratos"]]),
}


def html(vg: VisualizationGraph, alto: str = "92vh") -> str:
    """HTML autónomo (el JS de neo4j-viz va incrustado: ~4 MB)."""
    return vg.render(layout="forcedirected", height=alto, theme="auto").data


def guardar(vg: VisualizationGraph, ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(html(vg), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grafo", type=Path, default=ruta_por_defecto())
    ap.add_argument("--proveedores", nargs="+", default=["860009174", "860009578"],
                    help="NIT de los proveedores del caso (por defecto: comparten correo, teléfono y "
                         "dirección y ofertaron juntos en 14 procesos de 2025)")
    ap.add_argument("--salida", type=Path, default=Path("datos/grafo/visual"))
    a = ap.parse_args()
    db = relate.connect(str(a.grafo), read_only=True)
    try:
        vistas = {"esquema.html": esquema(db), "caso.html": caso(db, a.proveedores)}
    finally:
        db.close()
    for nombre, vg in vistas.items():
        guardar(vg, a.salida / nombre)
        print(f"{a.salida / nombre}: {len(vg.nodes)} nodos, {len(vg.relationships)} relaciones")


if __name__ == "__main__":
    main()
