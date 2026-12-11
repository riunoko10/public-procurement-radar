"""Conexión de solo lectura al grafo en un hilo dedicado.

La conexión de Relate pertenece al hilo que la abrió, y abrir el almacén completo tarda varios
segundos. Los servidores (LangGraph ejecuta las herramientas en un pool de hilos, Streamlit atiende
cada sesión en su hilo) comparten un `LectorGrafo`: la conexión se abre una vez, en su propio hilo,
y cada consulta se ejecuta ahí.
"""

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import relate

RUTA_ALMACEN = Path("datos/grafo/radar")  # directorio que escribe grafo.cargar (no versionado)
RUTA_COMPACTO = Path("datos/grafo/radar.rl")  # copia compacta versionada: `relate clone` del almacén


def ruta_por_defecto() -> Path:
    """El almacén de trabajo si existe; si no (repositorio recién clonado), la copia compacta."""
    return RUTA_ALMACEN if RUTA_ALMACEN.exists() else RUTA_COMPACTO


class LectorGrafo:
    def __init__(self, ruta: str | Path):
        self.ruta = Path(ruta)
        if not self.ruta.exists():
            raise FileNotFoundError(f"No existe el grafo en {self.ruta} (el repositorio trae {RUTA_COMPACTO}).")
        self._hilo = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lector-grafo")
        self._db = None
        self._cerrado = False
        self.aperturas = 0
        # Cerrar la conexión al salir del proceso, mientras su hilo sigue vivo: si Relate la libera
        # con el intérprete ya apagado, aborta. `threading._register_atexit` corre antes de que
        # concurrent.futures detenga sus hilos (es lo que usa el propio ThreadPoolExecutor).
        threading._register_atexit(self.cerrar)

    def _conexion(self):
        if self._db is None:
            self._db = relate.connect(str(self.ruta), read_only=True)
            self.aperturas += 1
        return self._db

    def abrir(self) -> Future:
        """Abre la conexión en segundo plano (no bloquea)."""
        return self._hilo.submit(self._conexion)

    def ejecutar(self, fn: Callable[..., Any], *args, **kwargs) -> Any:
        """Ejecuta fn(db, *args, **kwargs) en el hilo del lector y devuelve su resultado."""
        return self._hilo.submit(lambda: fn(self._conexion(), *args, **kwargs)).result()

    def cerrar(self) -> None:
        if self._cerrado:
            return
        self._cerrado = True

        def _cerrar():
            if self._db is not None:
                self._db.close()
                self._db = None

        self._hilo.submit(_cerrar).result()
        self._hilo.shutdown()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cerrar()
