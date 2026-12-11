from ingesta.normalizar import (
    a_fecha_iso,
    a_numero,
    clave_municipio,
    es_nit_juridico,
    limpiar_texto,
    nombre_entidad,
    normalizar_nit,
)


def test_normalizar_nit_quita_puntos_y_digito_de_verificacion():
    assert normalizar_nit("830.124.734") == "830124734"
    assert normalizar_nit("8300675530") == "830067553"  # 10 dígitos: el último es el DV
    assert normalizar_nit("0000000000") == ""
    assert normalizar_nit(None) == ""


def test_nit_con_guion_y_dv():
    assert normalizar_nit("900624063-1") == "900624063"


def test_es_nit_juridico():
    assert es_nit_juridico("830124734")
    assert es_nit_juridico("900624063")
    assert not es_nit_juridico("1073691758")  # cédula
    assert not es_nit_juridico("53890403")
    assert not es_nit_juridico("")


def test_texto_sin_dato():
    assert limpiar_texto("  Sin   Descripcion ") == ""
    assert limpiar_texto("  JUAN   PEREZ ") == "JUAN PEREZ"
    assert nombre_entidad("ESE MUNICIPAL DE SOACHA*") == "ESE MUNICIPAL DE SOACHA"


def test_numeros_y_fechas():
    assert a_numero("34400000") == 34400000
    assert a_numero("12.5") == 12.5
    assert a_numero("") is None
    assert a_fecha_iso("2024-03-01T09:19:52.795") == "2024-03-01"
    assert a_fecha_iso("basura") == ""


def test_clave_municipio():
    assert clave_municipio("Zipaquirá") == "ZIPAQUIRA"
    assert clave_municipio("El Colegio") == "EL_COLEGIO"


def test_clave_ciudad_incluye_departamento():
    from ingesta.normalizar import a_booleano, clave_ciudad

    assert clave_ciudad("Cundinamarca", "Fusagasugá") == "CUNDINAMARCA_FUSAGASUGA"
    assert clave_ciudad("Boyacá", "Sutatausa") != clave_ciudad("Cundinamarca", "Sutatausa")
    assert clave_ciudad("", "Soacha") == ""
    assert (a_booleano("Si"), a_booleano("No"), a_booleano("No Definido")) == ("true", "false", "")
