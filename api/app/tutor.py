"""Tutor con IA que responde solo con el material que aprobó el docente, y dice de qué lección sale cada respuesta."""

import json
import re

import anthropic

from .config import Config
from .texto import Buscador, fragmentar, terminos

PEDIDO_DE_TAREA = re.compile(
    r"\b(haceme|hac[eé]|resolveme|resolv[eé]|pasame|dame)\b.*\b(tp|trabajo|parcial|examen|ejercicio|tarea)", re.I)

ESQUEMA = {
    "type": "object",
    "properties": {
        "respuesta": {"type": "string"},
        "en_tema": {"type": "boolean"},
        "lecciones": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["respuesta", "en_tema", "lecciones"],
    "additionalProperties": False,
}

FUERA_DE_TEMA = "Eso no está en el material de la materia. Consultalo con tu docente o buscalo en otra fuente."
TAREA = "No puedo hacer el trabajo por vos, pero te ayudo a entender los temas. ¿Qué parte te cuesta?"


def material(lecciones: list[dict]) -> list[dict]:
    """Fragmentos de las lecciones aprobadas: [{"texto", "leccion_id", "titulo"}]."""
    docs = []
    for lec in lecciones:
        for frag in fragmentar(lec["contenido"]):
            docs.append({"texto": frag, "leccion_id": lec["id"], "titulo": lec["titulo"]})
    return docs


async def responder(pregunta: str, curso: str, docs: list[dict], cfg: Config) -> dict:
    if PEDIDO_DE_TAREA.search(pregunta):
        return {"respuesta": TAREA, "en_tema": False, "fuentes": []}
    hallados = Buscador(docs).buscar(pregunta, cuantos=4)
    if not hallados:
        return {"respuesta": FUERA_DE_TEMA, "en_tema": False, "fuentes": []}
    if cfg.ia_disponible:
        try:
            return await _con_ia(pregunta, curso, [d for _, d in hallados], cfg)
        except Exception:
            pass  # si falla la IA, responde el modo demo
    return _demo(pregunta, hallados)


def _fuentes(docs: list[dict], titulos: list[str] | None = None) -> list[dict]:
    vistas: dict[str, dict] = {}
    for d in docs:
        if titulos is None or d["titulo"] in titulos:
            vistas.setdefault(d["leccion_id"], {"leccion_id": d["leccion_id"], "titulo": d["titulo"]})
    return list(vistas.values())


async def _con_ia(pregunta: str, curso: str, docs: list[dict], cfg: Config) -> dict:
    contexto = "\n\n".join(f"<leccion titulo=\"{d['titulo']}\">\n{d['texto']}\n</leccion>" for d in docs)
    sistema = (
        f"Sos el tutor de la materia «{curso}». Respondés en castellano rioplatense, claro y breve "
        "(hasta 120 palabras). Usás SOLO el material aprobado por el docente que está abajo. "
        "Si la respuesta no está en ese material, en_tema es false y decís que no está en el material y que lo "
        "consulte con su docente. No resolvés trabajos prácticos ni evaluaciones: explicás y guiás con una "
        "pregunta. En «lecciones» ponés los títulos exactos de las lecciones que usaste.\n\n"
        f"Material aprobado:\n{contexto}"
    )
    cliente = anthropic.AsyncAnthropic(api_key=cfg.anthropic_api_key)
    r = await cliente.messages.create(
        model=cfg.modelo_tutor,
        max_tokens=800,
        system=sistema,
        messages=[{"role": "user", "content": pregunta}],
        extra_body={"output_config": {"format": {"type": "json_schema", "schema": ESQUEMA}}},
    )
    datos = json.loads("".join(b.text for b in r.content if b.type == "text"))
    en_tema = bool(datos.get("en_tema"))
    return {
        "respuesta": datos.get("respuesta", "").strip() or FUERA_DE_TEMA,
        "en_tema": en_tema,
        "fuentes": _fuentes(docs, datos.get("lecciones") or []) if en_tema else [],
    }


def _demo(pregunta: str, hallados: list[tuple[float, dict]]) -> dict:
    puntaje, mejor = hallados[0]
    if puntaje < 1.0:
        return {"respuesta": FUERA_DE_TEMA, "en_tema": False, "fuentes": []}
    # Dentro del fragmento, el párrafo que más comparte palabras con la pregunta.
    claves = set(terminos(pregunta))
    parrafos = [p for p in re.split(r"\n\s*\n", mejor["texto"]) if p.strip()]
    fragmento = max(parrafos, key=lambda p: len(claves & set(terminos(p)))) if parrafos else mejor["texto"]
    if len(fragmento) > 600:
        fragmento = fragmento[:600].rsplit(" ", 1)[0] + "…"
    if fragmento.count("```") % 2:  # no dejar un bloque de código abierto
        fragmento += "\n```"
    respuesta = (
        f"Esto lo ves en la lección «{mejor['titulo']}»:\n\n{fragmento}\n\n"
        "_Tutor en modo demo: muestra el fragmento más relevante del material aprobado. Con la clave de Claude, "
        "responde con sus palabras._"
    )
    return {"respuesta": respuesta, "en_tema": True, "fuentes": _fuentes([mejor])}
