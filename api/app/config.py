"""Configuración leída del entorno (.env). Sin clave de Claude, todo corre en modo demo."""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    database_url: str
    anthropic_api_key: str | None
    modelo_generacion: str
    modelo_tutor: str
    institucion_demo: str
    cors_origins: list[str] = field(default_factory=list)

    @property
    def ia_disponible(self) -> bool:
        return bool(self.anthropic_api_key)


def config() -> Config:
    return Config(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./tiza.db"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        modelo_generacion=os.getenv("MODELO_GENERACION", "claude-sonnet-5-5"),
        modelo_tutor=os.getenv("MODELO_TUTOR", "claude-haiku-5-5"),
        institucion_demo=os.getenv("INSTITUCION_DEMO", "Universidad (demo)"),
        cors_origins=[
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:3001,http://127.0.0.1:3001").split(",")
            if o.strip()
        ],
    )
