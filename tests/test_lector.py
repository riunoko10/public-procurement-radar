from grafo import lector


def test_ruta_por_defecto_usa_el_almacen_si_existe_y_si_no_la_copia_compacta(tmp_path, monkeypatch):
    almacen, compacto = tmp_path / "radar", tmp_path / "radar.rl"
    monkeypatch.setattr(lector, "RUTA_ALMACEN", almacen)
    monkeypatch.setattr(lector, "RUTA_COMPACTO", compacto)
    assert lector.ruta_por_defecto() == compacto  # repositorio recién clonado
    almacen.mkdir()
    assert lector.ruta_por_defecto() == almacen  # tras grafo.cargar
