"""Carga una materia completa en Apuntá desde archivos: el programa y el material de cada unidad.

Queda todo en borrador para que el docente lo revise y lo apruebe. Sin --con-ia no gasta nada: el recorrido
sale por unidades del programa y el tutor usa el material subido.

Uso, desde la carpeta api/ (DATABASE_URL de api/.env decide si va a tu compu o a producción):

    python scripts/cargar_curso.py --nombre "Ciencia de datos" --institucion "UADE" \
        --programa programa.pdf --material 1:clase1.pptx --material 1:clase2.pptx --material 2:clase3.pptx

    --material N:archivo   material para la unidad N (PDF, .pptx, .docx o .txt); se puede repetir.
                           Sin N, se toma el número de «unidad N» del nombre del archivo, si lo tiene.
    --con-ia               arma el recorrido con Claude Sonnet (hasta USD 0,17; pide confirmación).
"""

import argparse
import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402
from app.config import config  # noqa: E402
from app.db import Material  # noqa: E402
from app.generador import _demo, generar  # noqa: E402
from app.programa import ProgramaIlegible, texto_de_archivo  # noqa: E402
from app.semilla import crear_curso  # noqa: E402


def salir(mensaje: str) -> None:
    print(f"\n{mensaje}\n")
    sys.exit(1)


def leer(ruta: str) -> tuple[str, str, bytes]:
    archivo = Path(ruta)
    if not archivo.exists():
        salir(f"No encuentro {ruta}.")
    datos = archivo.read_bytes()
    try:
        tipo, texto = texto_de_archivo(archivo.name, datos)
    except ProgramaIlegible as e:
        salir(str(e))
    return tipo, texto, datos


def unidad_de(valor: str) -> tuple[int | None, str]:
    m = re.match(r"^(\d+):(.+)$", valor)
    if m:
        return int(m.group(1)), m.group(2)
    n = re.search(r"unidad[\s_-]*(\d+)", Path(valor).stem, re.I)
    return (int(n.group(1)) if n else None), valor


async def main() -> None:
    parser = argparse.ArgumentParser(description="Cargar una materia en Apuntá desde archivos")
    parser.add_argument("--nombre", required=True)
    parser.add_argument("--institucion", required=True)
    parser.add_argument("--docente", default="Docente")
    parser.add_argument("--programa", required=True, help="programa en PDF, .docx o .txt")
    parser.add_argument("--material", action="append", default=[], help="N:archivo (se puede repetir)")
    parser.add_argument("--con-ia", action="store_true")
    args = parser.parse_args()

    tipo, programa, datos = leer(args.programa)
    if args.con_ia:
        if not config().ia_disponible:
            salir("Falta ANTHROPIC_API_KEY en api/.env.")
        if input("Armar el recorrido con Claude cuesta hasta USD 0,17. Escribí SI para seguir: ").strip().lower() not in ("si", "sí"):
            salir("Listo, no se hizo ninguna consulta.")
        modulos, origen, aviso = await generar(args.nombre, programa, config(), datos if tipo == "pdf" else None)
        if aviso:
            print(f"Aviso: {aviso}")
    else:
        modulos, origen = _demo(programa), "demo"

    db.iniciar()
    with db.sesion() as s:
        curso = crear_curso(s, args.nombre, args.institucion, programa, modulos, origen, aprobadas=False)
        curso.docente = args.docente
        cargados = []
        for valor in args.material:
            n, ruta = unidad_de(valor)
            tipo_m, texto, _ = leer(ruta)
            modulo = curso.modulos[n - 1] if n and 1 <= n <= len(curso.modulos) else None
            s.add(Material(curso_id=curso.id, modulo_id=modulo.id if modulo else None, nombre=Path(ruta).name,
                           tipo=tipo_m, texto=texto))
            cargados.append(f"  {Path(ruta).name} -> {f'unidad {n}: {modulo.titulo}' if modulo else 'material general'}")
        s.commit()
        print(f"\nCurso «{curso.nombre}» cargado en borrador, con {len(curso.modulos)} unidades.")
        print(f"Código para estudiantes: {curso.codigo}")
        if cargados:
            print("Material:\n" + "\n".join(cargados))
        print("Entrá al panel docente para revisarlo, generar actividades y aprobarlo.\n")


if __name__ == "__main__":
    asyncio.run(main())
