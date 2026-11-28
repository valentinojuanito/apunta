"""Resumen pre-clase: las 3 dudas más frecuentes de la semana, para que el docente sepa qué reforzar."""

import json
from collections import Counter

import anthropic

from .config import Config

ESQUEMA = {
    "type": "object",
    "properties": {
        "dudas": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "tema": {"type": "string"},
                "que_preguntan": {"type": "string"},
                "como_reforzar": {"type": "string"},
                "ejemplos": {"type": "array", "items": {"type": "string"}},
                "preguntas": {"type": "integer"},
            },
            "required": ["tema", "que_preguntan", "como_reforzar", "ejemplos", "preguntas"],
            "additionalProperties": False}},
    },
    "required": ["dudas"],
    "additionalProperties": False,
}

# Hasta USD 0,01 con Claude Haiku, aun con cientos de preguntas.
COSTO_RESUMEN_USD = 0.01


async def dudas_de_la_semana(curso: str, preguntas: list[dict], cfg: Config) -> tuple[list[dict], str]:
    """preguntas: [{"texto", "lecciones": [títulos], "en_tema"}] de los últimos 7 días. Devuelve (dudas, origen)."""
    if not preguntas:
        return [], "demo"
    if cfg.ia_disponible:
        try:
            return await _con_ia(curso, preguntas, cfg), "ia"
        except Exception:
            pass
    return _demo(preguntas), "demo"


async def _con_ia(curso: str, preguntas: list[dict], cfg: Config) -> list[dict]:
    lista = "\n".join(f"- {p['texto']} (lección: {', '.join(p['lecciones']) or 'ninguna'})" for p in preguntas[:400])
    pedido = (
        f"Estas son las preguntas que los estudiantes de «{curso}» le hicieron al tutor esta semana:\n\n{lista}\n\n"
        "Agrupalas por tema y devolvé las 3 dudas más frecuentes, de la más repetida a la menos. Para cada una: "
        "«tema» (corto), «que_preguntan» (una oración), «como_reforzar» (una sugerencia concreta para la próxima "
        "clase), «ejemplos» (2 preguntas textuales) y «preguntas» (cuántas preguntas entran en ese tema). "
        "En castellano rioplatense. No incluyas alias ni datos de los estudiantes."
    )
    cliente = anthropic.AsyncAnthropic(api_key=cfg.anthropic_api_key)
    r = await cliente.messages.create(
        model=cfg.modelo_tutor,
        max_tokens=1500,
        messages=[{"role": "user", "content": pedido}],
        extra_body={"output_config": {"format": {"type": "json_schema", "schema": ESQUEMA}}},
    )
    return json.loads("".join(b.text for b in r.content if b.type == "text"))["dudas"][:3]


def _demo(preguntas: list[dict]) -> list[dict]:
    """Sin IA: agrupa por la lección que citó el tutor."""
    por_tema: Counter[str] = Counter()
    ejemplos: dict[str, list[str]] = {}
    for p in preguntas:
        tema = p["lecciones"][0] if p["lecciones"] else "Fuera del material"
        por_tema[tema] += 1
        ejemplos.setdefault(tema, []).append(p["texto"])
    dudas = []
    for tema, n in por_tema.most_common(3):
        dudas.append({
            "tema": tema,
            "que_preguntan": f"{n} {'pregunta' if n == 1 else 'preguntas'} sobre este tema esta semana.",
            "como_reforzar": ("Revisar en clase qué se pide como trabajo y qué cubre el material."
                              if tema == "Fuera del material" else
                              f"Repasar «{tema}» al empezar la clase, con un ejemplo resuelto en el pizarrón."),
            "ejemplos": ejemplos[tema][:2],
            "preguntas": n,
        })
    return dudas
