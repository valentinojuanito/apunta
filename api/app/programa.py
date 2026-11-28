"""Lee el programa de una materia: texto pegado o PDF. Deja solo lo que sirve para armar el recorrido."""

import io
import re
from collections import Counter

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PAGINAS = 40
MAX_CARACTERES = 20000


class ProgramaIlegible(ValueError):
    pass


def texto_de_pdf(datos: bytes) -> str:
    """Extrae el texto de un PDF digital. Un escaneo devuelve poco o nada de texto."""
    try:
        lector = PdfReader(io.BytesIO(datos))
        if lector.is_encrypted:
            lector.decrypt("")
        paginas = [(p.extract_text() or "") for p in lector.pages[:MAX_PAGINAS]]
    except (PdfReadError, ValueError, KeyError, TypeError) as e:
        raise ProgramaIlegible("No se pudo abrir el PDF. Probá exportarlo de nuevo o pegá el texto.") from e
    return limpiar("\n".join(_sin_encabezados(paginas)))


def _sin_encabezados(paginas: list[str]) -> list[str]:
    """Saca encabezados y pies que se repiten en casi todas las páginas (nombre de la universidad, página N)."""
    if len(paginas) < 3:
        return paginas
    conteo: Counter[str] = Counter()
    for p in paginas:
        conteo.update({linea.strip() for linea in p.splitlines() if linea.strip()})
    repetidas = {linea for linea, n in conteo.items() if n >= max(3, len(paginas) * 0.6)}
    return ["\n".join(linea for linea in p.splitlines() if linea.strip() not in repetidas) for p in paginas]


def limpiar(texto: str) -> str:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    lineas = []
    for linea in texto.split("\n"):
        linea = re.sub(r"[ \t]+", " ", linea).strip()
        if re.fullmatch(r"(p[áa]gina\s*)?\d+(\s*(de|/)\s*\d+)?", linea, re.I):  # números de página
            continue
        lineas.append(linea)
    texto = re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()
    return texto[:MAX_CARACTERES]
