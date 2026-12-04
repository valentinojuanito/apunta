"""Corrección de ejercicios: los de opción múltiple, al instante; los abiertos, con IA según el criterio del docente.

Sin clave, los abiertos se corrigen en modo demo (por palabras clave, y se avisa). Con clave, si la IA falla no se
corrige por palabras: se lanza IANoDisponible y la entrega no se guarda.
"""

from .config import Config
from .texto import terminos
from .tutor import pedir_json

ESQUEMA = {
    "type": "object",
    "properties": {"puntaje": {"type": "integer"}, "devolucion": {"type": "string"}},
    "required": ["puntaje", "devolucion"],
    "additionalProperties": False,
}


def corregir_opcion(correcta: int | None, respuesta: str) -> tuple[int, str]:
    try:
        elegida = int(respuesta)
    except ValueError:
        return 0, "Elegí una de las opciones."
    if elegida == correcta:
        return 100, "¡Bien! Es correcta."
    return 0, "No es esa. Releé la lección y probá de nuevo."


async def corregir_abierta(enunciado: str, criterio: str, respuesta: str,
                           cfg: Config) -> tuple[int, str, dict | None]:
    """(puntaje, devolución, uso). El uso (tokens y demora) es None en modo demo.
    Si hay clave y la IA falla, lanza IANoDisponible."""
    if cfg.ia_disponible:
        return await _con_ia(enunciado, criterio, respuesta, cfg)
    puntaje, devolucion = _demo(criterio, respuesta)
    return puntaje, devolucion, None


async def _con_ia(enunciado: str, criterio: str, respuesta: str, cfg: Config) -> tuple[int, str, dict]:
    mensajes = [{
        "role": "user",
        "content": (
            f"Consigna: {enunciado}\nCriterio del docente: {criterio}\n\nRespuesta del estudiante:\n{respuesta}\n\n"
            "Poné un puntaje de 0 a 100 según el criterio y una devolución breve (2 o 3 oraciones) en "
            "castellano rioplatense: qué está bien y qué le falta. No des la respuesta completa."
        ),
    }]
    datos, uso = await pedir_json(cfg, cfg.modelo_tutor, 500, mensajes, ESQUEMA)
    return max(0, min(100, int(datos["puntaje"]))), str(datos["devolucion"]), uso


def _demo(criterio: str, respuesta: str) -> tuple[int, str]:
    if len(respuesta.split()) < 8:
        return 20, "La respuesta es muy corta. Desarrollá un poco más tu idea. (Corrección automática de demo.)"
    claves = set(terminos(criterio))
    usadas = claves & set(terminos(respuesta))
    proporcion = len(usadas) / len(claves) if claves else 0
    puntaje = round(40 + 60 * min(1.0, proporcion * 2))
    if puntaje >= 80:
        devolucion = "Muy bien: tu respuesta cubre lo central."
    elif puntaje >= 60:
        devolucion = f"Vas bien. Para completarla, revisá este criterio: {criterio}"
    else:
        devolucion = f"Revisá la lección. Una buena respuesta tendría que cubrir esto: {criterio}"
    return puntaje, devolucion + " (Corrección automática de demo.)"
