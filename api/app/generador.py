"""Arma el recorrido de una materia a partir de su programa: módulos, lecciones y ejercicios.

Todo lo generado queda como borrador: el docente lo revisa y lo aprueba antes de que lo vean los estudiantes.
"""

import json
import re

import anthropic

from .config import Config

EJERCICIO = {
    "type": "object",
    "properties": {
        "tipo": {"type": "string", "enum": ["opcion", "abierta"]},
        "enunciado": {"type": "string"},
        "opciones": {"type": "array", "items": {"type": "string"}},
        "correcta": {"type": "integer"},
        "criterio": {"type": "string"},
    },
    "required": ["tipo", "enunciado", "opciones", "correcta", "criterio"],
    "additionalProperties": False,
}

ESQUEMA = {
    "type": "object",
    "properties": {
        "modulos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "titulo": {"type": "string"},
                    "objetivo": {"type": "string"},
                    "lecciones": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "titulo": {"type": "string"},
                                "contenido": {"type": "string"},
                                "minutos": {"type": "integer"},
                                "ejercicios": {"type": "array", "items": EJERCICIO},
                            },
                            "required": ["titulo", "contenido", "minutos", "ejercicios"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["titulo", "objetivo", "lecciones"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["modulos"],
    "additionalProperties": False,
}


async def generar(nombre: str, programa: str, cfg: Config) -> tuple[list[dict], str]:
    """Devuelve (módulos, origen). origen = «ia» o «demo»."""
    if cfg.ia_disponible:
        try:
            return await _con_ia(nombre, programa, cfg), "ia"
        except Exception:
            pass
    return _demo(programa), "demo"


async def _con_ia(nombre: str, programa: str, cfg: Config) -> list[dict]:
    pedido = (
        f"Armá el recorrido de aprendizaje de la materia «{nombre}» a partir de este programa:\n\n"
        f"<programa>\n{programa}\n</programa>\n\n"
        "Reglas:\n"
        "- Un módulo por unidad del programa (hasta 6), con un objetivo de una oración.\n"
        "- 2 o 3 lecciones por módulo. Cada lección: 200 a 350 palabras en markdown, castellano rioplatense "
        "neutro, con un ejemplo concreto; código en bloques si hace falta.\n"
        "- Cada lección lleva 1 ejercicio de opción múltiple (4 opciones, «correcta» es el índice desde 0, "
        "«criterio» vacío). La última lección de cada módulo suma 1 ejercicio abierto («opciones» vacío, "
        "«correcta» = -1, «criterio» = qué tiene que tener una buena respuesta).\n"
        "- No inventes datos que no se puedan verificar; si un tema del programa es ambiguo, cubrilo de forma "
        "general."
    )
    cliente = anthropic.AsyncAnthropic(api_key=cfg.anthropic_api_key)
    r = await cliente.messages.create(
        model=cfg.modelo_generacion,
        max_tokens=16000,
        messages=[{"role": "user", "content": pedido}],
        extra_body={"output_config": {"format": {"type": "json_schema", "schema": ESQUEMA}}},
    )
    datos = json.loads("".join(b.text for b in r.content if b.type == "text"))
    for m in datos["modulos"]:
        for lec in m["lecciones"]:
            for e in lec["ejercicios"]:
                if e["tipo"] == "abierta":
                    e["correcta"] = None
    return datos["modulos"]


UNIDAD = re.compile(r"^\s*(?:unidad|módulo|modulo|tema|clase)?\s*\d+\s*[.:)\-–]\s*(.+)$", re.I)


def _demo(programa: str) -> list[dict]:
    """Sin IA: un módulo por cada unidad del programa, con lecciones de borrador para completar."""
    unidades = []
    for linea in programa.splitlines():
        m = UNIDAD.match(linea)
        texto = (m.group(1) if m else linea.strip(" -•*")).strip()
        if len(texto) > 3:
            unidades.append(texto.rstrip("."))
    unidades = unidades[:6] or ["Introducción a la materia"]
    modulos = []
    for u in unidades:
        temas = [t.strip() for t in re.split(r"[,;:]", u) if len(t.strip()) > 3]
        titulo = temas[0][:80] if temas else u[:80]
        lecciones = []
        for i, tema in enumerate((temas[1:] or [titulo])[:3], start=1):
            lecciones.append({
                "titulo": tema[:1].upper() + tema[1:],
                "minutos": 10,
                "contenido": (
                    f"**Borrador generado sin IA.** Esta lección va a explicar *{tema}* con un ejemplo concreto.\n\n"
                    "Con la clave de Claude configurada, acá aparece el contenido completo armado a partir del "
                    "programa. El docente lo revisa, lo edita y lo aprueba antes de que lo vean los estudiantes."
                ),
                "ejercicios": [{
                    "tipo": "opcion",
                    "enunciado": f"Ejercicio de ejemplo sobre {tema}: ¿qué opción es correcta?",
                    "opciones": ["Opción A", "Opción B (correcta)", "Opción C", "Opción D"],
                    "correcta": 1,
                    "criterio": "",
                }],
            })
        modulos.append({"titulo": titulo[:1].upper() + titulo[1:], "objetivo": f"Entender {u[:1].lower() + u[1:]}.",
                        "lecciones": lecciones})
    return modulos
