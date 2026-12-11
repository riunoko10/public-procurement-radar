"""Resolver entidades y proveedores por nombre (parte del nombre, sin acentos ni mayúsculas).

Las consultas del radar filtran por NIT; la gente pregunta por nombre ("Zipaquirá", "GPR"). Cada
palabra de la búsqueda (sin palabras vacías) debe ser el comienzo de alguna palabra del nombre:
"zipaquira" encuentra "ALCALDIA MUNICIPIO DE ZIPAQUIRA" y "CONCEJO MUNICIPAL DE ZIPAQUIRA";
"seguros del estado" encuentra "SEGUROS DEL ESTADO S.A." y "SEGUROS DE VIDA DEL ESTADO S.A.".
La comparación se hace en Python: Relate no tiene funciones para quitar acentos y los nombres
caben en memoria (235 entidades, ~9.300 proveedores).
"""

from ingesta.normalizar import consulta_texto_completo, texto_busqueda

# etiqueta -> propiedad con el NIT
CLAVE = {"Agency": "agency_id", "Supplier": "document_id"}


def coincide(consulta: str, nombre: str) -> bool:
    palabras = consulta_texto_completo(consulta).split()
    del_nombre = texto_busqueda(nombre).split()
    return bool(palabras) and all(any(n.startswith(p) for n in del_nombre) for p in palabras)


def buscar(db, etiqueta: str, consulta: str) -> list[dict]:
    """[{nit, nombre}] de los nodos de `etiqueta` cuyo nombre coincide, los más cortos primero."""
    clave = CLAVE[etiqueta]
    filas = db.execute(f"MATCH (n:{etiqueta}) WHERE n.name IS NOT NULL "
                       f"RETURN n.{clave} AS nit, n.name AS nombre").data()
    encontrados = [f for f in filas if coincide(consulta, f["nombre"])]
    return sorted(encontrados, key=lambda f: (len(f["nombre"]), f["nombre"], f["nit"]))
