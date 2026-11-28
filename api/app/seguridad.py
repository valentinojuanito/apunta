"""Acceso separado: el docente entra con su PIN y cada estudiante con el código del curso, un alias y un PIN propio.

Las sesiones son tokens firmados (HMAC con SECRET_KEY). El de un estudiante solo sirve para su curso.
"""

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from collections import defaultdict, deque

from fastapi import Header, HTTPException, Request

from .config import config

DIAS_DOCENTE = 30
DIAS_ALUMNO = 180


def _b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


def _desb64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _firma(cuerpo: str) -> str:
    return _b64(hmac.new(config().secret_key.encode(), cuerpo.encode(), hashlib.sha256).digest())


def firmar(datos: dict, dias: int) -> str:
    cuerpo = _b64(json.dumps({**datos, "exp": int(time.time()) + dias * 86400}).encode())
    return f"{cuerpo}.{_firma(cuerpo)}"


def leer(token: str) -> dict | None:
    try:
        cuerpo, firma = token.split(".", 1)
        if not hmac.compare_digest(firma, _firma(cuerpo)):
            return None
        datos = json.loads(_desb64(cuerpo))
    except (ValueError, json.JSONDecodeError):
        return None
    return datos if datos.get("exp", 0) > time.time() else None


def huella_pin(pin: str) -> str:
    """Si el docente cambia el PIN, las sesiones viejas dejan de servir."""
    return hashlib.sha256(f"apunta:{pin}".encode()).hexdigest()[:12]


def hash_pin(pin: str) -> str:
    sal = secrets.token_hex(8)
    return f"{sal}${hashlib.pbkdf2_hmac('sha256', pin.encode(), sal.encode(), 120_000).hex()}"


def pin_ok(pin: str, guardado: str | None) -> bool:
    if not guardado or "$" not in guardado:
        return False
    sal, valor = guardado.split("$", 1)
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", pin.encode(), sal.encode(), 120_000).hex(), valor)


def pin_docente_ok(dado: str, real: str) -> bool:
    return hmac.compare_digest(dado.strip().encode(), real.encode())


def normalizar_codigo(codigo: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", codigo.upper())


def normalizar_alias(alias: str) -> str:
    return re.sub(r"\s+", " ", alias).strip()


# ---------- Límite de intentos fallidos ----------

class Intentos:
    """Cuenta intentos fallidos por IP (y en total) para frenar a quien prueba PIN tras PIN."""

    def __init__(self, por_ip: int = 10, total: int = 60, ventana: int = 600):
        self.por_ip, self.total, self.ventana = por_ip, total, ventana
        self.fallos: dict[str, deque] = defaultdict(deque)
        self.todos: deque = deque()

    def _limpiar(self, cola: deque, ahora: float) -> None:
        while cola and cola[0] < ahora - self.ventana:
            cola.popleft()

    def revisar(self, ip: str) -> None:
        ahora = time.time()
        self._limpiar(self.fallos[ip], ahora)
        self._limpiar(self.todos, ahora)
        if len(self.fallos[ip]) >= self.por_ip or len(self.todos) >= self.total:
            raise HTTPException(429, "Demasiados intentos. Esperá unos minutos y probá de nuevo.")

    def fallo(self, ip: str) -> None:
        ahora = time.time()
        self.fallos[ip].append(ahora)
        self.todos.append(ahora)

    def reiniciar(self) -> None:
        self.fallos.clear()
        self.todos.clear()


intentos_docente = Intentos()
intentos_alumno = Intentos(total=300)


def ip_de(request: Request) -> str:
    """Detrás del proxy de Render, la IP real es la última que agrega el proxy."""
    reenviada = request.headers.get("x-forwarded-for", "")
    if reenviada:
        return reenviada.split(",")[-1].strip()
    return request.client.host if request.client else "?"


# ---------- Dependencias de las rutas ----------

def _token(authorization: str | None) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def solo_docente(authorization: str | None = Header(default=None)) -> None:
    pin = config().docente_pin
    if not pin:
        return  # en tu compu, sin PIN configurado
    datos = leer(_token(authorization))
    if not datos or datos.get("rol") != "docente" or datos.get("v") != huella_pin(pin):
        raise HTTPException(401, "Entrá con el PIN del docente.")


def solo_alumno(authorization: str | None = Header(default=None)) -> dict:
    datos = leer(_token(authorization))
    if not datos or datos.get("rol") != "alumno":
        raise HTTPException(401, "Entrá con el código del curso.")
    return {"alumno_id": datos["alumno_id"], "curso_id": datos["curso_id"]}
