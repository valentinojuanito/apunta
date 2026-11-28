"""Configuración leída del entorno (.env). Sin clave de Claude, todo corre en modo demo."""

import os
import secrets
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

# Sin SECRET_KEY (en tu compu), se usa una al azar: las sesiones se cierran cuando se reinicia la API.
_SECRETO_LOCAL = secrets.token_hex(32)


def _lista(valor: str) -> list[str]:
    """Separa por comas. Saca la barra final de cada dirección: el navegador manda el origen sin barra."""
    return [v.strip().rstrip("/") for v in valor.split(",") if v.strip()]


@dataclass(frozen=True)
class Config:
    database_url: str
    anthropic_api_key: str | None
    modelo_generacion: str
    modelo_tutor: str
    institucion_demo: str
    cors_origins: list[str] = field(default_factory=list)
    # PIN o clave del docente. Vacío = el panel docente queda abierto (solo para correrlo en tu compu).
    docente_pin: str = ""
    secret_key: str = ""
    # Código del curso de ejemplo, para que se pueda probar como estudiante.
    codigo_demo: str = "DEMO26"

    @property
    def ia_disponible(self) -> bool:
        return bool(self.anthropic_api_key)


def config() -> Config:
    return Config(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./apunta.db"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        modelo_generacion=os.getenv("MODELO_GENERACION", "claude-sonnet-5-5"),
        modelo_tutor=os.getenv("MODELO_TUTOR", "claude-haiku-5-5"),
        institucion_demo=os.getenv("INSTITUCION_DEMO", "Universidad (demo)"),
        cors_origins=_lista(os.getenv("CORS_ORIGINS", "http://localhost:3001,http://127.0.0.1:3001")),
        docente_pin=os.getenv("DOCENTE_PIN", ""),
        secret_key=os.getenv("SECRET_KEY") or _SECRETO_LOCAL,
        codigo_demo=os.getenv("CODIGO_DEMO", "DEMO26"),
    )
