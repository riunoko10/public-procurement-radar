"""Herramientas del agente. Todas leen el grafo a través de un `LectorGrafo` (solo lectura)."""

from pathlib import Path

from langchain_core.tools import tool

from grafo import alertas, busqueda, consulta, embeddings, nombres
from grafo.configuracion import cargar as cargar_configuracion

# Caché propia para los textos que pregunta el agente: la de los contratos es grande y
# `codificar` la reescribe entera cuando hay textos nuevos.
RUTA_CACHE_CONSULTAS = Path("datos/crudo") / f"embeddings_consultas_{embeddings.MODELO}.npz"
LARGO_OBJETO = 300
MAX_PROCESOS = 10  # procesos por ficha que ve el modelo y muestra la interfaz (n_procesos da el total)
MAX_FILAS = 10  # contratos por ficha o caso en las demás señales (n_contratos da el total)
MAX_COINCIDENCIAS = 30  # un nombre que coincide con más entidades o proveedores es demasiado general
MAX_ENTIDADES_BUSQUEDA = 10  # la búsqueda vectorial filtra por una entidad a la vez
# Las que crea crear_herramientas; cada una tiene su skill en agente/skills/ (lo comprueban las pruebas).
NOMBRES = {"buscar_contratos_similares", "buscar_oferentes_vinculados", "buscar_vinculados_entidad",
           "buscar_antecedentes_sancion", "buscar_fraccionamiento", "buscar_concentracion", "consultar_grafo"}


def _resumen(fila: dict) -> dict:
    objeto = fila.get("objeto") or ""
    return {
        "contrato": fila["contrato"],
        "score": fila["score"],
        "objeto": objeto if len(objeto) <= LARGO_OBJETO else objeto[:LARGO_OBJETO] + "…",
        "valor": fila["valor"],
        "fecha_firma": fila["fecha_firma"],
        "entidad": fila["entidad"],
        "entidad_nit": fila["entidad_nit"],
        "proveedor": fila["proveedor"],
        "proveedor_documento": fila["proveedor_documento"],
        "url_secop": fila["url_secop"],
    }


class FiltroInvalido(ValueError):
    """El nombre no coincide con nada o coincide con demasiados: el mensaje va al modelo."""


def resolver(lector, etiqueta: str, nit: str, nombre: str, maximo: int = MAX_COINCIDENCIAS
             ) -> tuple[list[str] | None, list[str]]:
    """(NITs para filtrar o None si no hay filtro, nombres que coincidieron). El NIT manda sobre el nombre."""
    nit, nombre = nit.strip(), nombre.strip()
    if nit:
        return [nit], []
    if not nombre:
        return None, []
    que, ninguno = {"Agency": ("entidad", "ninguna"), "Supplier": ("proveedor", "ningún")}[etiqueta]
    encontrados = lector.ejecutar(nombres.buscar, etiqueta, nombre)
    if not encontrados:
        raise FiltroInvalido(f"No encontré {ninguno} {que} cuyo nombre coincida con '{nombre}'. "
                             "Prueba con otra parte del nombre o con el NIT.")
    if len(encontrados) > maximo:
        ejemplos = "; ".join(f["nombre"] for f in encontrados[:5])
        raise FiltroInvalido(f"'{nombre}' coincide con {len(encontrados)} nombres de {que} (p. ej. {ejemplos}). "
                             "Pide un nombre más específico o el NIT.")
    return [f["nit"] for f in encontrados], [f["nombre"] for f in encontrados]


def crear_herramientas(lector) -> list:
    configuracion = cargar_configuracion()["agente"]
    maximo, max_filas_cypher = configuracion["max_resultados"], configuracion["max_filas_cypher"]

    def senal(alerta, que: str, entidad: str, proveedor: str, entidad_nit: str, nit: str, k: int,
              **opciones) -> dict | str:
        """Resuelve los filtros por nombre o NIT, ejecuta la alerta y explica en texto si no hay nada."""
        k = max(1, min(int(k), maximo))
        try:
            entidades, nombres_entidades = resolver(lector, "Agency", entidad_nit, entidad)
            proveedores, nombres_proveedores = resolver(lector, "Supplier", nit, proveedor)
        except FiltroInvalido as e:
            return str(e)
        r = lector.ejecutar(alerta, entidades=entidades, proveedores=proveedores, limite=k, **opciones)
        filtros = {c: v for c, v in (("entidades", nombres_entidades), ("proveedores", nombres_proveedores)) if v}
        if not r["fichas"]:
            donde = "; ".join(f"{c}: {', '.join(v)}" for c, v in filtros.items())
            return f"No se encontraron {que}" + (f" (filtro por {donde})." if donde else ".")
        return {**r, "filtros": filtros}

    @tool
    def buscar_contratos_similares(consulta: str = "", contrato_id: str = "", k: int = 10,
                                   entidad: str = "", entidad_nit: str = "") -> list[dict] | str:
        """Busca contratos de 2025 cuyo objeto se parece por significado (búsqueda vectorial).

        Usa exactamente uno de los dos modos:
        - consulta: texto libre que describe lo contratado, p. ej. "mantenimiento de vías terciarias".
        - contrato_id: id de un contrato del grafo (p. ej. "CO1.PCCNTR.8124472") para hallar sus parecidos;
          el propio contrato no se devuelve.

        k: cuántos resultados (por defecto 10). Opcional, solo contratos de una entidad: entidad_nit, o
        entidad con parte del nombre (p. ej. "Zipaquirá"; sin importar acentos ni mayúsculas; incluye
        todas las entidades cuyo nombre coincide, hasta 10).

        Cada resultado trae el camino Entidad -> Contrato -> Proveedor: contrato, score (similitud
        coseno de 0 a 1), objeto, valor, fecha_firma, entidad, entidad_nit, proveedor,
        proveedor_documento (NIT) y url_secop. Que dos contratos se parezcan no es una señal por sí solo.
        """
        consulta, contrato_id = consulta.strip(), contrato_id.strip()
        if bool(consulta) == bool(contrato_id):
            return "Indica exactamente uno: 'consulta' (texto) o 'contrato_id'."
        k = max(1, min(int(k), maximo))
        try:
            entidades, _ = resolver(lector, "Agency", entidad_nit, entidad, MAX_ENTIDADES_BUSQUEDA)
            if contrato_id:
                fn, args = busqueda.similares_a, (contrato_id, k)
            else:
                vectores, _ = embeddings.codificar([consulta], ruta_cache=RUTA_CACHE_CONSULTAS)
                if consulta not in vectores:
                    raise RuntimeError("Buscar por texto libre necesita OPENAI_API_KEY. "
                                       "Sin clave se puede buscar parecidos a un contrato_id.")
                fn, args = busqueda.similares_por_vector, (vectores[consulta], k)
            # El índice vectorial filtra por una entidad: una búsqueda por entidad y se unen por score.
            filas = (lector.ejecutar(fn, *args) if entidades is None else
                     sorted((f for n in entidades for f in lector.ejecutar(fn, *args, entidad_nit=n)),
                            key=lambda f: (-f["score"], f["contrato"]))[:k])
        except (LookupError, RuntimeError, FiltroInvalido) as e:
            return str(e)
        if not filas:
            return "No se encontraron contratos parecidos con esos filtros."
        return [_resumen(f) for f in filas]

    @tool
    def buscar_oferentes_vinculados(entidad: str = "", proveedor: str = "", entidad_nit: str = "", nit: str = "",
                                    k: int = 10) -> dict | str:
        """Señal "oferentes vinculados": pares de proveedores con correo, teléfono o dirección en común
        (sin contar contactos de gestor) o el mismo representante legal con documento, que se
        presentaron al mismo proceso de contratación (oferta o manifestación de interés).

        Filtros opcionales, por parte del nombre (sin importar acentos ni mayúsculas; incluyen todos los
        nombres que coinciden) o por NIT, que manda sobre el nombre:
        - entidad / entidad_nit: solo procesos de esas entidades (p. ej. entidad="Zipaquirá").
        - proveedor / nit: solo pares en que está ese proveedor (p. ej. proveedor="GPR Constructora").
        k: cuántos pares (por defecto 10), de mayor a menor prioridad de revisión.

        Devuelve {"senal", "total", "fichas", "filtros"}; "filtros" lista los nombres que coincidieron. Cada ficha: prioridad (alta, media o baja),
        proveedores (nit, nombre, ganados), vinculos (tipo y versión parcial), n_procesos y procesos
        (proceso, nombre, entidad, fecha, ganador, contrato, url_secop). Es una señal para revisar,
        no una prueba de nada.
        """
        return senal(alertas.oferentes_vinculados, "proveedores vinculados que se presentaran al mismo proceso",
                     entidad, proveedor, entidad_nit, nit, k, max_procesos=MAX_PROCESOS)

    @tool
    def buscar_vinculados_entidad(entidad: str = "", proveedor: str = "", entidad_nit: str = "", nit: str = "",
                                  k: int = 10) -> dict | str:
        """Señal "vinculados en la misma entidad": pares de proveedores con correo, teléfono o dirección
        en común (sin contar contactos de gestor) o el mismo representante legal con documento, que
        tienen contratos con la misma entidad (no hace falta que hayan competido en un proceso).

        Filtros opcionales, por parte del nombre (sin importar acentos ni mayúsculas; incluyen todos los
        nombres que coinciden) o por NIT, que manda sobre el nombre:
        - entidad / entidad_nit: solo esas entidades (p. ej. entidad="Nocaima").
        - proveedor / nit: solo pares en que está ese proveedor.
        k: cuántos pares (por defecto 10), de mayor a menor prioridad de revisión.

        Devuelve {"senal", "total", "fichas", "filtros"}. Cada ficha: prioridad (alta, media o baja),
        proveedores (nit, nombre, n_contratos), vinculos (tipo y versión parcial), entidades en común,
        n_entidades, n_contratos y contratos (contrato, entidad, proveedor, objeto, valor, fecha_firma,
        url_secop). Es una señal para revisar, no una prueba de nada.
        """
        return senal(alertas.vinculados_entidad, "proveedores vinculados con contratos en la misma entidad",
                     entidad, proveedor, entidad_nit, nit, k, max_contratos=MAX_FILAS)

    @tool
    def buscar_antecedentes_sancion(entidad: str = "", proveedor: str = "", entidad_nit: str = "", nit: str = "",
                                    k: int = 10) -> dict | str:
        """Señal "antecedente de sanción": proveedores con una multa o sanción registrada en SECOP I que
        firmaron contratos en 2025 después de la fecha de firmeza. Sin ventana de tiempo: cuentan todas
        las sanciones, y cada contrato dice cuántos años pasaron desde la sanción anterior a su firma.

        Filtros opcionales, por parte del nombre (sin importar acentos ni mayúsculas) o por NIT, que manda:
        - entidad / entidad_nit: solo contratos con esas entidades.
        - proveedor / nit: solo ese proveedor.
        k: cuántos proveedores (por defecto 10), de la sanción más reciente a la más antigua.

        Devuelve {"senal", "total", "fichas", "filtros"}. Cada ficha: proveedor (nit, nombre), sanciones
        (fecha, valor, motivo), fecha_sancion (la más reciente que precede a algún contrato), anios (años
        entre esa sanción y el primer contrato posterior), n_contratos, valor_total y contratos
        (contrato, entidad, objeto, valor, fecha_firma, fecha_sancion, anios_desde_sancion, url_secop).
        Es un antecedente para revisar, no una inhabilidad vigente.
        """
        return senal(alertas.antecedentes_sancion, "proveedores con antecedente de sanción y contratos posteriores",
                     entidad, proveedor, entidad_nit, nit, k, max_contratos=MAX_FILAS)

    @tool
    def buscar_fraccionamiento(entidad: str = "", proveedor: str = "", entidad_nit: str = "", nit: str = "",
                               k: int = 10) -> dict | str:
        """Señal "posible fraccionamiento": grupos de 3 o más contratos de una misma entidad con un mismo
        proveedor, de objeto muy parecido (similitud de los vectores del objeto) y firmados a no más de
        60 días uno de otro. No cuenta los lotes de un mismo proceso ni los convenios interadministrativos.

        Filtros opcionales, por parte del nombre (sin importar acentos ni mayúsculas) o por NIT, que manda:
        - entidad / entidad_nit: solo esas entidades.
        - proveedor / nit: solo ese proveedor.
        k: cuántos grupos (por defecto 10), de mayor a menor valor total.

        Devuelve {"senal", "total", "fichas", "filtros"}. Cada ficha: entidad y proveedor (nit, nombre),
        n_contratos, valor_total, desde, hasta, dias (entre el primero y el último), similitud_minima
        (escala 0 a 1), modalidades y contratos (contrato, objeto, valor, fecha_firma, modalidad,
        url_secop). Es una señal para revisar, no una prueba de que se partió un contrato.
        """
        return senal(alertas.fraccionamiento, "grupos de contratos parecidos y cercanos en el tiempo",
                     entidad, proveedor, entidad_nit, nit, k, max_contratos=MAX_FILAS)

    @tool
    def buscar_concentracion(entidad: str = "", proveedor: str = "", entidad_nit: str = "", nit: str = "",
                             k: int = 10) -> dict | str:
        """Señal "concentración": un proveedor recibe más del 40 % del valor que una entidad contrató en
        2025 con personas jurídicas, en entidades con al menos 10 contratos.

        Filtros opcionales, por parte del nombre (sin importar acentos ni mayúsculas) o por NIT, que manda:
        - entidad / entidad_nit: solo esas entidades.
        - proveedor / nit: solo ese proveedor.
        k: cuántos casos (por defecto 10), de mayor a menor porcentaje.

        Devuelve {"senal", "total", "umbral", "fichas", "filtros"}. Cada ficha: entidad y proveedor
        (nit, nombre), porcentaje, valor (del proveedor), valor_entidad, n_contratos (del proveedor),
        n_contratos_entidad y contratos (contrato, objeto, valor, fecha_firma, modalidad, url_secop), del
        más grande al más pequeño. Es una señal para revisar, no una irregularidad.
        """
        return senal(alertas.concentracion, "proveedores que concentren el valor contratado por una entidad",
                     entidad, proveedor, entidad_nit, nit, k, max_contratos=MAX_FILAS)

    @tool
    def consultar_grafo(cypher: str) -> dict | str:
        """Ejecuta una consulta Cypher de SOLO LECTURA sobre el grafo y devuelve sus filas. Úsala para
        preguntas que ninguna señal responde: conteos, rankings, totales, recorridos puntuales.

        cypher: una sola consulta openCypher (dialecto de Relate) con LIMIT (máximo 50 filas). Antes de
        ejecutarla se valida con EXPLAIN: si es de escritura, tiene errores o usa etiquetas, relaciones
        o propiedades que no existen, devuelve un mensaje para que la corrijas.

        Devuelve {"columnas", "filas", "truncado"}. Los vectores, hashes y documentos de personas salen
        omitidos o como "[hidden]".
        """
        try:
            return lector.ejecutar(consulta.ejecutar_seguro, cypher, max_filas=max_filas_cypher)
        except consulta.ConsultaRechazada as e:
            return str(e)
        except Exception as e:  # error del motor al ejecutar: el modelo puede corregir la consulta
            return f"La consulta falló al ejecutarse: {str(e).splitlines()[0]}"

    return [buscar_contratos_similares, buscar_oferentes_vinculados, buscar_vinculados_entidad,
            buscar_antecedentes_sancion, buscar_fraccionamiento, buscar_concentracion, consultar_grafo]
