"""Resolver entidades y proveedores por parte del nombre."""

import pytest

from agente import herramientas
from grafo import nombres


@pytest.mark.parametrize("consulta, nombre, esperado", [
    ("Zipaquirá", "ALCALDIA MUNICIPIO DE ZIPAQUIRA", True),     # sin acentos ni mayúsculas
    ("zipa", "ALCALDIA MUNICIPIO DE ZIPAQUIRA", True),          # comienzo de palabra
    ("quira", "ALCALDIA MUNICIPIO DE ZIPAQUIRA", False),        # no a mitad de palabra
    ("alcaldía de Zipaquirá", "CONCEJO MUNICIPAL DE ZIPAQUIRA", False),  # todas las palabras
    ("seguros del estado", "SEGUROS DE VIDA DEL ESTADO S.A.", True),     # sin importar el orden ni las vacías
    ("GPR", "GPR CONSTRUCTORA INGENIERÍA & ARQUITECTURA S.A.S", True),
    ("de la", "MUNICIPIO DE LA CALERA", False),                 # solo palabras vacías: nada
])
def test_coincide(consulta, nombre, esperado):
    assert nombres.coincide(consulta, nombre) is esperado


def test_buscar_en_el_grafo(lector_alertas):
    encontrados = lector_alertas.ejecutar(nombres.buscar, "Supplier", "proveedor p1")
    assert [f["nit"] for f in encontrados][:2] == ["P1", "P10"]  # los más cortos primero
    assert {f["nit"] for f in encontrados} == {"P1"} | {f"P1{i}" for i in range(7)}
    assert lector_alertas.ejecutar(nombres.buscar, "Agency", "entidad e2") == [{"nit": "E2", "nombre": "Entidad E2"}]


def test_resolver_nit_manda_vacio_y_demasiados(lector_alertas):
    assert herramientas.resolver(lector_alertas, "Agency", " E1 ", "otra") == (["E1"], [])
    assert herramientas.resolver(lector_alertas, "Agency", "", "") == (None, [])
    with pytest.raises(herramientas.FiltroInvalido, match="ninguna entidad"):
        herramientas.resolver(lector_alertas, "Agency", "", "Girardot")
    with pytest.raises(herramientas.FiltroInvalido, match="ningún proveedor"):
        herramientas.resolver(lector_alertas, "Supplier", "", "Girardot")
    with pytest.raises(herramientas.FiltroInvalido, match=r"coincide con \d+ nombres"):
        herramientas.resolver(lector_alertas, "Supplier", "", "proveedor", maximo=3)
