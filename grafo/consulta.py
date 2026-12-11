"""Cypher de solo lectura para el agente: validación con EXPLAIN, corte de filas y saneado de la salida.

Capas de protección (la primera basta para no escribir; las demás cuidan la privacidad y el tamaño):
1. El lector abre el grafo con `read_only=True`: cualquier escritura falla en el motor.
2. `EXPLAIN` antes de ejecutar: se rechaza la consulta que no es de solo lectura (`query_type` != 'r'),
   la que tiene errores de sintaxis y la que nombra etiquetas, relaciones o propiedades que no existen
   (notificaciones 01N50/01N51/01N52), con un mensaje que el modelo puede usar para corregirla.
3. `LIMIT` obligatorio y corte en `max_filas`: Relate no tiene tiempo límite por consulta.
4. Saneado: nodos y relaciones pasan a dicts sin vectores, sin `description_search`, sin `Contact.id` ni
   `numero_documento` de personas; y cualquier cadena con forma de hash de `ingesta/privacidad.py`
   (32 hexadecimales), aunque venga proyectada como columna suelta, sale como "[hidden]".
"""

import re
from datetime import date, datetime

from grafo.visualizar import OCULTAS

OCULTO = "[hidden]"  # en inglés, como el grafo y la interfaz
_HASH = re.compile(r"^[0-9a-f]{32}$")  # hash_valor: HMAC-SHA256 recortado a 32 hexadecimales
_LIMIT = re.compile(r"\bLIMIT\b", re.IGNORECASE)
NOTIFICACIONES_ESQUEMA = {"01N50": "etiqueta", "01N51": "tipo de relación", "01N52": "propiedad"}
# Propiedades que se quitan según la etiqueta del nodo (además de OCULTAS en todos).
OCULTAS_POR_ETIQUETA = {
    "Contact": {"id"},
    "LegalRepresentative": {"document_id"},
    "Official": {"document_id"},
}
LARGO_VECTOR = 64  # una lista de más números que esto es un vector: no se devuelve


class ConsultaRechazada(ValueError):
    """La consulta no se ejecuta; el mensaje explica por qué y va al modelo."""


def validar(db, cypher: str, parametros: dict | None = None) -> None:
    """EXPLAIN de la consulta: solo lectura, sintaxis válida, esquema conocido y LIMIT."""
    if not _LIMIT.search(cypher):
        raise ConsultaRechazada("Agrega LIMIT a la consulta (máximo 50 filas).")
    try:
        resumen = db.execute("EXPLAIN " + cypher, parametros or {}).consume()
    except Exception as e:  # sintaxis o parámetros: el mensaje del motor ayuda a corregir
        raise ConsultaRechazada(f"La consulta no es válida: {str(e).splitlines()[0]}") from e
    if resumen.query_type != "r":
        raise ConsultaRechazada("Solo se permiten consultas de lectura (MATCH ... RETURN); el grafo no se modifica.")
    desconocidos = [f"{NOTIFICACIONES_ESQUEMA[n['gql_status']]} desconocida: {n.get('description') or n['title']}"
                    for n in resumen.notifications if n.get("gql_status") in NOTIFICACIONES_ESQUEMA]
    if desconocidos:
        raise ConsultaRechazada("La consulta usa nombres que no están en el grafo. " + " ".join(desconocidos)
                                + " Revisa el modelo en la skill.")


def _propiedades(props: dict, etiquetas) -> dict:
    quitar = set(OCULTAS).union(*(OCULTAS_POR_ETIQUETA.get(e, set()) for e in etiquetas))
    return {k: sanear(v) for k, v in props.items() if k not in quitar}


def sanear(valor):
    """Valor de `Record.to_dict()` listo para el modelo y la tabla, sin secretos ni vectores."""
    if isinstance(valor, dict):
        if "labels" in valor and "properties" in valor:  # nodo
            return {"labels": valor["labels"], **_propiedades(valor["properties"], valor["labels"])}
        if "type" in valor and "properties" in valor:  # relación
            return {"type": valor["type"], **_propiedades(valor["properties"], [])}
        if set(valor) == {"nodes", "relationships"}:  # camino
            return {"nodes": [sanear(n) for n in valor["nodes"]],
                    "relationships": [sanear(r) for r in valor["relationships"]]}
        return {k: sanear(v) for k, v in valor.items() if k not in OCULTAS}
    if isinstance(valor, (list, tuple)):
        if len(valor) > LARGO_VECTOR and all(isinstance(x, (int, float)) for x in valor):
            return "[vector omitted]"
        return [sanear(v) for v in valor]
    if isinstance(valor, str):
        return OCULTO if _HASH.match(valor) else valor
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()
    if valor is None or isinstance(valor, (bool, int, float)):
        return valor
    return "[vector omitted]" if type(valor).__name__ == "Vector" else str(valor)


def ejecutar_seguro(db, cypher: str, parametros: dict | None = None, max_filas: int = 50) -> dict:
    """Valida y ejecuta una consulta de lectura. {"columnas", "filas", "truncado"}; lanza ConsultaRechazada."""
    cypher = cypher.strip().rstrip(";")
    validar(db, cypher, parametros)
    cursor = db.execute(cypher, parametros or {})
    filas = cursor.fetch(max_filas + 1)
    columnas = list(cursor.keys())
    return {"columnas": columnas,
            "filas": [sanear(f.to_dict()) for f in filas[:max_filas]],
            "truncado": len(filas) > max_filas}
