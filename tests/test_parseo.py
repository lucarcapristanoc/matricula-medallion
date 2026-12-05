"""Pruebas de parsear_contenido, equivalente Python de stg_matricula."""

from ingesta.cargar_bronze import CAMPOS, parsear_contenido

LINEA = (
    "MAT00000001;EST00000001;12345678;JUAN CARLOS;GARCIA QUISPE;M;15/03/2001;MEDICINA;"
    "ENFERMERIA;3;2026-I;20;15.50;MATRICULADO;10/02/2026;1250.50"
)


def test_linea_valida_16_campos():
    r = parsear_contenido(LINEA)
    assert r["num_campos"] == 16
    assert r["id_matricula"] == "MAT00000001"
    assert r["monto_pago"] == "1250.50"
    assert list(r)[:16] == CAMPOS


def test_linea_truncada_15_campos():
    truncada = LINEA.rsplit(";", 1)[0]
    r = parsear_contenido(truncada)
    assert r["num_campos"] == 15
    assert r["fecha_matricula"] == "10/02/2026"
    assert r["monto_pago"] == ""  # SPLIT_PART fuera de rango devuelve ''


def test_linea_vacia():
    r = parsear_contenido("")
    assert r["num_campos"] == 1
    assert r["id_matricula"] == ""
    assert all(r[c] == "" for c in CAMPOS)


def test_nulo():
    r = parsear_contenido(None)
    assert r["num_campos"] == 0
    assert all(r[c] is None for c in CAMPOS)


def test_espacios_se_recortan():
    linea = LINEA.replace("JUAN CARLOS", "  JUAN   CARLOS  ").replace("MATRICULADO", "RETIRADO ")
    r = parsear_contenido(linea)
    assert r["nombres"] == "JUAN   CARLOS"  # TRIM solo en los extremos
    assert r["estado"] == "RETIRADO"


def test_campo_vacio_intermedio():
    linea = LINEA.replace(";12345678;", ";;")
    r = parsear_contenido(linea)
    assert r["num_campos"] == 16
    assert r["dni"] == ""
    assert r["nombres"] == "JUAN CARLOS"
