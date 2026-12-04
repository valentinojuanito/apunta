"""Arma el recorrido de una materia a partir de su programa: módulos, lecciones y ejercicios.

Todo lo generado queda como borrador: el docente lo revisa y lo aprueba antes de que lo vean los estudiantes.
"""

import base64
import re
import time

import anthropic

from .config import Config
from .programa import ProgramaIlegible
from .tutor import IANoDisponible, armar_falla, clasificar, leer_json, registrar_falla

# Claude Sonnet 5.5 razona antes de responder si no se le dice nada (con esfuerzo high, el suyo por defecto) y ese
# razonamiento cuenta dentro de max_tokens: se podía comer el tope y dejar el JSON cortado o vacío. Sonnet 5.5 no
# acepta «disabled»; «between_tools» apaga el razonamiento previo con esfuerzo high o menos, así que todo el tope queda
# para la respuesta.
SIN_RAZONAMIENTO_PREVIO = {"type": "between_tools"}
# Sin razonamiento previo, si la respuesta llena los 16.000 tokens es que el programa es largo de verdad.
MUY_LARGO = "el programa es muy largo para armarlo de una vez: probá con las unidades solas"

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


async def generar(nombre: str, programa: str, cfg: Config, pdf: bytes | None = None) -> tuple[list[dict], str, str | None]:
    """Devuelve (módulos, origen, aviso). origen = «ia» o «demo». aviso explica si la IA no pudo armarlo."""
    if cfg.ia_disponible:
        try:
            return await _con_ia(nombre, programa, cfg, pdf), "ia", None
        except Exception as e:  # el docente igual se lleva un borrador con las unidades
            if len(programa.strip()) < 10:
                raise ProgramaIlegible("No se pudo leer el programa. Pegá el texto.") from e
            if isinstance(e, ProgramaIlegible):
                motivo = str(e)
            else:  # el motivo real (clave inválida, sin saldo, sin conexión…), también en los logs
                falla = clasificar(e)
                registrar_falla(falla, "recorrido")
                motivo = MUY_LARGO if falla.tipo == "cortada" else falla.motivo
            return _demo(programa), "demo", f"No se pudo armar con IA ({motivo}). Quedó un borrador simple con las unidades del programa."
    if len(programa.strip()) < 10:
        raise ProgramaIlegible("El PDF no tiene texto (parece un escaneo). Pegá el texto del programa.")
    return _demo(programa), "demo", None


REGLAS = (
    "Reglas:\n"
    "- Un módulo por unidad del programa (hasta 6), con un objetivo de una oración.\n"
    "- 2 o 3 lecciones por módulo. Cada lección: 200 a 350 palabras en markdown, castellano rioplatense "
    "neutro, con un ejemplo concreto; código en bloques si hace falta.\n"
    "- Cada lección lleva 1 ejercicio de opción múltiple (4 opciones, «correcta» es el índice desde 0, "
    "«criterio» vacío). La última lección de cada módulo suma 1 ejercicio abierto («opciones» vacío, "
    "«correcta» = -1, «criterio» = qué tiene que tener una buena respuesta).\n"
    "- Ignorá la bibliografía, la evaluación, el cronograma y los datos administrativos del programa.\n"
    "- No inventes datos que no se puedan verificar; si un tema del programa es ambiguo, cubrilo de forma "
    "general."
)


async def pedir_a_sonnet(cfg: Config, contenido: list[dict] | str, max_tokens: int, esquema: dict) -> dict:
    """Pide a Claude Sonnet un JSON, sin razonamiento previo. Cualquier falla es IANoDisponible, con la demora y, si
    llegó respuesta, cómo terminó (los mismos chequeos que el tutor)."""
    inicio, r = time.monotonic(), None
    try:
        r = await anthropic.AsyncAnthropic(api_key=cfg.anthropic_api_key).messages.create(
            model=cfg.modelo_generacion,
            max_tokens=max_tokens,
            thinking=SIN_RAZONAMIENTO_PREVIO,
            messages=[{"role": "user", "content": contenido}],
            extra_body={"output_config": {"format": {"type": "json_schema", "schema": esquema}}},
        )
        return leer_json(r, esquema["required"])
    except Exception as e:
        falla = armar_falla(e, inicio, r)
        if falla is e:
            raise
        raise falla from e


async def _con_ia(nombre: str, programa: str, cfg: Config, pdf: bytes | None) -> list[dict]:
    if pdf is not None and len(programa) < 300:
        # PDF escaneado o sin texto: Claude lo lee como documento.
        contenido: list[dict] | str = [
            {"type": "document",
             "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(pdf).decode()}},
            {"type": "text",
             "text": f"Armá el recorrido de aprendizaje de la materia «{nombre}» a partir del programa del PDF.\n\n{REGLAS}"},
        ]
    else:
        contenido = (
            f"Armá el recorrido de aprendizaje de la materia «{nombre}» a partir de este programa:\n\n"
            f"<programa>\n{programa}\n</programa>\n\n{REGLAS}"
        )
    datos = await pedir_a_sonnet(cfg, contenido, 16000, ESQUEMA)
    for m in datos["modulos"]:
        for lec in m["lecciones"]:
            for e in lec["ejercicios"]:
                if e["tipo"] == "abierta":
                    e["correcta"] = None
    if not datos["modulos"]:
        raise ProgramaIlegible("no encontró unidades en el programa")
    return datos["modulos"]


# ---------- Sin IA: un borrador con las unidades del programa ----------

ENCABEZADO = re.compile(
    r"^(?:unidad|m[oó]dulo|tema|bloque|eje|cap[ií]tulo)\s*(?:n[°º.]?\s*)?(\d{1,2}|[ivx]{1,5})\b\s*[.:)\-–—]?\s*(.*)$",
    re.I)
NUMERADA = re.compile(r"^(\d{1,2})\s*[.)\-–—]\s+(.{4,})$")
FUERA = re.compile(
    r"^(bibliograf|evaluaci|criterios? de|cronograma|metodolog|modalidad|carga horaria|requisitos|correlativ|"
    r"fundamentaci|objetivos?\b|propuesta did|r[ée]gimen|aprobaci|horarios?\b|equipo docente|docentes?\b)", re.I)
VINETA = re.compile(r"^[-•*▪◦·]\s*")
ROTULO = re.compile(r"^(contenidos?( m[ií]nimos)?|temas?)\s*:\s*", re.I)


def _unidades(programa: str) -> list[tuple[str, list[str]]]:
    """[(título, líneas de temas)] según los encabezados («Unidad 1», «Módulo II»…) o las líneas numeradas."""
    lineas = [linea.strip() for linea in programa.splitlines() if linea.strip()]
    for patron in (ENCABEZADO, NUMERADA):
        unidades: list[list] = []
        fuera = False
        for linea in lineas:
            m = patron.match(linea)
            if m:
                fuera = False
                unidades.append([m.group(2).strip(" .:-–—"), []])
            elif FUERA.match(linea):
                fuera = True
            elif unidades and not fuera:
                if not unidades[-1][0]:  # el título vino en la línea siguiente al encabezado
                    unidades[-1][0] = linea.rstrip(".")
                else:
                    unidades[-1][1].append(VINETA.sub("", linea))
        if unidades:
            return [(titulo, temas) for titulo, temas in unidades if titulo or temas]
    # Sin encabezados: cada línea es una unidad, salvo las secciones administrativas.
    salida, fuera = [], False
    for linea in lineas:
        if FUERA.match(linea):
            fuera = True
            continue
        if not fuera and len(linea) > 3:
            salida.append((VINETA.sub("", linea).rstrip("."), []))
    return salida


def _temas(titulo: str, lineas: list[str]) -> tuple[str, list[str]]:
    """Título corto de la unidad y hasta 3 temas para las lecciones."""
    oraciones = re.compile(r"\s*[.;•]\s+|\s*[.;]\s*$")
    if len(lineas) >= 2:  # una línea o viñeta por tema
        temas = [p for linea in lineas for p in oraciones.split(ROTULO.sub("", linea)) if p.strip()]
    else:
        if lineas:
            texto = ROTULO.sub("", lineas[0])
        elif ":" in titulo:  # «Qué es la IA generativa: usos y límites»
            titulo, texto = titulo.split(":", 1)
        elif "," in titulo:  # «Escribir buenos pedidos, ejemplos»
            titulo, texto = titulo.split(",", 1)
        else:
            texto = ""
        temas = [p for p in oraciones.split(texto) if p.strip()]
        if len(temas) < 2:
            temas = re.split(r",\s*", texto)
    temas = [p.strip(" .,:;-–—") for p in temas if len(p.strip(" .,:;-–—")) > 3]
    titulo = re.split(r"[,;:]", titulo)[0].strip() or titulo
    return titulo[:80], temas[:3]


def _mayuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _demo(programa: str) -> list[dict]:
    unidades = _unidades(programa)[:6] or [("Introducción a la materia", [])]
    modulos = []
    for titulo_unidad, lineas in unidades:
        titulo, temas = _temas(titulo_unidad, lineas)
        lecciones = []
        for tema in temas or [titulo]:
            lecciones.append({
                "titulo": _mayuscula(tema[:100]),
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
        modulos.append({"titulo": _mayuscula(titulo), "objetivo": f"Entender {titulo[:1].lower() + titulo[1:]}.",
                        "lecciones": lecciones})
    return modulos


# ---------- Actividades de una unidad a partir del material que subió el docente ----------

ESQUEMA_ACTIVIDADES = {
    "type": "object",
    "properties": {"actividades": {"type": "array", "items": EJERCICIO}},
    "required": ["actividades"],
    "additionalProperties": False,
}

# Hasta USD 0,15 por unidad con Claude Sonnet: hasta 120.000 caracteres de material (~55.000 tokens, a ~2,2
# caracteres por token) y hasta 4.000 de salida. Con una presentación de UADE, entre USD 0,02 y 0,06.
COSTO_ACTIVIDADES_USD = 0.15
MAX_MATERIAL_ACTIVIDADES = 120_000


async def generar_actividades(curso: str, unidad: str, textos: list[str], cfg: Config
                              ) -> tuple[list[dict], str, IANoDisponible | None]:
    """Ejercicios de práctica para una unidad, de lo más simple a lo más complejo. Devuelve (actividades, origen,
    falla): si la IA no responde, igual queda un borrador sin IA y `falla` dice por qué."""
    material = "\n\n---\n\n".join(textos)[:MAX_MATERIAL_ACTIVIDADES]
    if cfg.ia_disponible:
        try:
            return await _actividades_con_ia(curso, unidad, material, cfg), "ia", None
        except Exception as e:  # el docente igual se lleva un borrador, y sabe por qué
            return _actividades_demo(unidad, material), "demo", clasificar(e)
    return _actividades_demo(unidad, material), "demo", None


async def _actividades_con_ia(curso: str, unidad: str, material: str, cfg: Config) -> list[dict]:
    pedido = (
        f"Materia «{curso}», unidad «{unidad}». Este es el material que subió el docente:\n\n"
        f"<material>\n{material}\n</material>\n\n"
        "Armá 5 actividades de práctica basadas SOLO en ese material, ordenadas de la más simple a la más compleja: "
        "las 4 primeras de opción múltiple (4 opciones, «correcta» es el índice desde 0, «criterio» vacío) y la "
        "última abierta («opciones» vacío, «correcta» = -1, «criterio» = qué tiene que tener una buena respuesta). "
        "Enunciados cortos, en castellano rioplatense, que pidan aplicar lo aprendido y no solo recordar."
    )
    actividades = (await pedir_a_sonnet(cfg, pedido, 4000, ESQUEMA_ACTIVIDADES))["actividades"]
    for e in actividades:
        if e["tipo"] == "abierta":
            e["correcta"] = None
    if not actividades:
        raise ValueError("sin actividades")
    return actividades[:8]


def _actividades_demo(unidad: str, material: str) -> list[dict]:
    """Sin IA: preguntas armadas con oraciones del material, para que el docente las edite."""
    oraciones = [o.strip(" -•\n") for o in re.split(r"(?<=[.!?])\s+|\n", material)]
    oraciones = [o for o in oraciones if 40 <= len(o) <= 220 and not o.lower().startswith(("diapositiva", "notas:"))]
    actividades = []
    for o in oraciones[:4]:
        actividades.append({
            "tipo": "opcion",
            "enunciado": f"Según el material de la unidad, ¿esta afirmación es correcta?\n\n«{o}»",
            "opciones": ["Sí, es lo que dice el material", "No, dice lo contrario", "El material no habla de eso",
                         "Solo en algunos casos"],
            "correcta": 0,
            "criterio": "",
        })
    actividades.append({
        "tipo": "abierta",
        "enunciado": f"Explicá con tus palabras la idea principal de «{unidad}» y da un ejemplo propio.",
        "opciones": [],
        "correcta": None,
        "criterio": f"Explica la idea central de {unidad} con sus palabras y da un ejemplo concreto.",
    })
    return actividades
