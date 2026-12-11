"""Chat de consola con el agente del radar.

Uso:
    uv run python -m agente.chat [--grafo datos/grafo/radar.rl]

Comandos: /nuevo abre otro hilo (la conversación anterior queda fuera de contexto); salir termina.
Requiere OPENAI_API_KEY en el entorno o en .env; el modelo sale de OPENIA_LLM_MODEL
(o de configuracion.toml [agente]).
"""

import argparse
import uuid
from pathlib import Path

from agente.agente import RUTA_GRAFO, crear_agente, modelo_openai, preguntar
from grafo.lector import LectorGrafo


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grafo", type=Path, default=RUTA_GRAFO)
    a = ap.parse_args()
    try:
        modelo = modelo_openai()
        lector = LectorGrafo(a.grafo)
    except (RuntimeError, FileNotFoundError) as e:
        raise SystemExit(str(e))
    lector.abrir()  # en segundo plano: la primera búsqueda espera si aún no termina
    agente = crear_agente(modelo, lector=lector)
    hilo = uuid.uuid4().hex
    print("Radar de contratación pública. Escribe tu pregunta (/nuevo: otro hilo, salir: terminar).")
    try:
        while True:
            try:
                texto = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not texto:
                continue
            if texto.lower() in {"salir", "exit", "quit"}:
                break
            if texto == "/nuevo":
                hilo = uuid.uuid4().hex
                print("Hilo nuevo: la conversación anterior ya no está en contexto.")
                continue
            print("\n" + preguntar(agente, texto, hilo))
    finally:
        lector.cerrar()


if __name__ == "__main__":
    main()
