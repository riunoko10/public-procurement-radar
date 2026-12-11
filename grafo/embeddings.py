"""Embeddings de OpenAI para el objeto de los contratos.

Lo ÚNICO que se envía a OpenAI y se vectoriza es el texto de `objeto_del_contrato`
(`Contract.description`), sin prefijos ni otros campos, y el texto de las búsquedas libres.

- Modelo: text-embedding-3-small. La API devuelve 1536 dimensiones y así se guardan en la caché;
  al grafo van reducidos a `DIM` (768): los primeros `DIM` valores, renormalizados a norma 1, como
  indica la guía de OpenAI. Comprobado (2026-12-06): coincide con pedir `dimensions=768` a la API
  (coseno >= 0.9995, ruido propio de la API). Reduce a la mitad el tamaño de los vectores del grafo
  y permite cambiar `DIM` sin volver a pagar.
- Caché en disco por hash del texto: los objetos repetidos se envían una sola vez y una recarga
  no vuelve a llamar a la API.
- La clave se lee de OPENAI_API_KEY (entorno o archivo .env). Nunca se imprime. Sin clave, solo
  se devuelven los vectores que ya estén en la caché.

API verificada en https://developers.openai.com/api/docs/guides/embeddings
"""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MODELO = "text-embedding-3-small"
DIM_MODELO = 1536  # lo que devuelve la API y guarda la caché
DIM = 768  # lo que se guarda en el grafo y se usa en las búsquedas
LOTE = 256
PRECIO_USD_POR_MILLON_TOKENS = 0.02  # aproximado; ver la página de precios de OpenAI
RUTA_CACHE = Path("datos/crudo") / f"embeddings_cache_{MODELO}.npz"
RUTA_ENV = Path(".env")


@dataclass
class Uso:
    textos: int = 0  # textos distintos pedidos
    en_cache: int = 0
    llamadas: int = 0
    tokens: int = 0
    sin_vector: int = 0  # faltantes por no haber clave

    @property
    def costo_usd(self) -> float:
        return self.tokens * PRECIO_USD_POR_MILLON_TOKENS / 1_000_000

    def __str__(self) -> str:
        return (f"{self.textos} textos distintos, {self.en_cache} en caché, {self.llamadas} llamadas a OpenAI, "
                f"{self.tokens} tokens (~{self.costo_usd:.4f} USD), {self.sin_vector} sin vector")


def clave_api(variable: str = "OPENAI_API_KEY") -> str | None:
    """Clave del entorno o de .env (formato NOMBRE=valor). No se registra en ningún lado."""
    clave = os.environ.get(variable)
    if clave:
        return clave.strip()
    if RUTA_ENV.exists():
        for linea in RUTA_ENV.read_text(encoding="utf-8-sig").splitlines():
            nombre, sep, valor = linea.strip().removeprefix("export ").partition("=")
            if sep and nombre.strip() == variable:
                return valor.strip().strip("'\"") or None
    return None


def crear_cliente():
    clave = clave_api()
    if not clave:
        return None
    from openai import OpenAI

    return OpenAI(api_key=clave, max_retries=5, timeout=120)  # el SDK reintenta con espera exponencial


def _hash(texto: str) -> str:
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def _leer_cache(ruta: Path) -> dict[str, np.ndarray]:
    if not ruta.exists():
        return {}
    with np.load(ruta) as z:
        return dict(zip(z["claves"].tolist(), z["vectores"]))


def _guardar_cache(ruta: Path, cache: dict[str, np.ndarray]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix(".tmp.npz")
    np.savez(temporal, claves=np.array(list(cache), dtype="U40"),
             vectores=np.array(list(cache.values()), dtype=np.float32).reshape(-1, DIM_MODELO))
    temporal.replace(ruta)


def reducir(vector: np.ndarray) -> np.ndarray:
    """Primeros `DIM` valores del vector completo, renormalizados a norma 1 y redondeados a float16.

    El redondeo es por el tamaño del grafo: Relate guarda cada número del vector como texto
    (repr de float64 del float32, ~20 caracteres). Un valor exacto en float16 se escribe corto y
    se comprime mejor: el grafo compacto baja de 133 MB a ~72 MB. El coseno cambia en ~1e-4.
    """
    corto = np.asarray(vector, dtype=np.float32)[:DIM]
    norma = float(np.linalg.norm(corto))
    corto = corto / norma if norma else corto
    return corto.astype(np.float16).astype(np.float32)


def codificar(textos, cliente=None, ruta_cache: Path | None = None) -> tuple[dict[str, list[float]], Uso]:
    """Devuelve {texto: vector de `DIM` dimensiones} para los textos no vacíos y el uso de la API.

    `cliente` permite inyectar un cliente (pruebas). Si no hay cliente ni clave, los textos que
    no estén en la caché quedan fuera del resultado.
    """
    ruta_cache = ruta_cache or RUTA_CACHE
    unicos = list(dict.fromkeys(t for t in textos if t and t.strip()))
    cache = _leer_cache(ruta_cache)
    uso = Uso(textos=len(unicos))
    faltan = [t for t in unicos if _hash(t) not in cache]
    uso.en_cache = len(unicos) - len(faltan)

    if faltan:
        cliente = cliente or crear_cliente()
        if cliente is None:
            uso.sin_vector = len(faltan)
        else:
            for i in range(0, len(faltan), LOTE):
                lote = faltan[i : i + LOTE]
                respuesta = cliente.embeddings.create(input=lote, model=MODELO)
                uso.llamadas += 1
                uso.tokens += respuesta.usage.total_tokens
                for texto, dato in zip(lote, sorted(respuesta.data, key=lambda d: d.index)):
                    cache[_hash(texto)] = np.asarray(dato.embedding, dtype=np.float32)
                if uso.llamadas % 20 == 0:
                    _guardar_cache(ruta_cache, cache)  # no perder lo pagado si se interrumpe
            _guardar_cache(ruta_cache, cache)

    resultado = {t: reducir(cache[_hash(t)]).tolist() for t in unicos if _hash(t) in cache}
    return resultado, uso
