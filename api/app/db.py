"""Modelo de datos. SQLite para la demo; con DATABASE_URL apuntando a Postgres funciona igual.

Privacidad desde el diseño: de cada estudiante se guarda solo un alias (sin nombre completo, foto ni email).
"""

import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from .config import config


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _id() -> str:
    return uuid.uuid4().hex[:12]


# Sin letras ni números que se confunden (0 y O, 1 e I), para dictarlo en clase.
ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def nuevo_codigo() -> str:
    return "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(6))


class Base(DeclarativeBase):
    pass


class Curso(Base):
    __tablename__ = "cursos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    nombre: Mapped[str] = mapped_column(String(120))
    institucion: Mapped[str] = mapped_column(String(120))
    docente: Mapped[str] = mapped_column(String(120), default="Docente")
    programa: Mapped[str] = mapped_column(Text, default="")
    origen: Mapped[str] = mapped_column(String(20), default="manual")  # manual | ia | demo
    # Código que el docente comparte con sus estudiantes para entrar al curso.
    codigo: Mapped[str] = mapped_column(String(12), unique=True, index=True, default=nuevo_codigo)
    # Cada lección y cada ejercicio se abren cuando el estudiante aprueba el anterior. El docente lo puede apagar.
    desbloqueo_progresivo: Mapped[bool] = mapped_column(Boolean, default=True)
    # Preguntas por día que cada estudiante le puede hacer al tutor.
    limite_diario: Mapped[int] = mapped_column(Integer, default=30)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    modulos: Mapped[list["Modulo"]] = relationship(
        back_populates="curso", cascade="all, delete-orphan", order_by="Modulo.orden")
    alumnos: Mapped[list["Alumno"]] = relationship(back_populates="curso", cascade="all, delete-orphan")
    materiales: Mapped[list["Material"]] = relationship(cascade="all, delete-orphan", order_by="Material.creado")


class Material(Base):
    """Material que sube el docente para una unidad (PDF, PowerPoint, Word o texto). Lo usa el tutor."""
    __tablename__ = "materiales"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    curso_id: Mapped[str] = mapped_column(ForeignKey("cursos.id"), index=True)
    modulo_id: Mapped[str | None] = mapped_column(ForeignKey("modulos.id"), nullable=True, index=True)
    nombre: Mapped[str] = mapped_column(String(200))
    tipo: Mapped[str] = mapped_column(String(10))  # pdf | pptx | docx | txt | texto
    texto: Mapped[str] = mapped_column(Text, default="")
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Modulo(Base):
    __tablename__ = "modulos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    curso_id: Mapped[str] = mapped_column(ForeignKey("cursos.id"))
    orden: Mapped[int] = mapped_column(Integer)
    titulo: Mapped[str] = mapped_column(String(200))
    objetivo: Mapped[str] = mapped_column(Text, default="")
    curso: Mapped[Curso] = relationship(back_populates="modulos")
    lecciones: Mapped[list["Leccion"]] = relationship(
        back_populates="modulo", cascade="all, delete-orphan", order_by="Leccion.orden")


class Leccion(Base):
    __tablename__ = "lecciones"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    modulo_id: Mapped[str] = mapped_column(ForeignKey("modulos.id"))
    orden: Mapped[int] = mapped_column(Integer)
    titulo: Mapped[str] = mapped_column(String(200))
    contenido: Mapped[str] = mapped_column(Text, default="")  # markdown
    minutos: Mapped[int] = mapped_column(Integer, default=10)
    aprobada: Mapped[bool] = mapped_column(Boolean, default=False)  # el docente la revisa antes de que la vean
    modulo: Mapped[Modulo] = relationship(back_populates="lecciones")
    ejercicios: Mapped[list["Ejercicio"]] = relationship(
        back_populates="leccion", cascade="all, delete-orphan", order_by="Ejercicio.orden")


class Ejercicio(Base):
    __tablename__ = "ejercicios"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    leccion_id: Mapped[str] = mapped_column(ForeignKey("lecciones.id"))
    orden: Mapped[int] = mapped_column(Integer)
    tipo: Mapped[str] = mapped_column(String(10))  # opcion | abierta
    enunciado: Mapped[str] = mapped_column(Text)
    opciones: Mapped[list] = mapped_column(JSON, default=list)
    correcta: Mapped[int | None] = mapped_column(Integer, nullable=True)
    criterio: Mapped[str] = mapped_column(Text, default="")  # qué tiene que tener una buena respuesta abierta
    leccion: Mapped[Leccion] = relationship(back_populates="ejercicios")


class Alumno(Base):
    __tablename__ = "alumnos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    curso_id: Mapped[str] = mapped_column(ForeignKey("cursos.id"))
    alias: Mapped[str] = mapped_column(String(60))
    # PIN que elige el estudiante para volver a entrar desde otro dispositivo (guardado con hash).
    pin_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    curso: Mapped[Curso] = relationship(back_populates="alumnos")


class Avance(Base):
    __tablename__ = "avances"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    alumno_id: Mapped[str] = mapped_column(ForeignKey("alumnos.id"))
    leccion_id: Mapped[str] = mapped_column(ForeignKey("lecciones.id"))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Entrega(Base):
    __tablename__ = "entregas"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    alumno_id: Mapped[str] = mapped_column(ForeignKey("alumnos.id"))
    ejercicio_id: Mapped[str] = mapped_column(ForeignKey("ejercicios.id"))
    respuesta: Mapped[str] = mapped_column(Text)
    puntaje: Mapped[int] = mapped_column(Integer)  # 0 a 100
    devolucion: Mapped[str] = mapped_column(Text, default="")
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Pregunta(Base):
    __tablename__ = "preguntas"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    alumno_id: Mapped[str] = mapped_column(ForeignKey("alumnos.id"))
    curso_id: Mapped[str] = mapped_column(ForeignKey("cursos.id"))
    texto: Mapped[str] = mapped_column(Text)
    respuesta: Mapped[str] = mapped_column(Text)
    fuentes: Mapped[list] = mapped_column(JSON, default=list)  # [{"leccion_id", "titulo"}]
    en_tema: Mapped[bool] = mapped_column(Boolean, default=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


_Session = None


def _url(url: str) -> str:
    """Neon y Render dan URLs postgres://; SQLAlchemy con psycopg 3 necesita postgresql+psycopg://."""
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url[len(prefijo):]
    return url


def _migrar(motor) -> None:
    """Agrega las columnas nuevas a una base creada con una versión anterior."""
    cols = {t: {c["name"] for c in inspect(motor).get_columns(t)} for t in ("cursos", "alumnos")}
    with motor.begin() as con:
        if "codigo" not in cols["cursos"]:
            con.execute(text("ALTER TABLE cursos ADD COLUMN codigo VARCHAR(12)"))
            for (curso_id,) in con.execute(text("SELECT id FROM cursos")).all():
                con.execute(text("UPDATE cursos SET codigo = :c WHERE id = :i"), {"c": nuevo_codigo(), "i": curso_id})
        if "pin_hash" not in cols["alumnos"]:
            con.execute(text("ALTER TABLE alumnos ADD COLUMN pin_hash VARCHAR(200)"))
        verdadero = "1" if motor.dialect.name == "sqlite" else "TRUE"
        if "desbloqueo_progresivo" not in cols["cursos"]:
            con.execute(text(f"ALTER TABLE cursos ADD COLUMN desbloqueo_progresivo BOOLEAN DEFAULT {verdadero}"))
        if "limite_diario" not in cols["cursos"]:
            con.execute(text("ALTER TABLE cursos ADD COLUMN limite_diario INTEGER DEFAULT 30"))


def iniciar(url: str | None = None, sembrar: bool = True) -> None:
    global _Session
    url = _url(url or config().database_url)
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    motor = create_engine(url, **kwargs)
    _Session = sessionmaker(bind=motor, expire_on_commit=False)
    Base.metadata.create_all(motor)
    _migrar(motor)
    if sembrar:
        from .semilla import sembrar_si_vacio

        sembrar_si_vacio()


def sesion():
    if _Session is None:
        iniciar()
    return _Session()
