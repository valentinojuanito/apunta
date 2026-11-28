"""Tutor con IA que responde solo con el material que aprobó el docente, y dice de qué lección sale cada respuesta.

Es socrático: primero da una pista y repregunta para que el estudiante razone. Si el estudiante se traba o pide la
explicación, explica claro y cita la lección. Usa Claude Haiku con caché de prompt: el material del curso va en el
prompt de sistema marcado con cache_control, así cada pregunta paga ese material a una décima parte del precio.
"""

import json
import re

import anthropic

from .config import Config
from .texto import Buscador, fragmentar, terminos

PEDIDO_DE_TAREA = re.compile(
    r"\b(haceme|hac[eé]|resolveme|resolv[eé]|pasame|dame)\b.*\b(tp|trabajo|parcial|examen|ejercicio|tarea)", re.I)
PIDE_EXPLICACION = re.compile(
    r"no (lo )?entiendo|no entend|expli(c|q)|no me sale|me trab|no s[eé] c[oó]mo|no lo veo|sigo sin|dame la respuesta",
    re.I)

# Hasta este tamaño, todo el material va en el prompt (y se cachea); si es más grande, van los fragmentos relevantes.
MAX_MATERIAL_COMPLETO = 150_000
TURNOS_DE_HISTORIAL = 3

ESQUEMA = {
    "type": "object",
    "properties": {
        "respuesta": {"type": "string"},
        "en_tema": {"type": "boolean"},
        "modo": {"type": "string", "enum": ["pista", "explicacion"]},
        "lecciones": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["respuesta", "en_tema", "modo", "lecciones"],
    "additionalProperties": False,
}

FUERA_DE_TEMA = "Eso no está en el material de la materia. Consultalo con tu docente o buscalo en otra fuente."
TAREA = "No puedo hacer el trabajo por vos, pero te ayudo a entender los temas. ¿Qué parte te cuesta?"

INSTRUCCIONES = (
    "Sos el tutor de la materia «{curso}». Respondés en castellano rioplatense, con voseo, claro y breve (hasta 120 "
    "palabras). Usás SOLO el material aprobado por el docente que está más abajo. Si la respuesta no está ahí, "
    "en_tema es false: decí que no está en el material y que lo consulte con su docente.\n"
    "Tu estilo es socrático. Por defecto no das la respuesta completa: das una pista concreta basada en el material y "
    "hacés una pregunta para que el estudiante razone el paso siguiente (modo «pista»).\n"
    "Si en la conversación ya le diste una pista sobre lo mismo y sigue trabado, o si te pide la explicación "
    "(«no entiendo», «explicámelo», «no me sale»), explicá claro y completo, con un ejemplo si ayuda, y nombrá la "
    "lección de donde sale (modo «explicacion»).\n"
    "No resolvés trabajos prácticos, parciales ni evaluaciones: ayudás a entender los temas.\n"
    "En «lecciones» ponés los títulos exactos de las lecciones o materiales que usaste."
)


def material(lecciones: list[dict], materiales: list[dict] | None = None) -> list[dict]:
    """Fragmentos del material aprobado para buscar: [{"texto", "leccion_id", "titulo"}].
    Los materiales que sube el docente no son lecciones: llevan leccion_id vacío."""
    docs = []
    for lec in lecciones:
        for frag in fragmentar(lec["contenido"]):
            docs.append({"texto": frag, "leccion_id": lec["id"], "titulo": lec["titulo"]})
    for m in materiales or []:
        for frag in fragmentar(m["texto"]):
            docs.append({"texto": frag, "leccion_id": "", "titulo": f"Material: {m['nombre']}"})
    return docs


def texto_completo(lecciones: list[dict], materiales: list[dict] | None = None) -> str:
    partes = [f"<leccion titulo=\"{lec['titulo']}\">\n{lec['contenido']}\n</leccion>" for lec in lecciones]
    partes += [f"<material titulo=\"Material: {m['nombre']}\">\n{m['texto']}\n</material>" for m in materiales or []]
    return "\n\n".join(partes)


async def responder(pregunta: str, curso: str, docs: list[dict], cfg: Config,
                    historial: list[dict] | None = None, completo: str | None = None) -> dict:
    """historial: preguntas anteriores del estudiante, de la más vieja a la más nueva
    ({"pregunta", "respuesta", "fuentes": [títulos]}). completo: todo el material, para el prompt con caché."""
    historial = historial or []
    if PEDIDO_DE_TAREA.search(pregunta):
        return {"respuesta": TAREA, "en_tema": False, "fuentes": [], "modo": "pista"}
    # «No me sale» no tiene palabras del tema: se busca junto con la pregunta anterior.
    consulta = pregunta
    if historial and (PIDE_EXPLICACION.search(pregunta) or len(terminos(pregunta)) < 2):
        consulta = f"{historial[-1]['pregunta']} {pregunta}"
    hallados = Buscador(docs).buscar(consulta, cuantos=4)
    if not hallados:
        return {"respuesta": FUERA_DE_TEMA, "en_tema": False, "fuentes": [], "modo": "pista"}
    if cfg.ia_disponible:
        try:
            return await _con_ia(pregunta, curso, [d for _, d in hallados], cfg, historial, completo, docs)
        except Exception:
            pass  # si falla la IA, responde el modo demo
    return _demo(pregunta, hallados, historial)


def _fuentes(docs: list[dict], titulos: list[str] | None = None) -> list[dict]:
    vistas: dict[str, dict] = {}
    for d in docs:
        if titulos is None or d["titulo"] in titulos:
            vistas.setdefault(d["titulo"], {"leccion_id": d["leccion_id"], "titulo": d["titulo"]})
    return list(vistas.values())


async def _con_ia(pregunta: str, curso: str, relevantes: list[dict], cfg: Config, historial: list[dict],
                  completo: str | None, todos: list[dict]) -> dict:
    if completo and len(completo) <= MAX_MATERIAL_COMPLETO:
        material_prompt = completo
    else:
        material_prompt = "\n\n".join(f"<leccion titulo=\"{d['titulo']}\">\n{d['texto']}\n</leccion>" for d in relevantes)
    sistema = [
        {"type": "text", "text": INSTRUCCIONES.format(curso=curso)},
        # El material es igual para todas las preguntas del curso: se cachea y se lee a una décima parte del precio.
        {"type": "text", "text": f"Material aprobado por el docente:\n\n{material_prompt}",
         "cache_control": {"type": "ephemeral"}},
    ]
    mensajes = []
    for h in historial[-TURNOS_DE_HISTORIAL:]:
        mensajes += [{"role": "user", "content": h["pregunta"]}, {"role": "assistant", "content": h["respuesta"]}]
    mensajes.append({"role": "user", "content": pregunta})
    cliente = anthropic.AsyncAnthropic(api_key=cfg.anthropic_api_key)
    r = await cliente.messages.create(
        model=cfg.modelo_tutor,
        max_tokens=800,
        system=sistema,
        messages=mensajes,
        extra_body={"output_config": {"format": {"type": "json_schema", "schema": ESQUEMA}}},
    )
    datos = json.loads("".join(b.text for b in r.content if b.type == "text"))
    en_tema = bool(datos.get("en_tema"))
    return {
        "respuesta": datos.get("respuesta", "").strip() or FUERA_DE_TEMA,
        "en_tema": en_tema,
        "modo": datos.get("modo", "pista"),
        "fuentes": _fuentes(todos, datos.get("lecciones") or []) if en_tema else [],
    }


def _primera_oracion(texto: str) -> str:
    """La primera idea del fragmento, sin formato: primer renglón con texto y, de ahí, la primera oración."""
    lineas = [re.sub(r"[*_`]", "", linea).strip(" -•>\t") for linea in texto.splitlines()
              if not linea.lstrip().startswith("#")]  # los títulos no son una idea
    primera = next((linea for linea in lineas if len(linea) > 3), texto.strip())
    oracion = re.split(r"(?<=[.!?])\s", primera, maxsplit=1)[0].rstrip(":")
    return oracion[:220].rsplit(" ", 1)[0] + "…" if len(oracion) > 220 else oracion


def _demo(pregunta: str, hallados: list[tuple[float, dict]], historial: list[dict]) -> dict:
    puntaje, mejor = hallados[0]
    if puntaje < 1.0:
        return {"respuesta": FUERA_DE_TEMA, "en_tema": False, "fuentes": [], "modo": "pista"}
    # Se traba si pide la explicación o si ya recibió una pista sobre la misma lección en las últimas preguntas.
    insiste = any(mejor["titulo"] in h.get("fuentes", []) for h in historial[-2:])
    if not (PIDE_EXPLICACION.search(pregunta) or insiste):
        idea = _primera_oracion(mejor["texto"])
        respuesta = (
            f"**Pista:** esto está en «{mejor['titulo']}». Empezá por esta idea: «{idea}».\n\n"
            "¿Cómo la aplicarías a tu pregunta? Si te trabás, escribime «no me sale» y te lo explico paso a paso.\n\n"
            "_Tutor en modo demo. Con la clave de Claude, las pistas y las explicaciones las escribe la IA._"
        )
        return {"respuesta": respuesta, "en_tema": True, "fuentes": _fuentes([mejor]), "modo": "pista"}
    # Explicación: dentro del fragmento, el párrafo que más comparte palabras con la pregunta.
    claves = set(terminos(pregunta)) | set(terminos(" ".join(h["pregunta"] for h in historial[-1:])))
    parrafos = [p for p in re.split(r"\n\s*\n", mejor["texto"]) if p.strip()]
    fragmento = max(parrafos, key=lambda p: len(claves & set(terminos(p)))) if parrafos else mejor["texto"]
    if len(fragmento) > 600:
        fragmento = fragmento[:600].rsplit(" ", 1)[0] + "…"
    if fragmento.count("```") % 2:  # no dejar un bloque de código abierto
        fragmento += "\n```"
    respuesta = (
        f"Te lo explico con la lección «{mejor['titulo']}»:\n\n{fragmento}\n\n"
        "_Tutor en modo demo: muestra el fragmento más relevante del material aprobado. Con la clave de Claude, "
        "explica con sus palabras._"
    )
    return {"respuesta": respuesta, "en_tema": True, "fuentes": _fuentes([mejor]), "modo": "explicacion"}
