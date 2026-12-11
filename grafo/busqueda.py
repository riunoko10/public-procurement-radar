"""Búsqueda de contratos por el objeto, con recorrido hasta entidad y proveedor.

Uso:
    uv run python -m grafo.busqueda "mantenimiento de vías"          # híbrida (sin clave: solo texto)
    uv run python -m grafo.busqueda "texto" --solo-vector            # solo vectorial (requiere OPENAI_API_KEY)
    uv run python -m grafo.busqueda --contrato CO1.PCCNTR.123456     # parecidos a un contrato (sin clave)

Cada búsqueda es una sola consulta Cypher: SEARCH sobre los índices y MATCH del camino
Entidad -> Contrato -> Proveedor. Sintaxis de https://relatedb.ai/docs/reference/cypher/search.md
y https://relatedb.ai/docs/guides/cypher/full-text-and-hybrid-search.md
"""

import argparse
from pathlib import Path

import relate

from grafo import embeddings
from grafo.esquema import INDICE_TEXTO, INDICE_VECTORIAL
from grafo.lector import ruta_por_defecto
from ingesta.normalizar import consulta_texto_completo

# Filtros permitidos dentro del SEARCH: solo propiedades declaradas en el WITH [...] del índice.
FILTROS = {"anio": "c.year = $anio", "entidad_nit": "c.entity_id = $entidad_nit"}


def _consulta(filtros: dict) -> str:
    donde = " AND ".join(FILTROS[k] for k in filtros)
    return (
        "MATCH (c:Contract) "
        f"SEARCH c IN (VECTOR INDEX {INDICE_VECTORIAL} FOR $v {'WHERE ' + donde + ' ' if donde else ''}LIMIT $k) "
        "SCORE AS score "
        "MATCH (e:Agency)-[:AWARDED]->(c)-[:AWARDED_TO]->(p:Supplier) "
        "RETURN c.id AS contrato, round(score, 4) AS score, c.description AS objeto, c.value AS valor, "
        "toString(c.signed_on) AS fecha_firma, e.name AS entidad, e.agency_id AS entidad_nit, "
        "p.name AS proveedor, p.document_id AS proveedor_documento, c.secop_url AS url_secop "
        "ORDER BY score DESC, contrato"
    )


def similares_por_vector(db, vector, k: int = 10, anio: int | None = None, entidad_nit: str | None = None) -> list[dict]:
    filtros = {n: v for n, v in (("anio", anio), ("entidad_nit", entidad_nit)) if v is not None}
    return db.execute(_consulta(filtros), {"v": vector, "k": k, **filtros}).data()


def similares_por_texto(db, texto: str, k: int = 10, cliente=None, **filtros) -> list[dict]:
    """Contratos cuyo objeto se parece al texto. Necesita OPENAI_API_KEY para vectorizar el texto."""
    vectores, _ = embeddings.codificar([texto], cliente=cliente)
    if texto not in vectores:
        raise RuntimeError("Para buscar por texto libre hace falta OPENAI_API_KEY (entorno o .env). "
                           "Sin clave se puede buscar parecidos a un contrato existente.")
    return similares_por_vector(db, vectores[texto], k, **filtros)


RRF_CONSTANTE = 60  # la de la guía de Relate: cada lista aporta 1 / (60 + posición)


def _rama(fuente: str, filtros: dict) -> str:
    """Una lista ordenada (vectorial o de texto) numerada por posición, para fusionar por RRF."""
    if fuente == "vector":
        donde = " AND ".join(FILTROS[k] for k in filtros)
        buscar = (f"SEARCH c IN (VECTOR INDEX {INDICE_VECTORIAL} FOR $v "
                  f"{'WHERE ' + donde + ' ' if donde else ''}LIMIT $n) SCORE AS score")
    else:  # el texto completo no admite WHERE dentro del SEARCH: se filtra después
        donde = " AND ".join(FILTROS[k] for k in filtros)
        buscar = (f"SEARCH c IN (FULLTEXT INDEX {INDICE_TEXTO} FOR $q LIMIT $n_texto) SCORE AS score "
                  f"WITH c, score {'WHERE ' + donde + ' ' if donde else ''}ORDER BY score DESC, c.id LIMIT $n")
    return (f"MATCH (c:Contract) {buscar} "
            "WITH c ORDER BY score DESC, c.id WITH collect(c) AS cs "
            "UNWIND range(0, size(cs) - 1) AS i "
            f"RETURN cs[i] AS c, '{fuente}' AS lista, i + 1 AS rango")


def buscar(db, texto: str, k: int = 10, anio: int | None = None, entidad_nit: str | None = None,
           vector=None, cliente=None, candidatos: int = 50) -> tuple[list[dict], str]:
    """Búsqueda híbrida: índice vectorial (significado) + texto completo (palabras), fusionados por RRF.

    Una sola consulta Cypher que además recorre Entidad -> Contrato -> Proveedor. Sin
    OPENAI_API_KEY usa solo el texto completo. Devuelve (filas, modo).
    """
    filtros = {n: v for n, v in (("anio", anio), ("entidad_nit", entidad_nit)) if v is not None}
    if vector is None:
        vectores, _ = embeddings.codificar([texto], cliente=cliente)
        vector = vectores.get(texto)
    q = consulta_texto_completo(texto)
    ramas = (["vector"] if vector is not None else []) + (["texto"] if q else [])
    if not ramas:
        return [], "sin consulta"
    cypher = (
        "CALL () { " + " UNION ALL ".join(_rama(r, filtros) for r in ramas) + " } "
        f"WITH c, sum(1.0 / ({RRF_CONSTANTE} + rango)) AS rrf, "
        "min(CASE lista WHEN 'vector' THEN rango END) AS rango_vector, "
        "min(CASE lista WHEN 'texto' THEN rango END) AS rango_texto "
        "ORDER BY rrf DESC, c.id LIMIT $k "
        "MATCH (e:Agency)-[:AWARDED]->(c)-[:AWARDED_TO]->(p:Supplier) "
        "RETURN c.id AS contrato, round(rrf, 5) AS score, rango_vector, rango_texto, c.description AS objeto, "
        "c.value AS valor, toString(c.signed_on) AS fecha_firma, e.name AS entidad, e.agency_id AS entidad_nit, "
        "p.name AS proveedor, p.document_id AS proveedor_documento, c.secop_url AS url_secop "
        "ORDER BY score DESC, contrato"
    )
    # Con filtro, el texto completo pide más candidatos porque filtra después de buscar.
    params = {"v": vector, "q": q, "k": k, "n": candidatos,
              "n_texto": candidatos * (10 if filtros else 1), **filtros}
    modo = "híbrida" if len(ramas) == 2 else ("solo texto (sin OPENAI_API_KEY)" if ramas == ["texto"] else "solo vectorial")
    return db.execute(cypher, params).data(), modo


def similares_a(db, contrato_id: str, k: int = 10, **filtros) -> list[dict]:
    """Contratos parecidos a uno del grafo, usando su vector guardado: no necesita clave."""
    fila = db.execute("MATCH (c:Contract {id: $id}) RETURN c.embedding AS v", {"id": contrato_id}).fetch(1)
    if not fila or fila[0]["v"] is None:
        raise LookupError(f"El contrato {contrato_id} no existe o no tiene vector.")
    filas = similares_por_vector(db, fila[0]["v"], k + 1, **filtros)
    return [f for f in filas if f["contrato"] != contrato_id][:k]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("texto", nargs="?")
    ap.add_argument("--contrato", help="id de un contrato del grafo")
    ap.add_argument("-k", type=int, default=10)
    ap.add_argument("--anio", type=int)
    ap.add_argument("--solo-vector", action="store_true", help="sin fusión con el texto completo")
    ap.add_argument("--grafo", type=Path, default=ruta_por_defecto())
    a = ap.parse_args()
    if not a.texto and not a.contrato:
        ap.error("indica un texto o --contrato")
    db = relate.connect(str(a.grafo), read_only=True)
    modo = "parecidos a un contrato" if a.contrato else "solo vectorial"
    try:
        if a.contrato:
            filas = similares_a(db, a.contrato, a.k, anio=a.anio)
        elif a.solo_vector:
            filas = similares_por_texto(db, a.texto, a.k, anio=a.anio)
        else:
            filas, modo = buscar(db, a.texto, a.k, anio=a.anio)
    finally:
        db.close()
    print(f"Búsqueda {modo}: {len(filas)} resultados\n")
    for i, f in enumerate(filas, 1):
        rangos = (f"  (posición vectorial {f['rango_vector'] or '-'}, texto {f['rango_texto'] or '-'})"
                  if "rango_vector" in f else "")
        print(f"{i:2}. [{f['score']:.4f}] {f['contrato']}  {f['fecha_firma']}  ${f['valor']:,.0f}{rangos}")
        print(f"    {f['objeto'][:150]}")
        print(f"    {f['entidad']}  ->  {f['proveedor']}")


if __name__ == "__main__":
    main()
