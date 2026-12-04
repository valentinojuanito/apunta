"""Lee el programa de una materia: texto pegado o PDF. Deja solo lo que sirve para armar el recorrido."""

import io
import re
import zipfile
from collections import Counter

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PAGINAS = 40
MAX_CARACTERES = 20000
MAX_MATERIAL = 200_000  # caracteres por archivo de material
TIPOS = {"pdf", "pptx", "docx", "txt"}


class ProgramaIlegible(ValueError):
    pass


def texto_de_pdf(datos: bytes, maximo: int = MAX_CARACTERES, paginas: int = MAX_PAGINAS) -> str:
    """Extrae el texto de un PDF digital. Un escaneo devuelve poco o nada de texto."""
    try:
        lector = PdfReader(io.BytesIO(datos))
        if lector.is_encrypted:
            lector.decrypt("")
        textos = [(p.extract_text() or "") for p in lector.pages[:paginas]]
    except (PdfReadError, ValueError, KeyError, TypeError) as e:
        raise ProgramaIlegible("No se pudo abrir el PDF. Probá exportarlo de nuevo o pegá el texto.") from e
    # Cada página (en una presentación, cada diapositiva) queda como un bloque separado por un renglón en blanco.
    return limpiar("\n\n".join(_sin_encabezados(textos)), maximo)


def _sin_encabezados(paginas: list[str]) -> list[str]:
    """Saca encabezados y pies que se repiten en casi todas las páginas (nombre de la universidad, página N)."""
    if len(paginas) < 3:
        return paginas
    conteo: Counter[str] = Counter()
    for p in paginas:
        conteo.update({linea.strip() for linea in p.splitlines() if linea.strip()})
    repetidas = {linea for linea, n in conteo.items() if n >= max(3, len(paginas) * 0.6)}
    return ["\n".join(linea for linea in p.splitlines() if linea.strip() not in repetidas) for p in paginas]


def limpiar(texto: str, maximo: int = MAX_CARACTERES) -> str:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    lineas = []
    for linea in texto.split("\n"):
        linea = re.sub(r"[ \t]+", " ", linea).strip()
        if re.fullmatch(r"(p[áa]gina\s*)?\d+(\s*(de|/)\s*\d+)?", linea, re.I):  # números de página
            continue
        lineas.append(linea)
    texto = re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()
    return texto[:maximo]


# ---------- Material de las unidades: PDF, PowerPoint, Word y texto ----------

def tipo_de(nombre: str, datos: bytes) -> str:
    extension = nombre.lower().rsplit(".", 1)[-1] if "." in nombre else ""
    if extension in TIPOS:
        return extension
    if datos.startswith(b"%PDF"):
        return "pdf"
    raise ProgramaIlegible("Ese tipo de archivo no se puede leer. Subí PDF, PowerPoint (.pptx), Word (.docx) o .txt.")


def _texto_pptx(datos: bytes) -> str:
    from pptx import Presentation

    partes = []
    for n, diapositiva in enumerate(Presentation(io.BytesIO(datos)).slides, start=1):
        lineas = []
        for forma in diapositiva.shapes:
            if forma.has_text_frame:
                lineas += [p.text.strip() for p in forma.text_frame.paragraphs if p.text.strip()]
            elif getattr(forma, "has_table", False) and forma.has_table:
                for fila in forma.table.rows:
                    celdas = [c.text.strip() for c in fila.cells if c.text.strip()]
                    if celdas:
                        lineas.append(" | ".join(celdas))
        if diapositiva.has_notes_slide:
            notas = diapositiva.notes_slide.notes_text_frame.text.strip()
            if notas:
                lineas.append(f"Notas: {notas}")
        if lineas:
            partes.append(f"Diapositiva {n}: {lineas[0]}\n" + "\n".join(f"- {x}" for x in lineas[1:]))
    return "\n\n".join(partes)


def _texto_docx(datos: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(datos))
    lineas = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for tabla in doc.tables:
        for fila in tabla.rows:
            celdas = [c.text.strip() for c in fila.cells if c.text.strip()]
            if celdas:
                lineas.append(" | ".join(celdas))
    return "\n".join(lineas)


def texto_de_archivo(nombre: str, datos: bytes) -> tuple[str, str]:
    """(tipo, texto) de un archivo de material. El texto queda listo para el tutor."""
    tipo = tipo_de(nombre, datos)
    try:
        if tipo == "pdf":
            texto = texto_de_pdf(datos, MAX_MATERIAL, paginas=200)
        elif tipo == "pptx":
            texto = _texto_pptx(datos)
        elif tipo == "docx":
            texto = _texto_docx(datos)
        else:
            try:
                texto = datos.decode("utf-8")
            except UnicodeDecodeError:
                texto = datos.decode("latin-1")
    except ProgramaIlegible:
        raise
    except (zipfile.BadZipFile, KeyError, ValueError, TypeError) as e:
        raise ProgramaIlegible(f"No se pudo leer {nombre}. Probá guardarlo de nuevo o pegá el texto.") from e
    texto = re.sub(r"\n{3,}", "\n\n", texto.replace("\r\n", "\n")).strip()[:MAX_MATERIAL]
    if len(texto) < 20:
        raise ProgramaIlegible(f"{nombre} no tiene texto para leer (¿son solo imágenes?). Pegá el texto a mano.")
    return tipo, texto
