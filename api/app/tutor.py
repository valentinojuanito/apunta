"""Tutor con IA que responde solo con el contenido que aprobó el docente, y dice de qué lección sale cada respuesta.

Es socrático: con la teoría, primero da una pista y repregunta; si el estudiante se traba o pide la explicación,
explica completo y cita la lección. Con los ejercicios de Apuntá, los trabajos prácticos y las evaluaciones nunca da
el resultado final: guía el razonamiento.

Contexto: las lecciones aprobadas (en orden de unidad), los enunciados de los ejercicios (sin respuestas ni criterios)
y el material del docente van en un bloque fijo con caché de 1 hora. Si el curso pasa de MAX_CONTEXTO, el material
sale del bloque fijo y se suman los fragmentos más parecidos a la pregunta, sin caché. Usa Claude Haiku, sin
razonamiento previo (ver SIN_RAZONAMIENTO).

Sin clave, modo demo: búsqueda por palabras y respuestas armadas con el material. Con clave, si la IA falla no se
inventa nada: se lanza IANoDisponible con el motivo, y la API avisa.
Acá también está el cliente compartido de Claude que usan el tutor, la corrección y el resumen semanal.
"""

import asyncio
import json
import logging
import re
import time
from datetime import datetime, timezone

import anthropic

from .config import Config
from .texto import Buscador, fragmentar, terminos

log = logging.getLogger("apunta.ia")

# Solo pedidos explícitos de hacer el trabajo; «dame un ejercicio para practicar» lo responde el modelo.
PEDIDO_DE_TAREA = re.compile(
    r"\b(haceme|hac[eé](me|lo)?|resolveme|resolv[eé](me|lo)?|complet[aá]me|termin[aá]me)\b.{0,40}?"
    r"\b(tp|trabajo pr[aá]ctico|parcial|examen|evaluaci[oó]n|tarea)\b"
    r"|\b(pas[aá]me|dame|mand[aá]me)\b.{0,20}?\blas respuestas\b",
    re.IGNORECASE)
PIDE_EXPLICACION = re.compile(
    r"no (lo )?entiendo|no entend|expli(c|q)|no me sale|me trab|no s[eé] c[oó]mo|no lo veo|sigo sin|dame la respuesta",
    re.IGNORECASE)

# Hasta este tamaño va todo el curso en el bloque con caché. Medido con Haiku 5.5 en el curso de UADE: unos 2,3
# caracteres por token (75.500 caracteres, ~33.400 tokens). 180.000 caracteres son unos 80.000 tokens, debajo de los
# 100.000 a partir de los cuales Claude Haiku 5.5 cobra 5 veces más toda la consulta, caché incluida. Si no entra, el
# material va en fragmentos sin caché.
MAX_CONTEXTO = 180_000
FRAGMENTOS_SIN_CACHE = 6
TURNOS_DE_HISTORIAL = 3
CACHE_1_HORA = {"type": "ephemeral", "ttl": "1h"}

# 25 s por intento y 1 reintento, con un tope de 30 s en total. Render deja que una respuesta tarde hasta 100 minutos y
# uvicorn no corta pedidos, así que manda este tope.
TIMEOUT_INTENTO = 25.0
REINTENTOS = 1
TOPE_TOTAL = 30.0

ESQUEMA = {
    "type": "object",
    "properties": {
        "respuesta": {"type": "string"},
        "en_tema": {"type": "boolean"},
        "modo": {"type": "string", "enum": ["pista", "explicacion"]},
        "ejercicio": {"type": "boolean"},
        "lecciones": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["respuesta", "en_tema", "modo", "ejercicio", "lecciones"],
    "additionalProperties": False,
}

FUERA_DE_TEMA = "Eso no está en el material de la materia. Consultalo con tu docente o buscalo en otra fuente."
TAREA = "No puedo hacer el trabajo por vos, pero te ayudo a entender los temas. ¿Qué parte te cuesta?"

INSTRUCCIONES = (
    "Sos el tutor de la materia «{curso}». Respondés en castellano rioplatense, con voseo, claro y breve (hasta 120 "
    "palabras). Usás SOLO el contenido del curso que está más abajo: las lecciones aprobadas por el docente y su "
    "material. Si la respuesta no está ahí, en_tema es false: decí que no está en el material y que lo consulte con "
    "su docente. No completes con lo que sepas por fuera del material.\n\n"
    "Teoría (los conceptos de las lecciones y del material). Por defecto das una pista concreta basada en el "
    "contenido y hacés una pregunta para que el estudiante razone el paso siguiente (modo «pista»). Si en la "
    "conversación ya le diste una pista sobre lo mismo y sigue trabado, o si pide la explicación («no entiendo», "
    "«explicámelo», «no me sale»), explicá completo, con un ejemplo, y nombrá la lección de donde sale (modo "
    "«explicacion»).\n\n"
    "Ejercicios y evaluaciones. Los ejercicios de Apuntá (los de <ejercicios>: preguntas de repaso y actividades), "
    "los trabajos prácticos, los parciales y las evaluaciones los resuelve el estudiante. Si la pregunta es sobre uno "
    "de ellos o pega su consigna, ejercicio es true y NUNCA das el resultado final, aunque insista: ni la opción "
    "correcta, ni el número, ni la respuesta desarrollada, ni confirmás si la opción que eligió es la correcta. Sí "
    "podés nombrar el concepto y la lección, explicar el método con otros datos (un ejemplo con números distintos) y "
    "revisar su razonamiento paso a paso, marcando dónde revisar. Si pide un ejercicio para practicar, proponé uno "
    "nuevo, distinto de los de <ejercicios>.\n\n"
    "En «lecciones» ponés los títulos exactos de las lecciones o materiales que usaste."
)


# ---------- Cliente compartido y fallas ----------

MOTIVOS = {
    "clave": "clave inválida",
    "saldo": "sin saldo",
    "limite": "límite de uso",
    "saturado": "Claude saturado",
    "timeout": "sin respuesta en 30 s",
    "respuesta": "respuesta inválida",
    "cortada": "respuesta demasiado larga",
    "vacia": "respuesta vacía",
    "rechazo": "Claude se negó a responder",
    "conexion": "sin conexión con Claude",
    "api": "error de la API de Claude",
}
# Con estas paradas la salida puede venir incompleta o fuera del esquema: se avisa eso, no «respuesta inválida».
PARADAS = {"max_tokens": "cortada", "refusal": "rechazo"}
# Claude Haiku 5.5 razona antes de responder si no se le dice nada (thinking adaptativo, oculto) y esos tokens cuentan
# dentro de max_tokens: con 800, el razonamiento puede gastarlos todos y la respuesta llega sin texto. El tutor, la
# corrección y el resumen responden con el material que ya tienen, así que van sin razonamiento: más rápidos y dentro
# del costo estimado. Haiku 5.5 lo acepta con esfuerzo high o menos (el suyo por defecto es medium).
SIN_RAZONAMIENTO = {"type": "disabled"}


class IANoDisponible(Exception):
    """La IA está configurada pero no respondió bien. `motivo` es para mostrar; `tipo`, `codigo`, `demora`, `detalle`
    (cómo terminó la respuesta, sin su texto) y `uso` (sus tokens, si llegó), para los logs y los costos."""

    def __init__(self, tipo: str, codigo: int | None = None):
        self.tipo, self.codigo, self.demora, self.detalle, self.uso = tipo, codigo, 0.0, "", None
        self.motivo = MOTIVOS[tipo]
        super().__init__(self.motivo)


def clasificar(e: BaseException) -> IANoDisponible:
    if isinstance(e, IANoDisponible):
        return e
    if isinstance(e, (TimeoutError, asyncio.TimeoutError, anthropic.APITimeoutError)):
        return IANoDisponible("timeout")
    if isinstance(e, anthropic.APIConnectionError):
        return IANoDisponible("conexion")
    if isinstance(e, anthropic.APIStatusError):
        codigo, texto = e.status_code, str(e).lower()
        if codigo in (401, 403):
            return IANoDisponible("clave", codigo)
        if codigo == 429:
            return IANoDisponible("limite", codigo)
        if "credit balance" in texto or "billing" in texto:
            return IANoDisponible("saldo", codigo)
        if codigo == 529 or codigo >= 500:
            return IANoDisponible("saturado", codigo)
        return IANoDisponible("api", codigo)
    if isinstance(e, (ValueError, KeyError, TypeError)):  # incluye el JSON roto
        return IANoDisponible("respuesta")
    return IANoDisponible("api")


_compartido: tuple[object, str, anthropic.AsyncAnthropic] | None = None


def cliente(cfg: Config) -> anthropic.AsyncAnthropic:
    """Un solo cliente para toda la API, que reusa las conexiones. Se rehace si cambia la clave o el event loop."""
    global _compartido
    loop = asyncio.get_running_loop()
    if _compartido is None or _compartido[0] is not loop or _compartido[1] != cfg.anthropic_api_key:
        nuevo = anthropic.AsyncAnthropic(api_key=cfg.anthropic_api_key, max_retries=REINTENTOS,
                                         timeout=anthropic.Timeout(TIMEOUT_INTENTO, connect=5.0))
        _compartido = (loop, cfg.anthropic_api_key, nuevo)
    return _compartido[2]


def como_termino(r) -> str:
    """Cómo terminó una respuesta, sin su texto: la parada, los tipos de bloque y los tokens de salida."""
    categoria = getattr(getattr(r, "stop_details", None), "category", None)
    bloques = ", ".join(str(getattr(b, "type", "?")) for b in getattr(r, "content", None) or []) or "ninguno"
    texto = f"parada {getattr(r, 'stop_reason', None) or '-'}" + (f" ({categoria})" if categoria else "")
    texto += f", bloques: {bloques}"
    uso = getattr(r, "usage", None)
    salida = getattr(uso, "output_tokens", None)
    razonamiento = getattr(getattr(uso, "output_tokens_details", None), "thinking_tokens", None)
    if salida is not None:
        texto += f", {salida} tokens de salida" + (f" ({razonamiento} de razonamiento)" if razonamiento else "")
    return texto


def uso_de(r, inicio: float) -> dict:
    """La demora desde `inicio` y los tokens de una respuesta de Claude."""
    u = getattr(r, "usage", None)
    return {"demora": time.monotonic() - inicio, "entrada": getattr(u, "input_tokens", 0) or 0,
            "salida": getattr(u, "output_tokens", 0) or 0,
            "cache_escrita": getattr(u, "cache_creation_input_tokens", 0) or 0,
            "cache_leida": getattr(u, "cache_read_input_tokens", 0) or 0}


def leer_json(r, requeridos: list[str]) -> dict:
    """El JSON de una respuesta de Claude. Si vino cortada, rechazada o sin texto, IANoDisponible con ese motivo; si no
    es JSON o le faltan campos, ValueError («respuesta inválida»). Lo usan el tutor y el generador."""
    if r.stop_reason in PARADAS:
        raise IANoDisponible(PARADAS[r.stop_reason])
    texto = "".join(b.text for b in r.content if b.type == "text")
    if not texto.strip():  # por ejemplo, solo un bloque de razonamiento
        raise IANoDisponible("vacia")
    datos = json.loads(texto)
    if not isinstance(datos, dict) or any(k not in datos for k in requeridos):
        raise ValueError("faltan campos en la respuesta")
    return datos


def armar_falla(e: BaseException, inicio: float, r=None) -> IANoDisponible:
    """La falla clasificada, con la demora desde `inicio` y, si llegó respuesta, cómo terminó y sus tokens."""
    falla = clasificar(e)
    falla.demora = time.monotonic() - inicio
    if r is not None:
        falla.detalle, falla.uso = como_termino(r), uso_de(r, inicio)
    return falla


async def pedir_json(cfg: Config, modelo: str, max_tokens: int, mensajes: list[dict], esquema: dict,
                     sistema: list[dict] | None = None) -> tuple[dict, dict]:
    """Pide a Claude una respuesta en JSON, sin razonamiento previo. Devuelve (datos, uso). Cualquier falla es
    IANoDisponible, con el detalle de cómo terminó la respuesta si llegó."""
    inicio = time.monotonic()
    pedido = {"model": modelo, "max_tokens": max_tokens, "messages": mensajes, "thinking": SIN_RAZONAMIENTO,
              "extra_body": {"output_config": {"format": {"type": "json_schema", "schema": esquema}}}}
    if sistema:
        pedido["system"] = sistema
    r = None
    try:
        r = await asyncio.wait_for(cliente(cfg).messages.create(**pedido), TOPE_TOTAL)
        datos = leer_json(r, esquema["required"])
    except Exception as e:
        falla = armar_falla(e, inicio, r)
        if falla is e:
            raise
        raise falla from e
    return datos, uso_de(r, inicio)


ULTIMA_FALLA: dict | None = None


def registrar_falla(falla: IANoDisponible, donde: str, curso_id: str | None = None) -> None:
    """Deja la falla en los logs (tipo, código, demora, curso y cómo terminó la respuesta; nunca el texto del
    estudiante) y en memoria, para el aviso del panel docente. La memoria se limpia al reiniciar la API."""
    global ULTIMA_FALLA
    ULTIMA_FALLA = {"cuando": datetime.now(timezone.utc), "motivo": falla.motivo, "donde": donde, "curso_id": curso_id}
    log.warning("Falla de IA en %s: %s (tipo=%s, código=%s, demora=%.1f s, curso=%s)%s",
                donde, falla.motivo, falla.tipo, falla.codigo or "-", falla.demora, curso_id or "-",
                f" — {falla.detalle}" if falla.detalle else "")


def falla_de_hoy(zona) -> dict | None:
    """La última falla de la IA, si fue hoy (en la zona horaria del curso)."""
    if ULTIMA_FALLA and ULTIMA_FALLA["cuando"].astimezone(zona).date() == datetime.now(zona).date():
        return ULTIMA_FALLA
    return None


# ---------- Contexto ----------

def _attr(valor: str) -> str:
    return str(valor).replace('"', "'")


def material(lecciones: list[dict], materiales: list[dict] | None = None) -> list[dict]:
    """Fragmentos para buscar por palabras: [{"texto", "leccion_id", "titulo"}].
    Los materiales que sube el docente no son lecciones: llevan leccion_id vacío."""
    docs = []
    for lec in lecciones:
        for frag in fragmentar(lec["contenido"]):
            docs.append({"texto": frag, "leccion_id": lec["id"], "titulo": lec["titulo"]})
    for m in materiales or []:
        for frag in fragmentar(m["texto"]):
            docs.append({"texto": frag, "leccion_id": "", "titulo": f"Material: {m['nombre']}"})
    return docs


def bloque_fijo(lecciones: list[dict], ejercicios: list[dict]) -> str:
    """Lecciones aprobadas en orden de unidad y enunciados de sus ejercicios. Nunca respuestas ni criterios."""
    partes = [f'<leccion titulo="{_attr(lec["titulo"])}" unidad="{_attr(lec.get("unidad", ""))}">\n'
              f'{lec["contenido"]}\n</leccion>' for lec in lecciones]
    if ejercicios:
        lista = "\n".join(f'<ejercicio leccion="{_attr(e["leccion"])}">{e["enunciado"]}</ejercicio>'
                          for e in ejercicios)
        partes.append(f"<ejercicios>\n{lista}\n</ejercicios>")
    return "\n\n".join(partes)


def bloque_material(materiales: list[dict]) -> str:
    return "\n\n".join(f'<material titulo="Material: {_attr(m["nombre"])}">\n{m["texto"]}\n</material>'
                       for m in materiales)


def contexto(lecciones: list[dict], ejercicios: list[dict], materiales: list[dict], consulta: str) -> tuple[str, str]:
    """(con caché, sin caché). Si todo entra en MAX_CONTEXTO, va entero en el bloque con caché. Si no, en ese bloque
    quedan las lecciones y los ejercicios, y del material van los fragmentos más parecidos a la consulta."""
    fijo = bloque_fijo(lecciones, ejercicios)
    if not materiales:
        return fijo, ""
    completo = f"{fijo}\n\n{bloque_material(materiales)}"
    if len(completo) <= MAX_CONTEXTO:
        return completo, ""
    hallados = Buscador(material([], materiales)).buscar(consulta, cuantos=FRAGMENTOS_SIN_CACHE)
    variable = "\n\n".join(f'<material titulo="{_attr(d["titulo"])}">\n{d["texto"]}\n</material>' for _, d in hallados)
    return fijo, variable


def _catalogo(lecciones: list[dict], materiales: list[dict]) -> list[dict]:
    return ([{"titulo": lec["titulo"], "leccion_id": lec["id"]} for lec in lecciones]
            + [{"titulo": f"Material: {m['nombre']}", "leccion_id": ""} for m in materiales])


def _fuentes(docs: list[dict], titulos: list[str] | None = None) -> list[dict]:
    vistas: dict[str, dict] = {}
    for d in docs:
        if titulos is None or d["titulo"] in titulos:
            vistas.setdefault(d["titulo"], {"leccion_id": d["leccion_id"], "titulo": d["titulo"]})
    return list(vistas.values())


# ---------- Respuesta ----------

async def responder(pregunta: str, curso: str, cfg: Config, lecciones: list[dict], materiales: list[dict] | None = None,
                    ejercicios: list[dict] | None = None, historial: list[dict] | None = None) -> dict:
    """lecciones: las aprobadas, en orden de unidad ({"id", "titulo", "contenido", "unidad"}).
    materiales: {"nombre", "texto"}. ejercicios: enunciados de las lecciones aprobadas, sin respuestas ni criterios
    ({"leccion", "enunciado"}). historial: preguntas recientes, de la más vieja a la más nueva
    ({"pregunta", "respuesta", "fuentes": [títulos]}).
    Devuelve {"respuesta", "en_tema", "modo", "ejercicio", "fuentes"} y, si respondió la IA, "uso".
    Si hay clave y la IA falla, lanza IANoDisponible."""
    materiales, ejercicios, historial = materiales or [], ejercicios or [], historial or []
    if PEDIDO_DE_TAREA.search(pregunta):
        return {"respuesta": TAREA, "en_tema": False, "fuentes": [], "modo": "pista", "ejercicio": True}
    # «No me sale» no tiene palabras del tema: se busca junto con la pregunta anterior.
    consulta = pregunta
    if historial and (PIDE_EXPLICACION.search(pregunta) or len(terminos(pregunta)) < 2):
        consulta = f"{historial[-1]['pregunta']} {pregunta}"
    if cfg.ia_disponible:
        return await _con_ia(pregunta, consulta, curso, cfg, lecciones, materiales, ejercicios, historial)
    # Modo demo: sin la IA, lo que no aparece en el material se corta acá.
    hallados = Buscador(material(lecciones, materiales)).buscar(consulta, cuantos=4)
    if not hallados:
        return {"respuesta": FUERA_DE_TEMA, "en_tema": False, "fuentes": [], "modo": "pista", "ejercicio": False}
    return _demo(pregunta, hallados, historial)


async def _con_ia(pregunta: str, consulta: str, curso: str, cfg: Config, lecciones: list[dict],
                  materiales: list[dict], ejercicios: list[dict], historial: list[dict]) -> dict:
    fijo, variable = contexto(lecciones, ejercicios, materiales, consulta)
    sistema = [
        {"type": "text", "text": INSTRUCCIONES.format(curso=curso)},
        # Igual para todas las preguntas del curso: se escribe una vez y se lee a una décima parte del precio.
        {"type": "text", "text": f"Contenido del curso:\n\n{fijo}", "cache_control": CACHE_1_HORA},
    ]
    if variable:
        sistema.append({"type": "text", "text": f"Fragmentos del material de clase relacionados:\n\n{variable}"})
    mensajes = []
    for h in historial[-TURNOS_DE_HISTORIAL:]:
        mensajes += [{"role": "user", "content": h["pregunta"]}, {"role": "assistant", "content": h["respuesta"]}]
    mensajes.append({"role": "user", "content": pregunta})
    datos, uso = await pedir_json(cfg, cfg.modelo_tutor, 800, mensajes, ESQUEMA, sistema)
    en_tema = bool(datos["en_tema"])
    return {
        "respuesta": str(datos["respuesta"]).strip() or FUERA_DE_TEMA,
        "en_tema": en_tema,
        "modo": datos["modo"] if datos["modo"] in ("pista", "explicacion") else "pista",
        "ejercicio": bool(datos["ejercicio"]),
        "fuentes": _fuentes(_catalogo(lecciones, materiales), datos["lecciones"]) if en_tema else [],
        "uso": uso,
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
        return {"respuesta": FUERA_DE_TEMA, "en_tema": False, "fuentes": [], "modo": "pista", "ejercicio": False}
    # Se traba si pide la explicación o si ya recibió una pista sobre la misma lección en las últimas preguntas.
    insiste = any(mejor["titulo"] in h.get("fuentes", []) for h in historial[-2:])
    if not (PIDE_EXPLICACION.search(pregunta) or insiste):
        idea = _primera_oracion(mejor["texto"])
        respuesta = (
            f"**Pista:** esto está en «{mejor['titulo']}». Empezá por esta idea: «{idea}».\n\n"
            "¿Cómo la aplicarías a tu pregunta? Si te trabás, escribime «no me sale» y te lo explico paso a paso.\n\n"
            "_Tutor en modo demo. Con la clave de Claude, las pistas y las explicaciones las escribe la IA._"
        )
        return {"respuesta": respuesta, "en_tema": True, "fuentes": _fuentes([mejor]), "modo": "pista",
                "ejercicio": False}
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
    return {"respuesta": respuesta, "en_tema": True, "fuentes": _fuentes([mejor]), "modo": "explicacion",
            "ejercicio": False}
