"""Carga una materia completa en Apuntá, en borrador, para que el docente la revise y la apruebe.

Desde la carpeta api/ (DATABASE_URL de api/.env decide si va a tu compu o a producción). Hay dos formas:

1. Con un recorrido ya escrito (JSON). No gasta nada:

    python scripts/cargar_curso.py --recorrido cursos/ciencia-de-datos-uade.json \
        --carpeta-material "C:/Users/vos/Downloads/Ciencia de datos"

    --carpeta-material DIR   cada archivo de la carpeta va a la unidad de su clase («... Clase 6 ....pdf» va a la
                             unidad que sale de la clase 6). Los que no dicen «clase N» no se cargan.

2. Desde el programa de la materia, con un borrador por unidades (sin --con-ia no gasta nada):

    python scripts/cargar_curso.py --nombre "Ciencia de datos" --institucion "UADE" \
        --programa programa.pdf --material 1:clase1.pptx --material 1:clase2.pptx --material 2:clase3.pptx

    --material N:archivo   material para la unidad N (PDF, .pptx, .docx o .txt); se puede repetir.
                           Sin N, se toma el número de «unidad N» del nombre del archivo, si lo tiene.
    --con-ia               arma el recorrido con Claude Sonnet (hasta USD 0,17; pide confirmación).

Si ya hay un curso con el mismo nombre en la misma institución, no carga nada: sumá --duplicar para cargar otro.
"""

import argparse
import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app import db  # noqa: E402
from app.config import config  # noqa: E402
from app.db import Curso, Material  # noqa: E402
from app.generador import _demo, generar  # noqa: E402
from app.programa import ProgramaIlegible, texto_de_archivo  # noqa: E402
from app.recorrido import leer as leer_recorrido  # noqa: E402
from app.recorrido import numero_de_clase, unidad_de_clase  # noqa: E402
from app.semilla import crear_curso  # noqa: E402

EXTENSIONES = {".pdf", ".pptx", ".docx", ".txt"}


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


def material_de_carpeta(carpeta: str, modulos: list[dict]) -> tuple[list[tuple[int, str]], list[str]]:
    """(unidad, archivo) de cada archivo de la carpeta según su número de clase, y los que no se pueden asociar."""
    base = Path(carpeta)
    if not base.is_dir():
        salir(f"No encuentro la carpeta {carpeta}.")
    asociados, omitidos = [], []
    archivos = [a for a in base.iterdir() if a.is_file() and a.suffix.lower() in EXTENSIONES]
    for archivo in sorted(archivos, key=lambda a: (numero_de_clase(a.name) or 0, a.name)):
        n = numero_de_clase(archivo.name)
        unidad = unidad_de_clase(modulos, n) if n is not None else None
        if unidad is None:
            omitidos.append(f"{archivo.name} (no dice de qué clase es o ninguna unidad sale de esa clase)")
        else:
            asociados.append((unidad, str(archivo)))
    return asociados, omitidos


async def main() -> None:
    parser = argparse.ArgumentParser(description="Cargar una materia en Apuntá, en borrador")
    parser.add_argument("--recorrido", help="recorrido ya escrito, en JSON (no gasta IA)")
    parser.add_argument("--nombre")
    parser.add_argument("--institucion")
    parser.add_argument("--docente")
    parser.add_argument("--programa", help="programa en PDF, .docx o .txt")
    parser.add_argument("--material", action="append", default=[], help="N:archivo (se puede repetir)")
    parser.add_argument("--carpeta-material", help="carpeta con el material; cada archivo va a la unidad de su clase")
    parser.add_argument("--con-ia", action="store_true")
    parser.add_argument("--duplicar", action="store_true", help="cargar aunque ya haya un curso igual")
    args = parser.parse_args()

    recorrido = None
    if args.recorrido:
        if args.con_ia:
            salir("Con --recorrido el contenido ya está escrito: no hace falta --con-ia.")
        try:
            recorrido = leer_recorrido(args.recorrido)
        except (OSError, ValueError) as e:
            salir(str(e))
        nombre = args.nombre or recorrido["nombre"]
        institucion = args.institucion or recorrido["institucion"]
        docente = args.docente or recorrido.get("docente") or "Docente"
    else:
        if not (args.nombre and args.institucion and args.programa):
            salir("Indicá --recorrido, o bien --nombre, --institucion y --programa.")
        nombre, institucion, docente = args.nombre, args.institucion, args.docente or "Docente"

    db.iniciar()
    with db.sesion() as s:
        existente = s.scalar(select(Curso).where(Curso.nombre == nombre, Curso.institucion == institucion))
        if existente and not args.duplicar:
            salir(f"Ya hay un curso «{nombre}» de {institucion} (código {existente.codigo}). No se cargó nada.\n"
                  "Para cargar otro igual, sumá --duplicar.")

    if recorrido:
        modulos, origen = recorrido["modulos"], recorrido.get("origen", "manual")
        programa = leer(args.programa)[1] if args.programa else recorrido.get("programa", "")
    else:
        tipo, programa, datos = leer(args.programa)
        if args.con_ia:
            if not config().ia_disponible:
                salir("Falta ANTHROPIC_API_KEY en api/.env.")
            if input("Armar el recorrido con Claude cuesta hasta USD 0,17. Escribí SI para seguir: ").strip().lower() not in ("si", "sí"):
                salir("Listo, no se hizo ninguna consulta.")
            modulos, origen, aviso = await generar(nombre, programa, config(), datos if tipo == "pdf" else None)
            if aviso:
                print(f"Aviso: {aviso}")
        else:
            modulos, origen = _demo(programa), "demo"

    pedidos = [unidad_de(valor) for valor in args.material]
    omitidos: list[str] = []
    if args.carpeta_material:
        asociados, omitidos = material_de_carpeta(args.carpeta_material, modulos)
        pedidos += asociados

    with db.sesion() as s:
        curso = crear_curso(s, nombre, institucion, programa, modulos, origen, aprobadas=False)
        curso.docente = docente
        cargados = []
        for n, ruta in pedidos:
            try:
                tipo_m, texto = texto_de_archivo(Path(ruta).name, Path(ruta).read_bytes())
            except OSError:
                salir(f"No encuentro {ruta}. No se cargó nada.")
            except ProgramaIlegible as e:
                omitidos.append(f"{Path(ruta).name} ({e})")
                continue
            modulo = curso.modulos[n - 1] if n and 1 <= n <= len(curso.modulos) else None
            s.add(Material(curso_id=curso.id, modulo_id=modulo.id if modulo else None, nombre=Path(ruta).name,
                           tipo=tipo_m, texto=texto))
            cargados.append(f"  {Path(ruta).name} -> {f'unidad {n}: {modulo.titulo}' if modulo else 'material general'}")
        s.commit()
        lecciones = sum(len(m.lecciones) for m in curso.modulos)
        print(f"\nCurso «{curso.nombre}» de {curso.institucion} cargado en borrador: {len(curso.modulos)} unidades y "
              f"{lecciones} lecciones.")
        print(f"Código para estudiantes: {curso.codigo}")
        if cargados:
            print("Material:\n" + "\n".join(cargados))
        if omitidos:
            print("No se cargaron:\n" + "\n".join(f"  {x}" for x in omitidos))
        print("Entrá al panel docente para revisarlo, editarlo y aprobarlo.\n")


if __name__ == "__main__":
    asyncio.run(main())
