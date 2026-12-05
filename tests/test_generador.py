"""Pruebas del generador de matrícula sintética (10.000 registros)."""

import hashlib
import json

import pytest

from generador.generar_matricula import ENCABEZADO, generar, leer_catalogo

FILAS = 10_000


def _hash(ruta) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def generado(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("landing")
    salida = carpeta / "matricula.csv"
    resumen = generar(FILAS, 42, salida)
    lineas = salida.read_text(encoding="utf-8").split("\n")
    assert lineas[-1] == ""  # termina en salto de línea
    return salida, resumen, lineas[:-1]


def test_misma_semilla_mismo_archivo(tmp_path, generado):
    salida, _, _ = generado
    otra = tmp_path / "a" / "matricula.csv"
    generar(FILAS, 42, otra)
    assert _hash(otra) == _hash(salida)


def test_otra_semilla_otro_archivo(tmp_path, generado):
    salida, _, _ = generado
    otra = tmp_path / "b" / "matricula.csv"
    generar(FILAS, 7, otra)
    assert _hash(otra) != _hash(salida)


def test_sin_crlf(generado):
    salida, _, _ = generado
    assert b"\r" not in salida.read_bytes()


def test_encabezado_y_campos(generado):
    _, _, lineas = generado
    assert lineas[0].split(";") == ENCABEZADO
    for linea in lineas[1:]:
        if linea:
            assert linea.count(";") + 1 in (15, 16)


def test_porcentajes_en_rango(generado):
    _, resumen, _ = generado
    assert 0.005 <= resumen["duplicados_esperados"] / FILAS <= 0.015
    assert 0.0 < resumen["lineas_vacias"] / FILAS <= 0.003
    truncadas = resumen["estructuras_invalidas"] - resumen["lineas_vacias"]
    assert 0.002 <= truncadas / FILAS <= 0.008
    assert 0.06 <= resumen["registros_mutados"] / FILAS <= 0.08
    assert 0.03 <= resumen["tasa_rechazo_esperada"] <= 0.08


def test_resumen_coincide_con_archivo(generado):
    salida, resumen, lineas = generado
    cuerpo = lineas[1:]
    assert len(cuerpo) == resumen["lineas_totales"]
    assert sum(1 for x in cuerpo if x == "") == resumen["lineas_vacias"]
    assert sum(1 for x in cuerpo if x) == resumen["lineas_no_vacias"]
    truncadas = sum(1 for x in cuerpo if x and x.count(";") == 14)
    duplicados = sum(1 for a, b in zip(cuerpo, cuerpo[1:], strict=False) if a and a == b)
    # truncadas incluye los duplicados de líneas truncadas
    assert truncadas >= resumen["estructuras_invalidas"] - resumen["lineas_vacias"]
    assert duplicados == resumen["duplicados_esperados"]
    assert sum(resumen["mutaciones"].values()) == resumen["registros_mutados"]
    assert resumen["filas_registros"] == FILAS
    en_disco = json.loads((salida.parent / "_resumen.json").read_text(encoding="utf-8"))
    assert en_disco == resumen


def test_carreras_del_seed(generado):
    _, _, lineas = generado
    carreras = {c for _, c in leer_catalogo()}
    for linea in lineas[1:]:
        campos = linea.split(";")
        if len(campos) >= 9:
            normalizada = " ".join(campos[8].split()).upper()
            assert normalizada in carreras


def test_catalogo_20_carreras_9_facultades():
    catalogo = leer_catalogo()
    assert len({c for _, c in catalogo}) == 20
    assert len({f for f, _ in catalogo}) == 9
