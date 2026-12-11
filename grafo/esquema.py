"""Esquema del grafo: constraints de unicidad (que además crean el índice de búsqueda por clave)
e índices de apoyo para las alertas.

Sintaxis verificada en https://relatedb.ai/docs/guides/cypher/indexes-and-constraints.md
"""

from grafo.embeddings import DIM as DIM_EMBEDDING  # 768: ver grafo/embeddings.py

# etiqueta -> propiedad clave (el documento normalizado o el hash, nunca el nombre)
# Modelo: docs/diccionario_datos.md
CLAVES = {
    "Agency": "agency_id",
    "Tender": "id",
    "Contract": "id",
    "Supplier": "document_id",
    "LegalRepresentative": "document_id",
    "Contact": "id",
    "Sanction": "id",
    "Municipality": "code",
    "Amendment": "id",
    "Official": "document_id",
}

INDICES = [
    ("contract_signed_on", "Contract", "signed_on"),
    ("contact_contact_type", "Contact", "contact_type"),
]


# Índice vectorial sobre el embedding del objeto del contrato. `year` y `entity_id` son solo
# filtros de la búsqueda (no forman parte del vector). Sintaxis propia de Relate:
# https://relatedb.ai/docs/reference/cypher/search.md
INDICE_VECTORIAL = "contract_embedding"


def sentencia_indice_vectorial() -> str:
    return (
        f"CREATE VECTOR INDEX {INDICE_VECTORIAL} IF NOT EXISTS "
        "FOR (c:Contract) ON (c.embedding) WITH [c.year, c.entity_id] "
        f"OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM_EMBEDDING}, `vector.similarity_function`: 'cosine'}}}}"
    )


# Índice de texto completo (BM25) sobre la copia normalizada del objeto, para la búsqueda híbrida.
# https://relatedb.ai/docs/guides/cypher/full-text-and-hybrid-search.md
INDICE_TEXTO = "contract_description_text"


def sentencia_indice_texto() -> str:
    return f"CREATE FULLTEXT INDEX {INDICE_TEXTO} IF NOT EXISTS FOR (c:Contract) ON EACH [c.description_search]"


def sentencias() -> list[str]:
    s = [
        f"CREATE CONSTRAINT {et.lower()}_{prop} IF NOT EXISTS FOR (n:{et}) REQUIRE n.{prop} IS UNIQUE"
        for et, prop in CLAVES.items()
    ]
    s += [f"CREATE INDEX {nombre} IF NOT EXISTS FOR (n:{et}) ON (n.{prop})" for nombre, et, prop in INDICES]
    s.append(sentencia_indice_vectorial())
    s.append(sentencia_indice_texto())
    return s


def crear(db) -> None:
    for sentencia in sentencias():
        db.execute(sentencia)
