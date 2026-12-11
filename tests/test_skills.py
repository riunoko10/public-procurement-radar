"""Contrato entre skills, herramientas y vistas: una skill por herramienta y vistas que la interfaz sabe pintar."""

import sys
from pathlib import Path

import pytest

from agente import agente, catalogo, herramientas

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streamlit"))
import vistas  # noqa: E402

ENCABEZADO = """---
name: {nombre}
description: Prueba.
metadata:
  include_tools: {herramientas}
---
Cuerpo.
"""


def crear_skill(raiz: Path, carpeta: str, nombre: str | None = None, herramientas_="h1", tipo="tabla") -> Path:
    d = raiz / carpeta
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(ENCABEZADO.format(nombre=nombre or carpeta, herramientas=herramientas_),
                                encoding="utf-8")
    (d / "vista.toml").write_text(f'tipo = "{tipo}"\ncolumnas = []\n', encoding="utf-8")
    return d


def test_cada_herramienta_tiene_exactamente_una_skill(lector):
    nombres = {t.name for t in herramientas.crear_herramientas(lector)}
    assert nombres == herramientas.NOMBRES
    assert set(catalogo.cargar()) == nombres


def test_la_interfaz_sabe_pintar_cada_tipo_de_vista():
    assert catalogo.TIPOS_VISTA == set(vistas.RENDERIZADORES)
    assert {s.vista["tipo"] for s in catalogo.cargar().values()} <= set(vistas.RENDERIZADORES)


def test_las_columnas_de_la_busqueda_existen_en_su_resultado(lector):
    buscar = next(t for t in herramientas.crear_herramientas(lector) if t.name == "buscar_contratos_similares")
    fila = buscar.invoke({"contrato_id": "C1", "k": 1})[0]
    vista = catalogo.cargar()["buscar_contratos_similares"].vista
    assert [c["campo"] for c in vista["columnas"] if c["campo"] not in fila] == []


def test_las_skills_se_siembran_en_el_sistema_de_archivos_virtual():
    archivos = agente.archivos_iniciales()
    assert "/skills/busqueda-contratos/SKILL.md" in archivos
    assert agente.RUTA_MEMORIA in archivos


@pytest.mark.parametrize("args, error", [
    ({"nombre": "otra"}, "igual a la carpeta"),
    ({"herramientas_": "h1 h2"}, "exactamente una herramienta"),
    ({"tipo": "pastel"}, "tipo desconocido"),
])
def test_skill_mal_formada(tmp_path, args, error):
    crear_skill(tmp_path, "mi-skill", **args)
    with pytest.raises(ValueError, match=error):
        catalogo.cargar(tmp_path)


def test_una_herramienta_no_puede_tener_dos_skills(tmp_path):
    crear_skill(tmp_path, "skill-a")
    crear_skill(tmp_path, "skill-b")
    with pytest.raises(ValueError, match="dos skills"):
        catalogo.cargar(tmp_path)


def test_las_columnas_de_oferentes_existen_en_su_ficha(lector_alertas):
    oferentes = next(t for t in herramientas.crear_herramientas(lector_alertas) if t.name == "buscar_oferentes_vinculados")
    vista = catalogo.cargar()["buscar_oferentes_vinculados"].vista
    fila = oferentes.invoke({})["fichas"][0][vista["filas"]][0]
    assert [c["campo"] for c in vista["columnas"] if c["campo"] not in fila] == []
    # Hay plantilla para cada tipo de vínculo que tiene fuerza en configuracion.toml.
    from grafo.configuracion import cargar as cargar_configuracion
    assert set(vista["frases"]["vinculos"]) == set(cargar_configuracion()["senales"]["fuerza"])
    # "Ver conexiones": hay subgrafo para la señal que devuelve la herramienta.
    from grafo import visualizar
    assert vista["conexiones"]["etiqueta"] and oferentes.invoke({})["senal"] in visualizar.SUBGRAFOS


VISTA_OFERENTES = catalogo.cargar()["buscar_oferentes_vinculados"].vista


def _ficha(vinculos, ganados=(0, 0), n=1):
    return {"proveedores": [{"nit": "1", "nombre": "A SAS", "ganados": ganados[0]},
                            {"nit": "2", "nombre": "B SAS", "ganados": ganados[1]}],
            "vinculos": vinculos, "n_procesos": n}


def test_frase_de_plantilla():
    correo = {"tipo": "email", "valor_parcial": "a***@x.co"}
    telefono = {"tipo": "phone", "valor_parcial": "300***12"}
    assert vistas.frase(_ficha([correo]), VISTA_OFERENTES) == (
        "A SAS and B SAS bid on 1 tender together and registered the same email (a***@x.co)."
        " Neither of them won those tenders.")
    assert vistas.frase(_ficha([correo, telefono], ganados=(4, 4), n=8), VISTA_OFERENTES) == (
        "A SAS and B SAS bid on 8 tenders together and registered the same email (a***@x.co) and the same"
        " phone number (300***12). Of those tenders, A SAS won 4 and B SAS won 4.")
    rep = {"tipo": "representative", "nombre": "Ana Pérez", "documento_parcial": "12***89"}
    assert "the same legal representative (Ana Pérez, ID 12***89)" in vistas.frase(_ficha([rep], (0, 1)), VISTA_OFERENTES)
    assert vistas.frase(_ficha([rep], (0, 1)), VISTA_OFERENTES).endswith("Of those tenders, B SAS won 1.")


def test_escapar_markdown():
    assert vistas.escapar("a***@x.co $5 [x]") == r"a\*\*\*@x.co \$5 \[x\]"


def test_nada_de_acusaciones_en_las_plantillas():
    texto = str(VISTA_OFERENTES).lower()
    for palabra in ("colusión", "fraude", "corrupción", "delito", "sancionado activo", "riesgo",
                    "collusion", "fraud", "corruption", "crime", "sanctioned", "risk"):
        assert palabra not in texto


# Herramientas de señal con vista de ficha: columnas, plantillas de vínculo y subgrafo.
FICHAS = ["buscar_vinculados_entidad", "buscar_antecedentes_sancion", "buscar_fraccionamiento",
          "buscar_concentracion"]


@pytest.mark.parametrize("nombre", FICHAS)
def test_las_columnas_de_cada_ficha_existen_en_su_resultado(lector_alertas, nombre):
    from grafo import visualizar
    from grafo.configuracion import cargar as cargar_configuracion

    herramienta = next(t for t in herramientas.crear_herramientas(lector_alertas) if t.name == nombre)
    vista = catalogo.cargar()[nombre].vista
    r = herramienta.invoke({})
    fila = r["fichas"][0][vista["filas"]][0]
    assert [c["campo"] for c in vista["columnas"] if c["campo"] not in fila] == []
    vistas.frase(r["fichas"][0], vista, r["senal"])  # hay constructor de frase y sus plantillas existen
    if "vinculos" in vista.get("frases", {}):
        assert set(vista["frases"]["vinculos"]) == set(cargar_configuracion()["senales"]["fuerza"])
    if "conexiones" in vista:
        assert r["senal"] in visualizar.SUBGRAFOS


def test_frase_de_vinculados_en_entidad():
    vista = catalogo.cargar()["buscar_vinculados_entidad"].vista
    ficha = {"proveedores": [{"nombre": "A SAS"}, {"nombre": "B SAS"}],
             "vinculos": [{"tipo": "phone", "valor_parcial": "300***12"}],
             "entidades": ["E1", "E2", "E3", "E4"], "n_entidades": 5, "n_contratos": 9}
    assert vistas.frase(ficha, vista, "vinculados_entidad") == (
        "A SAS and B SAS registered the same phone number (300***12), and both hold contracts with E1, E2, E3"
        " and 2 more: 9 contracts in total.")


def test_nada_de_acusaciones_en_ninguna_skill():
    for skill in catalogo.cargar().values():
        texto = (skill.texto + str(skill.vista)).lower()
        for palabra in ("colusión", "fraude", "corrupción", "delito", "sancionado activo",
                        "collusion", "fraud", "corruption", "crime", "sanctioned"):
            assert palabra not in texto, (skill.nombre, palabra)


def test_frase_y_encabezado_de_antecedente():
    vista = catalogo.cargar()["buscar_antecedentes_sancion"].vista
    ficha = {"proveedor": {"nombre": "A SAS"}, "fecha_sancion": "2020-01-01", "anios": 5.2, "n_contratos": 2,
             "valor_total": 1234567.8, "sanciones": [{"fecha": "2020-01-01", "valor": 2000000},
                                                     {"fecha": "2016-05-01", "valor": 0}]}
    assert vistas.frase(ficha, vista, "antecedente_sancion") == (
        "A SAS has 2 prior sanction records in SECOP I (final on 2020-01-01, COP 2,000,000 and final on"
        " 2016-05-01, COP 0) and signed 2 contracts afterwards, for COP 1,234,568 in total. The first one came"
        " 5.2 years after the sanction of 2020-01-01.")
    assert vista["encabezado"]["etiqueta"].format(**ficha) == "Prior sanction record from 2020-01-01"
    assert "sancionado" not in str(vista).lower().replace("antecedente de sanción", "")


def test_frase_de_fraccionamiento_y_columnas_del_grafico(lector_alertas):
    vista = catalogo.cargar()["buscar_fraccionamiento"].vista
    herramienta = next(t for t in herramientas.crear_herramientas(lector_alertas) if t.name == "buscar_fraccionamiento")
    f = herramienta.invoke({})["fichas"][0]
    assert vistas.frase(f, vista, "fraccionamiento") == (
        "Entidad E1 signed 3 contracts for very similar purposes with Proveedor F1 between 2025-02-01 and"
        " 2025-03-01 (28 days), for COP 60 in total. Procurement method: Mínima cuantía.")
    assert vista["encabezado"]["etiqueta"].format(**f) == "3 similar contracts in 28 days"
    assert [t["campo"] for t in vista["grafico"]["tooltip"] if t["campo"] not in f["contratos"][0]] == []


def test_frase_y_encabezado_de_concentracion():
    vista = catalogo.cargar()["buscar_concentracion"].vista
    ficha = {"proveedor": {"nombre": "A SAS"}, "entidad": {"nombre": "Alcaldía X"}, "porcentaje": 53.7,
             "valor": 5200000000, "valor_entidad": 9683000000, "n_contratos": 1, "n_contratos_entidad": 65}
    assert vistas.frase(ficha, vista, "concentracion") == (
        "A SAS received 53.7 % of what Alcaldía X contracted with companies in 2025: COP 5,200,000,000"
        " of COP 9,683,000,000, in 1 of its 65 contracts. All of it comes from a single contract.")
    assert vista["encabezado"]["etiqueta"].format(**ficha) == "54 % of the agency's spending"
