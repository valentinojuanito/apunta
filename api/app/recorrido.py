"""Recorridos escritos fuera de la app, en un archivo JSON, para cargarlos sin gastar IA.

El archivo tiene el curso (nombre, institución, docente, programa) y sus unidades con lecciones y ejercicios, con la
misma forma que usa `crear_curso`. Cada unidad puede decir de qué clases sale («clases»): así el material de esas
clases se le asocia solo. Todo se carga en borrador: el docente lo revisa y lo aprueba.
"""

import json
import re
from pathlib import Path

CLASE = re.compile(r"clase[\s_-]*(\d{1,2})(?!\d)", re.IGNORECASE)


def numero_de_clase(nombre: str) -> int | None:
    """«Ciencia de Datos - Clase 8_1.pdf» -> 8. Si el nombre no dice «clase N», None."""
    m = CLASE.search(Path(nombre).stem)
    return int(m.group(1)) if m else None


def unidad_de_clase(modulos: list[dict], numero: int) -> int | None:
    """Número (desde 1) de la primera unidad que sale de esa clase."""
    for i, m in enumerate(modulos, start=1):
        if numero in m.get("clases", []):
            return i
    return None


def _texto(valor) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def errores(recorrido: dict) -> list[str]:
    """Lo que está mal en el recorrido, para avisarlo antes de cargar nada."""
    problemas = []
    for campo in ("nombre", "institucion"):
        if not _texto(recorrido.get(campo)):
            problemas.append(f"falta «{campo}»")
    modulos = recorrido.get("modulos")
    if not isinstance(modulos, list) or not modulos:
        return problemas + ["no tiene unidades («modulos»)"]
    for i, m in enumerate(modulos, start=1):
        donde = f"unidad {i}"
        if not _texto(m.get("titulo")):
            problemas.append(f"{donde}: falta el título")
        if not all(isinstance(n, int) for n in m.get("clases", [])):
            problemas.append(f"{donde}: «clases» tiene que ser una lista de números")
        if not m.get("lecciones"):
            problemas.append(f"{donde}: no tiene lecciones")
        for j, lec in enumerate(m.get("lecciones", []), start=1):
            donde = f"unidad {i}, lección {j}"
            if not _texto(lec.get("titulo")) or not _texto(lec.get("contenido")):
                problemas.append(f"{donde}: falta el título o el contenido")
            if not isinstance(lec.get("minutos", 10), int) or not 1 <= lec.get("minutos", 10) <= 120:
                problemas.append(f"{donde}: «minutos» tiene que ser un número de 1 a 120")
            for k, e in enumerate(lec.get("ejercicios", []), start=1):
                donde = f"unidad {i}, lección {j}, ejercicio {k}"
                if not _texto(e.get("enunciado")):
                    problemas.append(f"{donde}: falta el enunciado")
                if e.get("tipo") == "opcion":
                    opciones = e.get("opciones", [])
                    if len(opciones) < 2 or not all(_texto(o) for o in opciones) or len(set(opciones)) < len(opciones):
                        problemas.append(f"{donde}: necesita dos o más opciones distintas")
                    if not isinstance(e.get("correcta"), int) or not 0 <= e["correcta"] < len(opciones):
                        problemas.append(f"{donde}: «correcta» no es el índice de una opción")
                elif e.get("tipo") == "abierta":
                    if not _texto(e.get("criterio")):
                        problemas.append(f"{donde}: una consigna abierta necesita su criterio de corrección")
                else:
                    problemas.append(f"{donde}: el tipo tiene que ser «opcion» o «abierta»")
    return problemas


def leer(ruta: str | Path) -> dict:
    """Lee y revisa un recorrido. Si tiene problemas, avisa todos juntos."""
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    problemas = errores(datos)
    if problemas:
        raise ValueError("El recorrido tiene problemas:\n- " + "\n- ".join(problemas))
    return datos
