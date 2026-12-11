"""Funciones puras de normalización. El documento (no el nombre) es la clave de cada nodo."""

import re
import unicodedata
from datetime import datetime

SIN_DATO = {"", "sin descripcion", "sin descripción", "no definido", "no provisto", "no aplica", "n/a"}


def solo_digitos(valor: str | None) -> str:
    return re.sub(r"\D", "", valor or "")


def quitar_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def limpiar_texto(valor: str | None) -> str:
    """Colapsa espacios; los marcadores de 'sin dato' de SECOP quedan como cadena vacía."""
    t = re.sub(r"\s+", " ", (valor or "")).strip()
    return "" if t.lower() in SIN_DATO else t


def sanear_nombre(valor: str | None) -> str:
    """Quita correos y números largos (teléfonos, cédulas) que algunos proveedores escriben en el nombre."""
    t = limpiar_texto(valor)
    t = re.sub(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", " ", t)
    t = re.sub(r"\d[\d\s().\-]{5,}\d", " ", t)  # secuencias de 7+ dígitos con separadores
    t = re.sub(r"\(\s*[-–,;/\s]*\)", " ", t)  # paréntesis que quedaron vacíos
    t = re.sub(r"\s*[-–]\s*(?=\)|$)", "", t)
    return re.sub(r"\s+", " ", t).strip(" -–,;")


_CEDULA_EN_TEXTO = re.compile(
    r"(\bC\.\s?C\.?\s*(?:No\.?|N°|#|:)?\s*|\bCC\.?\s*(?:No\.?|N°|#|:)?\s*|C[EÉ]DULAS? DE CIUDADAN[IÍ]A[^;\d]{0,30}?)"
    r"(\d[\d.]{5,}\d)",
    re.I,
)


def enmascarar_cedulas(texto: str) -> str:
    """Deja en versión parcial las cédulas de ciudadanía escritas dentro de un texto libre (objeto)."""

    def parcial(m: re.Match) -> str:
        d = solo_digitos(m.group(2))
        return m.group(1) + "*" * (len(d) - 4) + d[-4:]

    return _CEDULA_EN_TEXTO.sub(parcial, texto)


def nombre_entidad(valor: str | None) -> str:
    return limpiar_texto(valor).rstrip("*").strip()


def normalizar_nit(valor: str | None) -> str:
    """NIT sin dígito de verificación. Un NIT de 10 dígitos trae el DV al final; se quita.

    Devuelve cadena vacía si no queda un documento utilizable.
    """
    d = solo_digitos(valor)
    if len(d) == 10 and d[0] in "89":
        d = d[:-1]
    return d if d.strip("0") else ""


def es_nit_juridico(nit_normalizado: str) -> bool:
    """Heurística: las personas jurídicas tienen NIT de 9 dígitos que empieza por 8 o 9.

    Las personas naturales con NIT usan su cédula (8 o 10 dígitos, normalmente empieza por 1..7).
    """
    return len(nit_normalizado) == 9 and nit_normalizado[0] in "89"


def clave_municipio(nombre: str) -> str:
    """El conjunto no trae código DIVIPOLA; se usa el nombre sin acentos como clave."""
    return re.sub(r"[^A-Z0-9]+", "_", quitar_acentos(nombre).upper()).strip("_")


def clave_ciudad(departamento: str | None, nombre: str | None) -> str:
    """Clave de Ciudad: DEPARTAMENTO_MUNICIPIO sin acentos ('' si falta alguno de los dos).

    Incluye el departamento porque hay municipios homónimos en varios departamentos.
    """
    d, n = clave_municipio(limpiar_texto(departamento)), clave_municipio(limpiar_texto(nombre))
    return f"{d}_{n}" if d and n else ""


def a_booleano(valor: str | None) -> str:
    """'Si'/'No' de SECOP -> 'true'/'false'; cualquier otro valor -> '' (desconocido)."""
    t = quitar_acentos(limpiar_texto(valor)).lower()
    return "true" if t in ("si", "s", "true", "yes") else "false" if t in ("no", "n", "false") else ""


_SIN_CONTACTO = {"NO PROVISTO", "NO APLICA", "NO DEFINIDO", "SIN DIRECCION", "NO TIENE", "NA", "N A"}
_ABREV = {"CALLE": "CL", "CARRERA": "KR", "CRA": "KR", "CR": "KR", "AVENIDA": "AV", "AVDA": "AV",
          "DIAGONAL": "DG", "TRANSVERSAL": "TV", "KILOMETRO": "KM"}
_RELLENO = {"NO", "NRO", "NUM", "NUMERO", "N"}


def normalizar_telefono(valor: str | None) -> str:
    """Primer número válido del campo: solo dígitos, sin indicativo 57; '' si no hay uno utilizable."""
    for parte in re.split(r"[/,;]|\s-\s|\s+y\s+", valor or ""):
        d = solo_digitos(parte)
        if d.startswith("0057"):
            d = d[4:]
        if len(d) == 12 and d.startswith("57"):
            d = d[2:]
        if 7 <= len(d) <= 10 and len(set(d)) > 2 and d not in ("1234567", "12345678", "1234567890"):
            return d
    return ""


def normalizar_correo(valor: str | None) -> str:
    c = (valor or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)+", c):
        return ""
    local = c.split("@")[0]
    return "" if local in {"no", "na", "notiene", "ninguno", "sincorreo", "noaplica"} else c


def normalizar_direccion(valor: str | None) -> str:
    t = re.sub(r"[^A-Z0-9]+", " ", quitar_acentos(valor or "").upper()).strip()
    if t in _SIN_CONTACTO or len(t) < 6 or not re.search(r"\d", t):
        return ""
    palabras = [_ABREV.get(p, p) for p in t.split() if p not in _RELLENO]
    return " ".join(palabras)


# Búsqueda de texto completo en Relate: el índice solo pasa a minúsculas y separa palabras; no
# quita acentos, no reduce plurales y no descarta palabras vacías. Por eso se indexa una copia
# del objeto sin acentos y a la consulta se le quitan las palabras vacías.
PALABRAS_VACIAS = frozenset(
    "a al con de del e el en la las lo los o para por que se su sus u un una y".split()
)


def texto_busqueda(texto: str | None) -> str:
    """Copia del texto sin acentos, en minúsculas y solo con letras y dígitos (se indexa)."""
    return re.sub(r"[^a-z0-9]+", " ", quitar_acentos(texto or "").lower()).strip()


def consulta_texto_completo(texto: str | None) -> str:
    """Consulta para el índice de texto completo: misma normalización y sin palabras vacías.

    Al quedar en minúsculas y sin signos, AND/OR/NOT, comillas o 'campo:' del usuario dejan de
    ser operadores y se buscan como palabras.
    """
    return " ".join(p for p in texto_busqueda(texto).split() if p not in PALABRAS_VACIAS)


def a_numero(valor: str | None) -> float | None:
    try:
        n = float(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return int(n) if n == int(n) else n


def a_fecha_iso(valor: str | None) -> str:
    """'2024-03-01T09:19:52.795' -> '2024-03-01'. Cadena vacía si no es una fecha válida."""
    if not valor:
        return ""
    try:
        return datetime.fromisoformat(valor[:19]).date().isoformat()
    except ValueError:
        return ""
