"""Consultas de alerta del radar: señales para revisar, nunca acusaciones.

Cada alerta devuelve datos sin estilo (la interfaz los pinta con la vista de su skill) y solo
versiones parciales de documentos y contactos: nunca hashes, `Contact.id`, vectores ni
`objeto_busqueda`. Los umbrales salen de `configuracion.toml`.
"""

from datetime import date

from grafo.configuracion import cargar as cargar_configuracion

ORDEN_PRIORIDAD = {"alta": 0, "media": 1, "baja": 2}


def prioridad(tipos_vinculo, config: dict | None = None) -> str:
    """Prioridad de revisión según los tipos de vínculo distintos entre dos proveedores.

    alta: al menos `senales.senales_para_nivel_alto` tipos distintos; media: el vínculo más fuerte
    tiene fuerza >= `prioridad.fuerza_media`; baja: el resto (solo dirección).
    """
    config = config or cargar_configuracion()
    tipos = set(tipos_vinculo)
    if not tipos:
        raise ValueError("Una señal necesita al menos un vínculo")
    fuerza = config["senales"]["fuerza"]
    desconocidos = tipos - set(fuerza)
    if desconocidos:
        raise ValueError(f"Tipos de vínculo sin fuerza en configuracion.toml: {sorted(desconocidos)}")
    if len(tipos) >= config["senales"]["senales_para_nivel_alto"]:
        return "alta"
    if max(fuerza[t] for t in tipos) >= config["prioridad"]["fuerza_media"]:
        return "media"
    return "baja"


# Pares (a, b) con a.numero_documento < b.numero_documento unidos por un contacto que no es de gestor
# o por un representante con documento (persona o empresa), con sus vínculos. Se excluye el par si uno
# integra al otro: el consorcio suele declarar el contacto de su líder. Filtro opcional $proveedores.
_VINCULOS = """
CALL () {
  MATCH (a:Supplier)-[:HAS_CONTACT]->(k:Contact)<-[:HAS_CONTACT]-(b:Supplier)
  WHERE k.is_intermediary = false AND a.document_id < b.document_id
  RETURN a, b, k.contact_type AS tipo, k.value_masked AS parcial, null AS nombre
  UNION ALL
  MATCH (a:Supplier)<-[:REPRESENTS]-(r:LegalRepresentative)-[:REPRESENTS]->(b:Supplier)
  WHERE r.has_document = true AND a.document_id < b.document_id
  RETURN a, b, 'representative' AS tipo, r.document_masked AS parcial, r.name AS nombre
}
WITH a, b, collect(DISTINCT {tipo: tipo, parcial: parcial, nombre: nombre}) AS vinculos
WHERE NOT EXISTS { (a)-[:MEMBER_OF]-(b) }
  AND ($proveedores IS NULL OR a.document_id IN $proveedores OR b.document_id IN $proveedores)
"""

# Pares vinculados que se presentaron al mismo proceso (OFERTO o PROPONENTE_EN: en el caso de
# referencia, 2 procesos por OFERTO y 14 por PROPONENTE_EN).
OFERENTES_VINCULADOS = _VINCULOS + """
MATCH (a)-[:BID_ON|APPLIED_TO]->(p:Tender)<-[:BID_ON|APPLIED_TO]-(b)
MATCH (e:Agency)-[:PUBLISHED]->(p)
WHERE $entidades IS NULL OR e.agency_id IN $entidades
WITH DISTINCT a, b, vinculos, p, e
OPTIONAL MATCH (p)-[:RESULTED_IN]->(c:Contract)-[:AWARDED_TO]->(g:Supplier)
WITH a, b, vinculos, p, e,
     collect({contrato: c.id, url: c.secop_url, nit: g.document_id, nombre: g.name}) AS adjudicaciones
RETURN a.document_id AS a_nit, a.name AS a_nombre, b.document_id AS b_nit, b.name AS b_nombre,
       vinculos,
       collect({proceso: p.id, nombre: p.name, entidad: e.name, entidad_nit: e.agency_id,
                fecha: toString(p.published_on), url_proceso: p.secop_url,
                adjudicaciones: adjudicaciones}) AS procesos
"""


def _vinculo(v: dict) -> dict:
    if v["tipo"] == "representative":
        return {"tipo": "representative", "nombre": v["nombre"], "documento_parcial": v["parcial"]}
    return {"tipo": v["tipo"], "valor_parcial": v["parcial"]}


def _proceso(p: dict, par: set[str]) -> dict:
    # Con varios ganadores (lotes), primero los contratos del par: son los que enlaza la ficha.
    adjudicaciones = sorted((x for x in p["adjudicaciones"] if x["contrato"] is not None),
                            key=lambda x: (x["nit"] not in par, x["contrato"]))
    primera = adjudicaciones[0] if adjudicaciones else None
    return {
        "proceso": p["proceso"],
        "nombre": p["nombre"],
        "entidad": p["entidad"],
        "fecha": p["fecha"],
        "ganador": ", ".join(sorted({x["nombre"] for x in adjudicaciones})) or None,
        "ganador_nit": sorted({x["nit"] for x in adjudicaciones}),
        "contrato": primera["contrato"] if primera else None,
        # Enlace al contrato si el proceso generó uno; si no, al proceso.
        "url_secop": (primera["url"] if primera else None) or p["url_proceso"],
    }


def oferentes_vinculados(db, entidades: list[str] | None = None, proveedores: list[str] | None = None,
                         limite: int = 25, max_procesos: int = 10, config: dict | None = None) -> dict:
    """Pares de proveedores vinculados que se presentaron al mismo proceso, una ficha por par.

    `entidades`: NIT de entidades (solo sus procesos); `proveedores`: NIT de proveedores (solo los
    pares en que está alguno). None es sin filtro; para filtrar por nombre, ver `grafo.nombres`.

    Orden: prioridad (alta primero) y número de procesos en común. `total` es el número de pares
    antes de cortar en `limite`; `n_procesos`, los procesos en común antes de cortar en `max_procesos`.
    """
    config = config or cargar_configuracion()
    filas = db.execute(OFERENTES_VINCULADOS, {"entidades": entidades, "proveedores": proveedores}).data()
    fichas = []
    for f in filas:
        vinculos = sorted((_vinculo(v) for v in f["vinculos"]),
                          key=lambda v: (-config["senales"]["fuerza"].get(v["tipo"], 0), v["tipo"]))
        par = {f["a_nit"], f["b_nit"]}
        procesos = sorted((_proceso(p, par) for p in f["procesos"]), key=lambda p: (p["fecha"] or "", p["proceso"]),
                          reverse=True)
        fichas.append({
            "prioridad": prioridad({v["tipo"] for v in vinculos}, config),
            "proveedores": [
                {"nit": n, "nombre": nombre, "ganados": sum(n in p["ganador_nit"] for p in procesos)}
                for n, nombre in ((f["a_nit"], f["a_nombre"]), (f["b_nit"], f["b_nombre"]))
            ],
            "vinculos": vinculos,
            "n_procesos": len(procesos),
            "procesos": procesos[:max_procesos],
        })
    fichas.sort(key=lambda x: (ORDEN_PRIORIDAD[x["prioridad"]], -x["n_procesos"],
                               x["proveedores"][0]["nit"], x["proveedores"][1]["nit"]))
    return {"senal": "oferentes_vinculados", "total": len(fichas), "fichas": fichas[:limite]}


# Pares vinculados (mismo _VINCULOS) que contratan con la misma entidad: una fila por entidad en común
# con los contratos que esa entidad adjudicó a cualquiera de los dos.
VINCULADOS_ENTIDAD = _VINCULOS + """
MATCH (e:Agency)-[:AWARDED]->(:Contract)-[:AWARDED_TO]->(a)
WHERE ($entidades IS NULL OR e.agency_id IN $entidades)
  AND EXISTS { (e)-[:AWARDED]->(:Contract)-[:AWARDED_TO]->(b) }
WITH DISTINCT a, b, vinculos, e
MATCH (e)-[:AWARDED]->(c:Contract)-[:AWARDED_TO]->(x:Supplier)
WHERE x.document_id IN [a.document_id, b.document_id]
RETURN a.document_id AS a_nit, a.name AS a_nombre, b.document_id AS b_nit, b.name AS b_nombre,
       vinculos, e.agency_id AS entidad_nit, e.name AS entidad,
       collect({contrato: c.id, objeto: c.description, valor: c.value, fecha_firma: toString(c.signed_on),
                url_secop: c.secop_url, nit: x.document_id, proveedor: x.name}) AS contratos
"""

LARGO_OBJETO = 160  # objeto recortado en las filas de una ficha: la tabla lo muestra en una línea


def _recortar(texto: str | None, n: int = LARGO_OBJETO) -> str | None:
    return texto if texto is None or len(texto) <= n else texto[:n] + "…"


def vinculados_entidad(db, entidades: list[str] | None = None, proveedores: list[str] | None = None,
                       limite: int = 25, max_contratos: int = 10, config: dict | None = None) -> dict:
    """Pares de proveedores vinculados (contacto que no es de gestor o representante con documento) que
    tienen contratos con la misma entidad, una ficha por par.

    `entidades`/`proveedores`: NIT para filtrar (None es sin filtro), como en `oferentes_vinculados`.
    Orden: prioridad, número de entidades en común y de contratos. `n_contratos` cuenta los contratos
    de los dos con esas entidades antes de cortar en `max_contratos` (más recientes primero).
    """
    config = config or cargar_configuracion()
    pares: dict[tuple, dict] = {}
    for f in db.execute(VINCULADOS_ENTIDAD, {"entidades": entidades, "proveedores": proveedores}).data():
        par = pares.setdefault((f["a_nit"], f["b_nit"]), {"fila": f, "entidades": [], "contratos": []})
        par["entidades"].append(f["entidad"])
        par["contratos"] += [{**c, "entidad": f["entidad"], "objeto": _recortar(c["objeto"])}
                             for c in f["contratos"]]
    fichas = []
    for (a_nit, b_nit), par in pares.items():
        f = par["fila"]
        vinculos = sorted((_vinculo(v) for v in f["vinculos"]),
                          key=lambda v: (-config["senales"]["fuerza"].get(v["tipo"], 0), v["tipo"]))
        contratos = sorted(par["contratos"], key=lambda c: (c["fecha_firma"] or "", c["contrato"]), reverse=True)
        fichas.append({
            "prioridad": prioridad({v["tipo"] for v in vinculos}, config),
            "proveedores": [
                {"nit": n, "nombre": nombre, "n_contratos": sum(c["nit"] == n for c in contratos)}
                for n, nombre in ((a_nit, f["a_nombre"]), (b_nit, f["b_nombre"]))
            ],
            "vinculos": vinculos,
            "entidades": sorted(par["entidades"]),
            "n_entidades": len(par["entidades"]),
            "n_contratos": len(contratos),
            "contratos": [{k: v for k, v in c.items() if k != "nit"} for c in contratos[:max_contratos]],
        })
    fichas.sort(key=lambda x: (ORDEN_PRIORIDAD[x["prioridad"]], -x["n_entidades"], -x["n_contratos"],
                               x["proveedores"][0]["nit"], x["proveedores"][1]["nit"]))
    return {"senal": "vinculados_entidad", "total": len(fichas), "fichas": fichas[:limite]}


# Proveedores con alguna sanción registrada y contratos firmados después de la firmeza de alguna de
# ellas (sin ventana de tiempo). Cada contrato trae la fecha de la sanción más reciente anterior a él.
ANTECEDENTES_SANCION = """
MATCH (p:Supplier)-[:HAS_SANCTION_RECORD]->(s:Sanction)
WHERE $proveedores IS NULL OR p.document_id IN $proveedores
WITH p, collect({fecha: s.date, valor: s.amount, motivo: s.reason}) AS sanciones, min(s.date) AS primera
MATCH (e:Agency)-[:AWARDED]->(c:Contract)-[:AWARDED_TO]->(p)
WHERE c.signed_on > primera AND ($entidades IS NULL OR e.agency_id IN $entidades)
RETURN p.document_id AS nit, p.name AS nombre, sanciones,
       collect({contrato: c.id, entidad: e.name, objeto: c.description, valor: c.value, fecha_firma: c.signed_on,
                url_secop: c.secop_url}) AS contratos
"""


def _anios(desde, hasta) -> float:
    return round((hasta - desde).days / 365.25, 1)


def antecedentes_sancion(db, entidades: list[str] | None = None, proveedores: list[str] | None = None,
                         limite: int = 25, max_contratos: int = 10, config: dict | None = None) -> dict:
    """Proveedores con antecedente de sanción que firmaron contratos después de su firmeza, una ficha
    por proveedor. Sin ventana de tiempo: cuentan todas las sanciones y cada contrato dice cuántos años
    pasaron desde la sanción más reciente anterior a su firma.

    Orden: sanción más reciente primero y luego número de contratos. `n_contratos` y `valor_total`
    cuentan todos los contratos posteriores antes de cortar en `max_contratos` (más recientes primero).
    """
    fichas = []
    for f in db.execute(ANTECEDENTES_SANCION, {"entidades": entidades, "proveedores": proveedores}).data():
        sanciones = sorted(f["sanciones"], key=lambda s: s["fecha"], reverse=True)
        contratos = []
        for c in f["contratos"]:
            previa = next(s for s in sanciones if s["fecha"] < c["fecha_firma"])
            contratos.append({**c, "objeto": _recortar(c["objeto"]), "fecha_firma": c["fecha_firma"].isoformat(),
                              "fecha_sancion": previa["fecha"].isoformat(),
                              "anios_desde_sancion": _anios(previa["fecha"], c["fecha_firma"])})
        contratos.sort(key=lambda c: (c["fecha_firma"], c["contrato"]), reverse=True)
        # La sanción más reciente que precede a algún contrato (la que se cuenta en la frase).
        referencia = max(c["fecha_sancion"] for c in contratos)
        fichas.append({
            "proveedor": {"nit": f["nit"], "nombre": f["nombre"]},
            "sanciones": [{"fecha": s["fecha"].isoformat(), "valor": s["valor"], "motivo": s["motivo"]}
                          for s in sanciones],
            "fecha_sancion": referencia,
            "anios": min(c["anios_desde_sancion"] for c in contratos if c["fecha_sancion"] == referencia),
            "n_contratos": len(contratos),
            "valor_total": sum(c["valor"] or 0 for c in contratos),
            "contratos": contratos[:max_contratos],
        })
    fichas.sort(key=lambda x: (x["fecha_sancion"], x["n_contratos"], x["proveedor"]["nit"]), reverse=True)
    return {"senal": "antecedente_sancion", "total": len(fichas), "fichas": fichas[:limite]}


# Pares de contratos de la misma entidad y el mismo proveedor, firmados a no más de $dias días, cuyo
# objeto se parece, sin los lotes de un mismo proceso ni las justificaciones excluidas (convenios
# interadministrativos). El recorrido reduce los candidatos (en 2025, ~2.200 pares) y el coseno se calcula
# solo sobre ellos: el SEARCH del índice vectorial fila por fila sobre todos los contratos tarda minutos.
FRACCIONAMIENTO = """
MATCH (e:Agency)-[:AWARDED]->(c1:Contract)-[:AWARDED_TO]->(p:Supplier)<-[:AWARDED_TO]-(c2:Contract)<-[:AWARDED]-(e)
WHERE c1.id < c2.id
  AND ($entidades IS NULL OR e.agency_id IN $entidades)
  AND ($proveedores IS NULL OR p.document_id IN $proveedores)
  AND abs(duration.inDays(c1.signed_on, c2.signed_on).days) <= $dias
  AND NOT any(j IN $excluir WHERE coalesce(c1.method_justification, '') CONTAINS j
                               OR coalesce(c2.method_justification, '') CONTAINS j)
  AND NOT EXISTS { MATCH (x:Tender)-[:RESULTED_IN]->(c1) MATCH (x)-[:RESULTED_IN]->(c2) }
WITH e, p, c1, c2, vector.similarity.cosine(c1.embedding, c2.embedding) AS similitud
WHERE similitud >= $similitud
WITH e, p, collect({a: c1.id, b: c2.id, similitud: similitud}) AS pares,
     collect(c1) + collect(c2) AS contratos
UNWIND contratos AS c
WITH e, p, pares, c ORDER BY c.id
RETURN e.agency_id AS entidad_nit, e.name AS entidad, p.document_id AS nit, p.name AS proveedor, pares,
       collect(DISTINCT {contrato: c.id, objeto: c.description, valor: c.value, fecha_firma: toString(c.signed_on),
                         modalidad: c.procurement_method, url_secop: c.secop_url}) AS contratos
"""


def _grupos(pares: list[dict]) -> list[set[str]]:
    """Componentes conexas de los pares parecidos y cercanos (unión-búsqueda)."""
    padre: dict[str, str] = {}

    def raiz(x):
        padre.setdefault(x, x)
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    for p in pares:
        padre[raiz(p["a"])] = raiz(p["b"])
    grupos: dict[str, set[str]] = {}
    for x in list(padre):
        grupos.setdefault(raiz(x), set()).add(x)
    return list(grupos.values())


def fraccionamiento(db, entidades: list[str] | None = None, proveedores: list[str] | None = None,
                    limite: int = 25, max_contratos: int = 10, config: dict | None = None) -> dict:
    """Posible fraccionamiento: grupos de contratos de una misma entidad con un mismo proveedor, de objeto
    muy parecido y firmados cerca en el tiempo, una ficha por grupo.

    Un grupo son los contratos unidos por pares que cumplen `[fraccionamiento]` (días y similitud) y
    tiene al menos `min_contratos`. Orden: valor total del grupo. `n_contratos` y `valor_total` cuentan
    el grupo completo antes de cortar en `max_contratos` (en orden de firma).
    """
    config = config or cargar_configuracion()
    umbral = config["fraccionamiento"]
    filas = db.execute(FRACCIONAMIENTO, {"entidades": entidades, "proveedores": proveedores,
                                         "dias": umbral["dias"], "similitud": umbral["similitud_minima"],
                                         "excluir": umbral["excluir_justificacion"]}).data()
    fichas = []
    for f in filas:
        por_id = {c["contrato"]: c for c in f["contratos"]}
        for grupo in _grupos(f["pares"]):
            if len(grupo) < umbral["min_contratos"]:
                continue
            contratos = sorted((por_id[i] for i in grupo), key=lambda c: (c["fecha_firma"], c["contrato"]))
            similitudes = [p["similitud"] for p in f["pares"] if p["a"] in grupo]
            fechas = [date.fromisoformat(c["fecha_firma"]) for c in contratos]
            fichas.append({
                "entidad": {"nit": f["entidad_nit"], "nombre": f["entidad"]},
                "proveedor": {"nit": f["nit"], "nombre": f["proveedor"]},
                "n_contratos": len(contratos),
                "valor_total": sum(c["valor"] or 0 for c in contratos),
                "desde": contratos[0]["fecha_firma"],
                "hasta": contratos[-1]["fecha_firma"],
                "dias": (max(fechas) - min(fechas)).days,
                "similitud_minima": round(min(similitudes), 3),
                "modalidades": sorted({c["modalidad"] for c in contratos if c["modalidad"]}),
                "contratos": [{**c, "objeto": _recortar(c["objeto"])} for c in contratos[:max_contratos]],
            })
    fichas.sort(key=lambda x: (-x["valor_total"], -x["n_contratos"], x["entidad"]["nit"], x["proveedor"]["nit"]))
    return {"senal": "fraccionamiento", "total": len(fichas), "fichas": fichas[:limite]}


# Proveedores que reciben más de $umbral % del valor que una entidad contrató en el grafo (contratos
# con personas jurídicas de 2025), solo en entidades con al menos $min_contratos contratos.
CONCENTRACION = """
MATCH (e:Agency)-[:AWARDED]->(c:Contract)
WHERE $entidades IS NULL OR e.agency_id IN $entidades
WITH e, sum(coalesce(c.value, 0)) AS total, count(c) AS n_entidad
WHERE n_entidad >= $min_contratos AND total > 0
MATCH (e)-[:AWARDED]->(c:Contract)-[:AWARDED_TO]->(p:Supplier)
WHERE $proveedores IS NULL OR p.document_id IN $proveedores
WITH e, total, n_entidad, p, sum(coalesce(c.value, 0)) AS valor,
     collect({contrato: c.id, objeto: c.description, valor: c.value, fecha_firma: toString(c.signed_on),
              modalidad: c.procurement_method, url_secop: c.secop_url}) AS contratos
WHERE 100.0 * valor / total > $umbral
RETURN e.agency_id AS entidad_nit, e.name AS entidad, p.document_id AS nit, p.name AS proveedor,
       valor, total, n_entidad, contratos
"""


def concentracion(db, entidades: list[str] | None = None, proveedores: list[str] | None = None,
                  limite: int = 25, max_contratos: int = 10, config: dict | None = None) -> dict:
    """Concentración: un proveedor recibe más de `[concentracion] umbral_porcentaje` % del valor que una
    entidad contrató en el grafo (personas jurídicas, 2025), en entidades con al menos
    `min_contratos_entidad` contratos. Una ficha por (entidad, proveedor), de mayor a menor porcentaje.

    `contratos` van del más grande al más pequeño, cortados en `max_contratos`; `n_contratos` los cuenta todos.
    """
    config = config or cargar_configuracion()
    umbral = config["concentracion"]
    filas = db.execute(CONCENTRACION, {"entidades": entidades, "proveedores": proveedores,
                                       "umbral": umbral["umbral_porcentaje"],
                                       "min_contratos": umbral["min_contratos_entidad"]}).data()
    fichas = []
    for f in filas:
        contratos = sorted(f["contratos"], key=lambda c: (-(c["valor"] or 0), c["contrato"]))
        fichas.append({
            "entidad": {"nit": f["entidad_nit"], "nombre": f["entidad"]},
            "proveedor": {"nit": f["nit"], "nombre": f["proveedor"]},
            "porcentaje": round(100 * f["valor"] / f["total"], 1),
            "valor": f["valor"],
            "valor_entidad": f["total"],
            "n_contratos": len(contratos),
            "n_contratos_entidad": f["n_entidad"],
            "contratos": [{**c, "objeto": _recortar(c["objeto"])} for c in contratos[:max_contratos]],
        })
    fichas.sort(key=lambda x: (-x["porcentaje"], x["entidad"]["nit"], x["proveedor"]["nit"]))
    return {"senal": "concentracion", "total": len(fichas), "umbral": umbral["umbral_porcentaje"],
            "fichas": fichas[:limite]}
