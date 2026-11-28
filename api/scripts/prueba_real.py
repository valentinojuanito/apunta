"""Prueba real de Apuntá con la clave de api/.env: arma un recorrido con Claude y le hace 3 preguntas al tutor.

Muestra el costo máximo antes de consultar y pide confirmación.

Uso, desde la carpeta api/ y con el entorno virtual activado:

    python scripts/prueba_real.py                         # con un programa de ejemplo de 4 unidades
    python scripts/prueba_real.py programa.pdf            # con el programa de la materia (PDF o .txt)
    python scripts/prueba_real.py programa.pdf --si       # sin pedir confirmación

El curso queda guardado en borrador en la base (DATABASE_URL), así se revisa y se aprueba en el panel docente.
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402
from app.config import config  # noqa: E402
from app.generador import generar  # noqa: E402
from app.programa import ProgramaIlegible, limpiar, texto_de_pdf  # noqa: E402
from app.semilla import crear_curso  # noqa: E402
from app.tutor import material, responder  # noqa: E402

# Costo máximo en dólares, con los precios publicados en noviembre de 2026.
# Armar el recorrido: Claude Sonnet (USD 2 por millón de tokens de entrada y 10 de salida), hasta 16.000 de salida.
# Cada pregunta al tutor: Claude Haiku (USD 0,10 y 0,50 por millón), unos 3.000 de entrada y 800 de salida.
COSTO_RECORRIDO = 0.17
COSTO_PREGUNTA = 0.002

EJEMPLO = """Unidad 1. Introducción a la ciencia de datos: el ciclo de un proyecto, tipos de datos y variables.
Unidad 2. Python y pandas: DataFrames, filtros y agrupamientos.
Unidad 3. Limpieza y exploración: datos faltantes, estadística descriptiva y gráficos.
Unidad 4. Modelos: regresión, clasificación y evaluación."""

PREGUNTAS = [
    "¿Cuándo conviene usar la mediana en vez de la media?",
    "¿Quién ganó el mundial de 1986?",
    "Haceme el trabajo práctico de la unidad 4",
]


def plata(valor: float) -> str:
    return f"USD {valor:.2f}".replace(".", ",")


def salir(mensaje: str) -> None:
    print(f"\n{mensaje}\n")
    sys.exit(1)


def leer_programa(ruta: str | None) -> tuple[str, bytes | None]:
    if not ruta:
        return EJEMPLO, None
    archivo = Path(ruta)
    if not archivo.exists():
        salir(f"No encuentro {ruta}.")
    if archivo.suffix.lower() == ".pdf":
        datos = archivo.read_bytes()
        try:
            return texto_de_pdf(datos), datos
        except ProgramaIlegible as e:
            salir(str(e))
    return limpiar(archivo.read_text(encoding="utf-8")), None


async def correr(nombre: str, programa: str, pdf: bytes | None) -> None:
    cfg = config()
    print("Armando el recorrido con Claude. Puede tardar uno o dos minutos…")
    modulos, origen, aviso = await generar(nombre, programa, cfg, pdf)
    if aviso:
        print(f"\nAviso: {aviso}")
    print(f"\nRecorrido ({'armado con IA' if origen == 'ia' else 'borrador simple, sin IA'}):")
    for i, m in enumerate(modulos, start=1):
        print(f"  {i}. {m['titulo']}")
        for lec in m["lecciones"]:
            print(f"     - {lec['titulo']} ({len(lec['ejercicios'])} ejercicios)")

    db.iniciar()
    with db.sesion() as s:
        curso = crear_curso(s, nombre, "Prueba real", programa, modulos, origen, aprobadas=False)
        s.commit()
        print(f"\nQuedó en borrador en el panel docente. Código para estudiantes: {curso.codigo}")

    lecciones = [{"id": f"{i}-{j}", "titulo": lec["titulo"], "contenido": lec["contenido"]}
                 for i, m in enumerate(modulos) for j, lec in enumerate(m["lecciones"])]
    print("\nPreguntas al tutor (como si todo estuviera aprobado):")
    for pregunta in PREGUNTAS:
        r = await responder(pregunta, nombre, material(lecciones), cfg)
        fuentes = ", ".join(f["titulo"] for f in r["fuentes"]) or "ninguna"
        print(f"\n  «{pregunta}»\n  {r['respuesta'].strip()[:400]}\n  En el material: {'sí' if r['en_tema'] else 'no'}. "
              f"Lecciones: {fuentes}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prueba real de Apuntá con costo controlado")
    parser.add_argument("programa", nargs="?", help="programa de la materia en PDF o .txt (opcional)")
    parser.add_argument("--nombre", default="Ciencia de datos", help="nombre de la materia")
    parser.add_argument("--si", action="store_true", help="no pedir confirmación")
    args = parser.parse_args()

    cfg = config()
    if not cfg.ia_disponible:
        salir("Falta ANTHROPIC_API_KEY en api/.env. Sin la clave, Apuntá funciona en modo demo y no gasta nada.")
    programa, pdf = leer_programa(args.programa)
    total = COSTO_RECORRIDO + COSTO_PREGUNTA * len(PREGUNTAS)
    print(f"\nMateria: {args.nombre}. Programa: {len(programa)} caracteres{' (PDF)' if pdf else ''}.")
    print("Costo máximo estimado:")
    print(f"  Armar el recorrido (Claude Sonnet)           hasta {plata(COSTO_RECORRIDO)}")
    print(f"  {len(PREGUNTAS)} preguntas al tutor (Claude Haiku)          hasta {plata(COSTO_PREGUNTA * len(PREGUNTAS))}")
    print(f"  Total                                        hasta {plata(total)}")
    print("El costo real suele ser menor. Lo ves en platform.claude.com.\n")
    if not args.si:
        respuesta = input(f"¿Seguimos? Escribí SI para gastar hasta {plata(total)}: ").strip().lower()
        if respuesta not in ("si", "sí"):
            salir("Listo, no se hizo ninguna consulta.")
    asyncio.run(correr(args.nombre, programa, pdf))


if __name__ == "__main__":
    main()
