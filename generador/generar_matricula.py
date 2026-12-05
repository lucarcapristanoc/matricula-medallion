"""Generador reproducible de matrícula universitaria sintética con basura intencional.

Escribe en streaming un CSV separado por ';' con 16 columnas (nombres del sistema fuente)
y un archivo `_resumen.json` con los conteos esperados, que la ingesta y el monitoreo usan
para comparar.

Uso:
    python -m generador.generar_matricula --filas 1000000 --semilla 42 \
        --salida data/landing/matricula.csv
"""

import argparse
import csv
import datetime as dt
import json
import random
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RUTA_SEED = RAIZ / "transformaciones" / "seeds" / "ref_carrera.csv"
SALIDA_DEFECTO = "data/landing/matricula.csv"

ENCABEZADO = [
    "ID_MATRICULA",
    "COD_ESTUDIANTE",
    "DNI",
    "NOMBRES",
    "APELLIDOS",
    "SEXO",
    "FECHA_NACIMIENTO",
    "FACULTAD",
    "CARRERA",
    "SEMESTRE",
    "CICLO",
    "CREDITOS",
    "PROMEDIO",
    "ESTADO",
    "FECHA_MATRICULA",
    "MONTO_PAGO",
]

# Índices de columnas
I_NOMBRES, I_APELLIDOS, I_SEXO, I_FNAC = 3, 4, 5, 6
I_CARRERA, I_SEMESTRE, I_CREDITOS, I_PROMEDIO = 8, 9, 11, 12
I_ESTADO, I_FMAT, I_MONTO, I_DNI = 13, 14, 15, 2

PCT_MUTACION = 0.07
PCT_DUPLICADO = 0.01
PCT_TRUNCADA = 0.005
PCT_VACIA = 0.001

NOMBRES = [
    "JUAN",
    "CARLOS",
    "LUIS",
    "JOSE",
    "JORGE",
    "MIGUEL",
    "PEDRO",
    "DIEGO",
    "ANDRES",
    "RICARDO",
    "MARIA",
    "ROSA",
    "ANA",
    "CARMEN",
    "LUCIA",
    "SOFIA",
    "VALERIA",
    "CAMILA",
    "ELENA",
    "PATRICIA",
]
APELLIDOS = [
    "GARCIA",
    "RODRIGUEZ",
    "QUISPE",
    "FLORES",
    "SANCHEZ",
    "RAMIREZ",
    "TORRES",
    "MAMANI",
    "VASQUEZ",
    "CASTILLO",
    "ROJAS",
    "MENDOZA",
    "HUAMAN",
    "CHAVEZ",
    "DIAZ",
    "GUTIERREZ",
    "CONDORI",
    "PAREDES",
    "SALAZAR",
    "VARGAS",
]

# Variantes por tipo de mutación: (nombre_variante, es_rechazo)
# Las mutaciones de nombre y carrera son siempre recuperables en SILVER.
VARIANTES = {
    "nombre": [
        ("mayusculas", False),
        ("minusculas", False),
        ("espacios", False),
        ("titulo", False),
    ],
    "carrera": [
        ("mayusculas", False),
        ("minusculas", False),
        ("espacios", False),
        ("titulo", False),
    ],
    "estado": [
        ("matriculado", False),
        ("RETIRADO ", False),
        ("M", True),
        ("Activo", True),
        ("??", True),
        ("", True),
    ],
    "sexo": [("m", False), ("f", False), ("X", True), ("", True)],
    "dni": [("", True), ("corto", True), ("letras", True)],
    "fecha_nacimiento": [("iso", False), ("31/02/2003", True), ("", True), ("03-07-2002", True)],
    "fecha_matricula": [("iso", False), ("32/03/2026", True), ("", True)],
    "promedio": [("15,5", False), ("25.0", True), ("-3", True), ("", True), ("n/a", True)],
    "creditos": [("-4", True), ("999", True), ("veinte", True), ("", True)],
    "semestre": [("0", True), ("15", True), ("III", True), ("", True)],
    "monto": [("S/ 1250", True), ("-80.00", True), ("", True), ("1,250.50", True)],
}
TIPOS_MUTACION = list(VARIANTES)


def leer_catalogo(ruta: Path = RUTA_SEED) -> list[tuple[str, str]]:
    """Lee el seed ref_carrera.csv y devuelve [(facultad, carrera)]."""
    with open(ruta, encoding="utf-8", newline="") as f:
        return [(fila["facultad"], fila["carrera"]) for fila in csv.DictReader(f)]


def _rango_fechas(inicio: dt.date, fin: dt.date) -> list[dt.date]:
    return [inicio + dt.timedelta(days=d) for d in range((fin - inicio).days + 1)]


def _texto(valor: str, variante: str, rng) -> str:
    """Aplica una variante de formato de texto recuperable."""
    if variante == "mayusculas":
        return valor.upper()
    if variante == "minusculas":
        return valor.lower()
    if variante == "titulo":
        return valor.title()
    # espacios extra: al inicio, al final y dobles entre palabras
    return "  " + valor.replace(" ", "   ") + " " * rng.randint(1, 3)


def _mutar(campos: list[str], tipo: str, variante: str, rng, fnac: dt.date, fmat: dt.date) -> None:
    """Aplica una mutación en el lugar sobre la lista de campos."""
    if tipo == "nombre":
        campos[I_NOMBRES] = _texto(campos[I_NOMBRES], variante, rng)
        campos[I_APELLIDOS] = _texto(campos[I_APELLIDOS], variante, rng)
    elif tipo == "carrera":
        campos[I_CARRERA] = _texto(campos[I_CARRERA], variante, rng)
    elif tipo == "estado":
        campos[I_ESTADO] = variante
    elif tipo == "sexo":
        campos[I_SEXO] = variante if variante in ("X", "") else campos[I_SEXO].lower()
    elif tipo == "dni":
        if variante == "corto":
            campos[I_DNI] = campos[I_DNI][: rng.randint(5, 7)]
        elif variante == "letras":
            campos[I_DNI] = campos[I_DNI][:4] + "AB" + campos[I_DNI][6:]
        else:
            campos[I_DNI] = ""
    elif tipo == "fecha_nacimiento":
        campos[I_FNAC] = fnac.isoformat() if variante == "iso" else variante
    elif tipo == "fecha_matricula":
        campos[I_FMAT] = fmat.isoformat() if variante == "iso" else variante
    elif tipo == "promedio":
        campos[I_PROMEDIO] = variante
    elif tipo == "creditos":
        campos[I_CREDITOS] = variante
    elif tipo == "semestre":
        campos[I_SEMESTRE] = variante
    elif tipo == "monto":
        campos[I_MONTO] = variante


def generar(filas: int, semilla: int, salida: str | Path) -> dict:
    """Genera el CSV y `_resumen.json` en la misma carpeta. Devuelve el resumen."""
    inicio = time.perf_counter()
    rng = random.Random(semilla)
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)

    catalogo = leer_catalogo()
    fechas_nac = _rango_fechas(dt.date(1975, 1, 1), dt.date(2008, 12, 31))
    fechas_mat = _rango_fechas(dt.date(2026, 1, 5), dt.date(2026, 3, 31))
    txt_nac = [f.strftime("%d/%m/%Y") for f in fechas_nac]
    txt_mat = [f.strftime("%d/%m/%Y") for f in fechas_mat]
    n_nac, n_mat, n_cat = len(fechas_nac), len(fechas_mat), len(catalogo)

    lineas_totales = lineas_vacias = duplicados = truncadas = 0
    mutados = 0
    invalidas = 0
    conteo_mut = {t: 0 for t in TIPOS_MUTACION}

    random_ = rng.random
    randint = rng.randint
    choice = rng.choice

    with open(salida, "w", encoding="utf-8", newline="\n") as f:
        f.write(";".join(ENCABEZADO) + "\n")
        buffer: list[str] = []
        for i in range(1, filas + 1):
            i_nac = randint(0, n_nac - 1)
            i_mat = randint(0, n_mat - 1)
            facultad, carrera = catalogo[randint(0, n_cat - 1)]
            p = random_()
            estado = "MATRICULADO" if p < 0.85 else ("RETIRADO" if p < 0.95 else "EGRESADO")
            campos = [
                f"MAT{i:08d}",
                f"EST{i:08d}",
                f"{randint(10000000, 79999999)}",
                f"{choice(NOMBRES)} {choice(NOMBRES)}",
                f"{choice(APELLIDOS)} {choice(APELLIDOS)}",
                "M" if random_() < 0.5 else "F",
                txt_nac[i_nac],
                facultad,
                carrera,
                str(randint(1, 10)),
                "2026-I",
                str(randint(12, 26)),
                f"{randint(800, 2000) / 100:.2f}",
                estado,
                txt_mat[i_mat],
                f"{randint(20000, 250000) / 100:.2f}",
            ]

            es_invalida = False
            r = random_()
            if r < PCT_TRUNCADA:
                # Truncada a 15 campos: reemplaza al registro
                campos = campos[:15]
                truncadas += 1
                es_invalida = True
            elif r < PCT_TRUNCADA + PCT_MUTACION:
                tipo = TIPOS_MUTACION[randint(0, len(TIPOS_MUTACION) - 1)]
                variante, rechazo = choice(VARIANTES[tipo])
                _mutar(campos, tipo, variante, rng, fechas_nac[i_nac], fechas_mat[i_mat])
                conteo_mut[tipo] += 1
                mutados += 1
                es_invalida = rechazo

            linea = ";".join(campos) + "\n"
            buffer.append(linea)
            lineas_totales += 1
            invalidas += es_invalida

            if random_() < PCT_DUPLICADO:
                buffer.append(linea)  # duplicado exacto inmediatamente después
                lineas_totales += 1
                duplicados += 1
                invalidas += es_invalida

            if random_() < PCT_VACIA:
                buffer.append("\n")  # línea vacía extra
                lineas_totales += 1
                lineas_vacias += 1
                invalidas += 1

            if len(buffer) >= 50_000:
                f.write("".join(buffer))
                buffer.clear()
        f.write("".join(buffer))

    resumen = {
        "archivo": salida.name,
        "semilla": semilla,
        "filas_registros": filas,
        "lineas_totales": lineas_totales,
        "lineas_no_vacias": lineas_totales - lineas_vacias,
        "duplicados_esperados": duplicados,
        "estructuras_invalidas": truncadas + lineas_vacias,
        "lineas_vacias": lineas_vacias,
        "registros_mutados": mutados,
        "mutaciones": conteo_mut,
        "lineas_invalidas_esperadas": invalidas,
        "tasa_rechazo_esperada": round(invalidas / lineas_totales, 6) if lineas_totales else 0.0,
        "segundos_generacion": round(time.perf_counter() - inicio, 3),
    }
    with open(salida.parent / "_resumen.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(resumen, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return resumen


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera matrícula sintética con basura.")
    parser.add_argument("--filas", type=int, default=1_000_000, help="Registros base")
    parser.add_argument("--semilla", type=int, default=42, help="Semilla aleatoria")
    parser.add_argument("--salida", default=SALIDA_DEFECTO, help="Ruta del CSV de salida")
    args = parser.parse_args()
    resumen = generar(args.filas, args.semilla, args.salida)
    print(json.dumps(resumen, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
