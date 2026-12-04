"""API de Apuntá: recorridos de aprendizaje con IA, aprobados por el docente.

Acceso separado: las rutas del docente piden su PIN (DOCENTE_PIN) y las de cada estudiante, el token que
recibe al entrar con el código del curso. Un estudiante solo ve lecciones aprobadas de su propio curso.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from . import db
from .config import config
from .correccion import corregir_abierta, corregir_opcion
from .db import Alumno, Avance, Curso, Ejercicio, Entrega, Leccion, Material, Modulo, Pregunta, sesion
from .generador import COSTO_ACTIVIDADES_USD, generar, generar_actividades
from .programa import ProgramaIlegible, limpiar, texto_de_archivo, texto_de_pdf
from .resumen import COSTO_RESUMEN_USD, dudas_de_la_semana
from .seguridad import (
    DIAS_ALUMNO,
    DIAS_DOCENTE,
    firmar,
    hash_pin,
    huella_pin,
    intentos_alumno,
    intentos_docente,
    ip_de,
    normalizar_alias,
    normalizar_codigo,
    pin_docente_ok,
    pin_ok,
    solo_alumno,
    solo_docente,
)
from .semilla import crear_curso
from .tutor import IANoDisponible, falla_de_hoy, registrar_falla, responder

MAX_PDF = 10 * 1024 * 1024
MAX_ARCHIVO = 25 * 1024 * 1024
APROBADO = 60  # puntaje para aprobar un ejercicio y desbloquear el siguiente
ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
HISTORIAL_HORAS = 3  # el tutor solo tiene en cuenta las preguntas recientes del estudiante

TUTOR_NO_DISPONIBLE = "El tutor no está disponible en este momento. Probá de nuevo en unos minutos."
CORRECCION_NO_DISPONIBLE = ("No pudimos corregir tu respuesta en este momento y no se guardó. "
                            "Probá de nuevo en unos minutos.")


@asynccontextmanager
async def ciclo(app: FastAPI):
    db.iniciar()
    yield


app = FastAPI(title="Apuntá API", version="0.2.0", lifespan=ciclo)
app.add_middleware(CORSMiddleware, allow_origins=config().cors_origins, allow_methods=["*"], allow_headers=["*"])

docente = [Depends(solo_docente)]


# ---------- Esquemas ----------

class NuevoCurso(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    institucion: str = Field(min_length=2, max_length=120)
    docente: str = Field(default="Docente", max_length=120)
    programa: str = Field(min_length=10, max_length=20000)


class CambioLeccion(BaseModel):
    titulo: str | None = Field(default=None, max_length=200)
    contenido: str | None = None
    aprobada: bool | None = None


class EntradaDocente(BaseModel):
    pin: str = Field(min_length=1, max_length=100)


class EntradaAlumno(BaseModel):
    codigo: str = Field(min_length=4, max_length=20)
    alias: str = Field(min_length=2, max_length=40)
    pin: str = Field(pattern=r"^\d{4,8}$")


class Respuesta(BaseModel):
    respuesta: str = Field(min_length=1, max_length=5000)


class PreguntaTutor(BaseModel):
    pregunta: str = Field(min_length=2, max_length=1000)


class CambioCurso(BaseModel):
    desbloqueo_progresivo: bool | None = None
    limite_diario: int | None = Field(default=None, ge=1, le=500)


# ---------- Serialización ----------

def curso_dict(c: Curso, vista: str = "docente") -> dict:
    docente_ = vista == "docente"
    modulos = []
    for m in c.modulos:
        lecciones = []
        for lec in m.lecciones:
            if not docente_ and not lec.aprobada:
                continue
            ejercicios = []
            for e in lec.ejercicios:
                ej = {"id": e.id, "tipo": e.tipo, "enunciado": e.enunciado, "opciones": e.opciones}
                if docente_:
                    ej.update({"correcta": e.correcta, "criterio": e.criterio})
                ejercicios.append(ej)
            lecciones.append({"id": lec.id, "orden": lec.orden, "titulo": lec.titulo, "contenido": lec.contenido,
                              "minutos": lec.minutos, "aprobada": lec.aprobada, "ejercicios": ejercicios})
        if lecciones or docente_:
            datos_modulo = {"id": m.id, "orden": m.orden, "titulo": m.titulo, "objetivo": m.objetivo,
                            "lecciones": lecciones}
            if docente_:
                datos_modulo["materiales"] = [material_dict(x) for x in c.materiales if x.modulo_id == m.id]
            modulos.append(datos_modulo)
    todas = [lec for m in c.modulos for lec in m.lecciones]
    datos = {
        "id": c.id, "nombre": c.nombre, "institucion": c.institucion, "docente": c.docente, "origen": c.origen,
        "programa": c.programa if docente_ else None, "modulos": modulos,
        "lecciones_total": len(todas), "lecciones_aprobadas": sum(1 for lec in todas if lec.aprobada),
        "alumnos": len(c.alumnos),
    }
    if docente_:
        datos.update({"codigo": c.codigo, "desbloqueo_progresivo": c.desbloqueo_progresivo,
                      "limite_diario": c.limite_diario, "costo_actividades_usd": COSTO_ACTIVIDADES_USD,
                      "materiales_generales": [material_dict(x) for x in c.materiales if x.modulo_id is None],
                      "falla_ia": falla_ia()})
    return datos


def falla_ia() -> dict | None:
    """La última falla de la IA de hoy, para el aviso del panel docente. Vive en memoria: se borra al reiniciar."""
    f = falla_de_hoy(ZONA)
    if f is None:
        return None
    return {"hora": f["cuando"].astimezone(ZONA).strftime("%H:%M"), "motivo": f["motivo"], "donde": f["donde"]}


def material_dict(m: Material) -> dict:
    return {"id": m.id, "modulo_id": m.modulo_id, "nombre": m.nombre, "tipo": m.tipo, "caracteres": len(m.texto),
            "vista_previa": m.texto[:240], "creado": m.creado.isoformat()}


def _a_utc(f: datetime) -> datetime:
    return f if f.tzinfo else f.replace(tzinfo=timezone.utc)


def estado_alumno(s, c: Curso, alumno_id: str) -> dict:
    """Qué tiene abierto el estudiante. Con desbloqueo progresivo, cada lección se abre cuando aprobó la anterior
    (todos sus ejercicios con 60 o más y la lección completada), y cada ejercicio cuando aprobó el anterior."""
    completadas = {x.leccion_id for x in s.scalars(select(Avance).where(Avance.alumno_id == alumno_id))}
    mejores: dict[str, int] = {}
    for e in s.scalars(select(Entrega).where(Entrega.alumno_id == alumno_id)):
        mejores[e.ejercicio_id] = max(mejores.get(e.ejercicio_id, 0), e.puntaje)
    progresivo = c.desbloqueo_progresivo
    lecciones, ejercicios = {}, {}
    anteriores_aprobadas = True
    for lec in (lec for m in c.modulos for lec in m.lecciones if lec.aprobada):
        bloqueada = progresivo and not anteriores_aprobadas
        siguiente_abierto, todos = True, True
        for e in lec.ejercicios:
            aprobado = mejores.get(e.id, 0) >= APROBADO
            ejercicios[e.id] = {"bloqueado": bloqueada or (progresivo and not siguiente_abierto), "aprobado": aprobado}
            if not aprobado:
                todos, siguiente_abierto = False, False
        aprobada = lec.id in completadas and todos
        lecciones[lec.id] = {"bloqueada": bloqueada, "aprobada": aprobada, "ejercicios_aprobados": todos}
        anteriores_aprobadas = anteriores_aprobadas and aprobada
    return {"lecciones": lecciones, "ejercicios": ejercicios}


def curso_para_alumno(s, c: Curso, alumno_id: str) -> dict:
    """Vista del estudiante: lecciones aprobadas, con lo bloqueado sin contenido."""
    datos = curso_dict(c, "alumno")
    estado = estado_alumno(s, c, alumno_id)
    for m in datos["modulos"]:
        for lec in m["lecciones"]:
            le = estado["lecciones"][lec["id"]]
            lec.update({"bloqueada": le["bloqueada"], "aprobada_por_mi": le["aprobada"]})
            if le["bloqueada"]:
                lec.update({"contenido": "", "ejercicios": [{"id": e["id"], "tipo": e["tipo"], "bloqueado": True,
                                                            "enunciado": "", "opciones": []} for e in lec["ejercicios"]]})
                continue
            for e in lec["ejercicios"]:
                ee = estado["ejercicios"][e["id"]]
                e.update({"bloqueado": ee["bloqueado"], "aprobado": ee["aprobado"]})
                if ee["bloqueado"]:
                    e.update({"enunciado": "", "opciones": []})
    datos["desbloqueo_progresivo"] = c.desbloqueo_progresivo
    return datos


def preguntas_de_hoy(s, alumno_id: str) -> int:
    inicio = datetime.now(ZONA).replace(hour=0, minute=0, second=0, microsecond=0)
    desde = datetime.now(timezone.utc) - timedelta(days=2)
    fechas = s.scalars(select(Pregunta.fecha).where(Pregunta.alumno_id == alumno_id, Pregunta.fecha >= desde)).all()
    return sum(1 for f in fechas if _a_utc(f) >= inicio)


def pregunta_dict(p: Pregunta) -> dict:
    return {"id": p.id, "texto": p.texto, "respuesta": p.respuesta, "fuentes": p.fuentes, "en_tema": p.en_tema,
            "fecha": p.fecha.isoformat()}


def _curso(s, curso_id: str) -> Curso:
    c = s.get(Curso, curso_id)
    if c is None:
        raise HTTPException(404, "No existe ese curso")
    return c


def _leccion_del_alumno(s, leccion_id: str, yo: dict) -> Leccion:
    """Una lección aprobada del curso del estudiante. Las demás no existen para él."""
    lec = s.get(Leccion, leccion_id)
    if lec is None or not lec.aprobada or lec.modulo.curso_id != yo["curso_id"]:
        raise HTTPException(404, "No existe esa lección")
    return lec


# ---------- Públicas ----------

@app.get("/api/salud")
def salud() -> dict:
    cfg = config()
    return {"ok": True, "modo": "real" if cfg.ia_disponible else "demo", "pide_pin": bool(cfg.docente_pin)}


@app.post("/api/docente/entrar")
def entrar_docente(datos: EntradaDocente, request: Request) -> dict:
    ip = ip_de(request)
    intentos_docente.revisar(ip)
    pin = config().docente_pin
    if pin and not pin_docente_ok(datos.pin, pin):
        intentos_docente.fallo(ip)
        raise HTTPException(401, "PIN incorrecto.")
    return {"token": firmar({"rol": "docente", "v": huella_pin(pin)}, DIAS_DOCENTE)}


@app.post("/api/entrar")
def entrar_alumno(datos: EntradaAlumno, request: Request) -> dict:
    """Primera vez: crea al estudiante con su alias y su PIN. Después: vuelve a entrar con los mismos."""
    ip = ip_de(request)
    intentos_alumno.revisar(ip)
    alias = normalizar_alias(datos.alias)
    if len(alias) < 2:
        raise HTTPException(422, "Elegí un alias de al menos 2 letras.")
    with sesion() as s:
        curso = s.scalar(select(Curso).where(Curso.codigo == normalizar_codigo(datos.codigo)))
        if curso is None:
            intentos_alumno.fallo(ip)
            raise HTTPException(404, "No hay un curso con ese código. Revisalo con tu docente.")
        existente = s.scalar(select(Alumno).where(
            Alumno.curso_id == curso.id, func.lower(Alumno.alias) == alias.lower()))
        if existente is not None:
            if existente.pin_hash is None:
                raise HTTPException(409, "Ese alias ya está en uso en el curso. Elegí otro.")
            if not pin_ok(datos.pin, existente.pin_hash):
                intentos_alumno.fallo(ip)
                raise HTTPException(401, "Ese alias ya existe en el curso y el PIN no coincide. Si no sos vos, "
                                         "elegí otro alias.")
            alumno = existente
        else:
            alumno = Alumno(curso_id=curso.id, alias=alias, pin_hash=hash_pin(datos.pin))
            s.add(alumno)
            s.commit()
        token = firmar({"rol": "alumno", "alumno_id": alumno.id, "curso_id": curso.id}, DIAS_ALUMNO)
        return {"token": token, "alumno_id": alumno.id, "alias": alumno.alias, "curso_id": curso.id,
                "curso": curso.nombre}


# ---------- Docente ----------

@app.get("/api/docente/acceso", dependencies=docente)
def acceso_docente() -> dict:
    return {"ok": True}


@app.get("/api/cursos", dependencies=docente)
def listar_cursos() -> list[dict]:
    with sesion() as s:
        cursos = s.scalars(select(Curso).order_by(Curso.creado)).all()
        return [{k: v for k, v in curso_dict(c).items() if k not in ("modulos", "programa")} for c in cursos]


async def _crear_curso(nombre: str, institucion: str, docente_: str, programa: str, pdf: bytes | None) -> dict:
    try:
        modulos, origen, aviso = await generar(nombre, programa, config(), pdf)
    except ProgramaIlegible as e:
        raise HTTPException(422, str(e)) from e
    with sesion() as s:
        c = crear_curso(s, nombre, institucion, programa, modulos, origen, aprobadas=False)
        c.docente = docente_ or "Docente"
        s.commit()
        return {**curso_dict(c), "aviso": aviso}


@app.post("/api/cursos", status_code=201, dependencies=docente)
async def crear(nuevo: NuevoCurso) -> dict:
    """Crea el curso y arma el recorrido a partir del programa pegado. Todo queda en borrador."""
    return await _crear_curso(nuevo.nombre, nuevo.institucion, nuevo.docente, limpiar(nuevo.programa), None)


@app.post("/api/cursos/pdf", status_code=201, dependencies=docente)
async def crear_desde_pdf(
    nombre: str = Form(min_length=2, max_length=120),
    institucion: str = Form(min_length=2, max_length=120),
    docente_: str = Form(default="Docente", max_length=120, alias="docente"),
    archivo: UploadFile = File(...),
) -> dict:
    """Igual que el anterior, con el programa en PDF."""
    datos = await archivo.read(MAX_PDF + 1)
    if len(datos) > MAX_PDF:
        raise HTTPException(413, "El PDF pesa más de 10 MB. Probá exportarlo de nuevo o pegá el texto.")
    if not datos.startswith(b"%PDF"):
        raise HTTPException(422, "El archivo no es un PDF.")
    try:
        texto = texto_de_pdf(datos)
    except ProgramaIlegible as e:
        raise HTTPException(422, str(e)) from e
    return await _crear_curso(nombre, institucion, docente_, texto, datos)


@app.get("/api/cursos/{curso_id}", dependencies=docente)
def ver_curso(curso_id: str) -> dict:
    with sesion() as s:
        return curso_dict(_curso(s, curso_id))


@app.patch("/api/cursos/{curso_id}", dependencies=docente)
def configurar_curso(curso_id: str, cambio: CambioCurso) -> dict:
    """Desbloqueo progresivo y tope de preguntas por día al tutor."""
    with sesion() as s:
        c = _curso(s, curso_id)
        for campo, valor in cambio.model_dump(exclude_none=True).items():
            setattr(c, campo, valor)
        s.commit()
        return curso_dict(c)


@app.post("/api/cursos/{curso_id}/materiales", status_code=201, dependencies=docente)
async def subir_material(
    curso_id: str,
    modulo_id: str | None = Form(default=None),
    titulo: str | None = Form(default=None, max_length=200),
    texto: str | None = Form(default=None, max_length=200_000),
    archivo: UploadFile | None = File(default=None),
) -> dict:
    """Material de una unidad: PDF, PowerPoint (.pptx), Word (.docx), .txt o texto pegado. Lo usa el tutor."""
    if archivo is not None:
        datos = await archivo.read(MAX_ARCHIVO + 1)
        if len(datos) > MAX_ARCHIVO:
            raise HTTPException(413, "El archivo pesa más de 25 MB.")
        try:
            tipo, contenido = texto_de_archivo(archivo.filename or "archivo", datos)
        except ProgramaIlegible as e:
            raise HTTPException(422, str(e)) from e
        nombre = titulo or archivo.filename or "Material"
    elif texto and len(texto.strip()) >= 20:
        tipo, contenido, nombre = "texto", texto.strip(), titulo or "Texto pegado"
    else:
        raise HTTPException(422, "Subí un archivo o pegá al menos un párrafo de texto.")
    with sesion() as s:
        c = _curso(s, curso_id)
        if modulo_id and (s.get(Modulo, modulo_id) is None or s.get(Modulo, modulo_id).curso_id != c.id):
            raise HTTPException(404, "No existe esa unidad en el curso")
        m = Material(curso_id=c.id, modulo_id=modulo_id or None, nombre=nombre[:200], tipo=tipo, texto=contenido)
        s.add(m)
        s.commit()
        return material_dict(m)


@app.delete("/api/materiales/{material_id}", status_code=204, dependencies=docente)
def borrar_material(material_id: str) -> None:
    with sesion() as s:
        m = s.get(Material, material_id)
        if m is None:
            raise HTTPException(404, "No existe ese material")
        s.delete(m)
        s.commit()


@app.post("/api/modulos/{modulo_id}/actividades", status_code=201, dependencies=docente)
async def crear_actividades(modulo_id: str) -> dict:
    """Arma actividades de práctica con el material de la unidad. Quedan en borrador, en una lección nueva."""
    with sesion() as s:
        m = s.get(Modulo, modulo_id)
        if m is None:
            raise HTTPException(404, "No existe esa unidad")
        c = m.curso
        textos = [x.texto for x in c.materiales if x.modulo_id == m.id]
        if not textos:  # sin material subido, usa las lecciones de la unidad
            textos = [lec.contenido for lec in m.lecciones]
        curso_id, curso_nombre, unidad = c.id, c.nombre, m.titulo
    actividades, origen, falla = await generar_actividades(curso_nombre, unidad, textos, config())
    if falla:  # queda el borrador sin IA, pero el docente sabe por qué (en la lección, en el panel y en los logs)
        registrar_falla(falla, "actividades", curso_id)
    with sesion() as s:
        m = s.get(Modulo, modulo_id)
        leccion = Leccion(orden=len(m.lecciones) + 1, titulo=f"Actividades: {unidad}"[:200], minutos=15, aprobada=False,
                          contenido=("Actividades de práctica de la unidad. Se abren de a una: cuando aprobás una, "
                                     "se desbloquea la siguiente." if origen == "ia" else
                                     "**Borrador sin IA.** " + (f"La IA no respondió ({falla.motivo}). " if falla else "")
                                     + "Actividades armadas con oraciones del material: revisalas y editalas antes de "
                                     "aprobarlas."))
        for k, e in enumerate(actividades, start=1):
            leccion.ejercicios.append(Ejercicio(orden=k, tipo=e["tipo"], enunciado=e["enunciado"],
                                                opciones=e.get("opciones", []), correcta=e.get("correcta"),
                                                criterio=e.get("criterio", "")))
        m.lecciones.append(leccion)
        s.commit()
        return {**curso_dict(m.curso), "origen_actividades": origen,
                "motivo_actividades": falla.motivo if falla else None}


@app.post("/api/cursos/{curso_id}/dudas-semana", dependencies=docente)
async def dudas_semana(curso_id: str) -> dict:
    """Las 3 dudas más frecuentes de los últimos 7 días, para preparar la clase."""
    hace_una_semana = datetime.now(timezone.utc) - timedelta(days=7)
    with sesion() as s:
        c = _curso(s, curso_id)
        filas = s.scalars(select(Pregunta).where(Pregunta.curso_id == curso_id,
                                                 Pregunta.fecha >= hace_una_semana - timedelta(hours=3))).all()
        preguntas = [{"texto": p.texto, "en_tema": p.en_tema, "lecciones": [f["titulo"] for f in p.fuentes]}
                     for p in filas if _a_utc(p.fecha) >= hace_una_semana]
        nombre = c.nombre
    try:
        dudas, origen = await dudas_de_la_semana(nombre, preguntas, config())
    except IANoDisponible as e:
        registrar_falla(e, "resumen semanal", curso_id)
        raise HTTPException(503, f"No se pudo armar el resumen: {e.motivo}. Probá de nuevo en unos minutos.") from e
    return {"dudas": dudas, "origen": origen, "preguntas": len(preguntas), "costo_usd": COSTO_RESUMEN_USD}


@app.post("/api/cursos/{curso_id}/aprobar-todo", dependencies=docente)
def aprobar_todo(curso_id: str) -> dict:
    with sesion() as s:
        c = _curso(s, curso_id)
        for m in c.modulos:
            for lec in m.lecciones:
                lec.aprobada = True
        s.commit()
        return curso_dict(c)


@app.patch("/api/lecciones/{leccion_id}", dependencies=docente)
def cambiar_leccion(leccion_id: str, cambio: CambioLeccion) -> dict:
    with sesion() as s:
        lec = s.get(Leccion, leccion_id)
        if lec is None:
            raise HTTPException(404, "No existe esa lección")
        for campo, valor in cambio.model_dump(exclude_none=True).items():
            setattr(lec, campo, valor)
        s.commit()
        return {"id": lec.id, "titulo": lec.titulo, "contenido": lec.contenido, "aprobada": lec.aprobada}


@app.get("/api/cursos/{curso_id}/alumnos", dependencies=docente)
def listar_alumnos(curso_id: str) -> list[dict]:
    with sesion() as s:
        return [{"id": a.id, "alias": a.alias} for a in _curso(s, curso_id).alumnos]


@app.get("/api/cursos/{curso_id}/tablero", dependencies=docente)
def tablero(curso_id: str) -> dict:
    """Lo que ve el docente: avance de cada estudiante, lecciones más consultadas y preguntas fuera del material."""
    with sesion() as s:
        c = _curso(s, curso_id)
        aprobadas = {lec.id: lec.titulo for m in c.modulos for lec in m.lecciones if lec.aprobada}
        preguntas = s.scalars(select(Pregunta).where(Pregunta.curso_id == curso_id).order_by(Pregunta.fecha.desc())).all()
        alias = {a.id: a.alias for a in c.alumnos}
        filas = []
        for a in c.alumnos:
            avances = s.scalars(select(Avance).where(Avance.alumno_id == a.id)).all()
            entregas = s.scalars(select(Entrega).where(Entrega.alumno_id == a.id)).all()
            propias = [p for p in preguntas if p.alumno_id == a.id]
            hechas = {x.leccion_id for x in avances} & set(aprobadas)
            fechas = [x.fecha for x in avances] + [e.fecha for e in entregas] + [p.fecha for p in propias]
            filas.append({
                "id": a.id, "alias": a.alias,
                "avance": round(100 * len(hechas) / len(aprobadas)) if aprobadas else 0,
                "lecciones": len(hechas),
                "promedio": round(sum(e.puntaje for e in entregas) / len(entregas)) if entregas else None,
                "preguntas": len(propias),
                "ultima_actividad": max(fechas).isoformat() if fechas else None,
            })
        consultas: dict[str, int] = {}
        for p in preguntas:
            for f in p.fuentes:
                consultas[f["titulo"]] = consultas.get(f["titulo"], 0) + 1
        return {
            "curso": {"id": c.id, "nombre": c.nombre, "institucion": c.institucion,
                      "lecciones_aprobadas": len(aprobadas), "codigo": c.codigo},
            "alumnos": sorted(filas, key=lambda f: f["avance"], reverse=True),
            "mas_consultadas": [{"titulo": t, "veces": n}
                                for t, n in sorted(consultas.items(), key=lambda x: x[1], reverse=True)[:5]],
            "fuera_de_tema": [{"alias": alias.get(p.alumno_id, "?"), "texto": p.texto, "fecha": p.fecha.isoformat()}
                              for p in preguntas if not p.en_tema][:10],
            "recientes": [{"alias": alias.get(p.alumno_id, "?"), "texto": p.texto, "fecha": p.fecha.isoformat()}
                          for p in preguntas if p.en_tema][:10],
        }


# ---------- Estudiante (solo su curso) ----------

@app.get("/api/alumno")
def yo(yo: dict = Depends(solo_alumno)) -> dict:
    with sesion() as s:
        a = s.get(Alumno, yo["alumno_id"])
        if a is None:
            raise HTTPException(401, "Entrá con el código del curso.")
        avances = s.scalars(select(Avance).where(Avance.alumno_id == a.id)).all()
        entregas = s.scalars(select(Entrega).where(Entrega.alumno_id == a.id).order_by(Entrega.fecha)).all()
        preguntas = s.scalars(select(Pregunta).where(Pregunta.alumno_id == a.id).order_by(Pregunta.fecha)).all()
        curso = s.get(Curso, a.curso_id)
        return {
            "id": a.id, "alias": a.alias, "curso_id": a.curso_id,
            "preguntas_hoy": preguntas_de_hoy(s, a.id), "limite_diario": curso.limite_diario,
            "completadas": sorted({x.leccion_id for x in avances}),
            # la última entrega de cada ejercicio
            "entregas": {e.ejercicio_id: {"respuesta": e.respuesta, "puntaje": e.puntaje,
                                          "devolucion": e.devolucion} for e in entregas},
            "preguntas": [pregunta_dict(p) for p in preguntas],
        }


@app.get("/api/alumno/curso")
def curso_del_alumno(yo: dict = Depends(solo_alumno)) -> dict:
    with sesion() as s:
        return curso_para_alumno(s, _curso(s, yo["curso_id"]), yo["alumno_id"])


@app.post("/api/alumno/lecciones/{leccion_id}/completar")
def completar(leccion_id: str, yo: dict = Depends(solo_alumno)) -> dict:
    with sesion() as s:
        lec = _leccion_del_alumno(s, leccion_id, yo)
        c = lec.modulo.curso
        if c.desbloqueo_progresivo:
            estado = estado_alumno(s, c, yo["alumno_id"])["lecciones"][leccion_id]
            if estado["bloqueada"]:
                raise HTTPException(403, "Primero aprobá la lección anterior.")
            if not estado["ejercicios_aprobados"]:
                raise HTTPException(409, f"Para seguir, aprobá los ejercicios de esta lección ({APROBADO} puntos o más).")
        ya = s.scalar(select(Avance).where(Avance.alumno_id == yo["alumno_id"], Avance.leccion_id == leccion_id))
        if ya is None:
            s.add(Avance(alumno_id=yo["alumno_id"], leccion_id=leccion_id))
            s.commit()
        return {"ok": True}


@app.post("/api/alumno/ejercicios/{ejercicio_id}/responder")
async def responder_ejercicio(ejercicio_id: str, r: Respuesta, yo: dict = Depends(solo_alumno)) -> dict:
    with sesion() as s:
        e = s.get(Ejercicio, ejercicio_id)
        if e is None:
            raise HTTPException(404, "No existe ese ejercicio")
        lec = _leccion_del_alumno(s, e.leccion_id, yo)
        c = lec.modulo.curso
        if c.desbloqueo_progresivo and estado_alumno(s, c, yo["alumno_id"])["ejercicios"][e.id]["bloqueado"]:
            raise HTTPException(403, "Este ejercicio se abre cuando apruebes el anterior.")
        tipo, correcta, enunciado, criterio = e.tipo, e.correcta, e.enunciado, e.criterio
    if tipo == "opcion":
        puntaje, devolucion = corregir_opcion(correcta, r.respuesta)
    else:
        try:
            puntaje, devolucion, _ = await corregir_abierta(enunciado, criterio, r.respuesta, config())
        except IANoDisponible as falla:
            # Sin corrección no hay entrega: no se guarda un puntaje inventado.
            registrar_falla(falla, "corrección", yo["curso_id"])
            raise HTTPException(503, CORRECCION_NO_DISPONIBLE) from falla
    with sesion() as s:
        s.add(Entrega(alumno_id=yo["alumno_id"], ejercicio_id=ejercicio_id, respuesta=r.respuesta, puntaje=puntaje,
                      devolucion=devolucion))
        s.commit()
    return {"puntaje": puntaje, "devolucion": devolucion}


@app.post("/api/alumno/tutor")
async def tutor(p: PreguntaTutor, yo: dict = Depends(solo_alumno)) -> dict:
    with sesion() as s:
        c = _curso(s, yo["curso_id"])
        hechas = preguntas_de_hoy(s, yo["alumno_id"])
        if hechas >= c.limite_diario:
            raise HTTPException(429, f"Llegaste a las {c.limite_diario} preguntas de hoy. Mañana podés seguir: "
                                     "mientras tanto, repasá las lecciones o anotá la duda para la clase.")
        # Contexto del tutor, siempre en el mismo orden para que la caché sirva entre preguntas: lecciones aprobadas
        # por unidad, enunciados de sus ejercicios (sin respuestas ni criterios) y material por unidad.
        lecciones, ejercicios = [], []
        for m in c.modulos:
            for lec in m.lecciones:
                if lec.aprobada:
                    lecciones.append({"id": lec.id, "titulo": lec.titulo, "contenido": lec.contenido,
                                      "unidad": m.titulo})
                    ejercicios += [{"leccion": lec.titulo, "enunciado": e.enunciado} for e in lec.ejercicios]
        orden = {m.id: m.orden for m in c.modulos}
        materiales = [{"nombre": x.nombre, "texto": x.texto} for x in
                      sorted(c.materiales, key=lambda x: (orden.get(x.modulo_id, len(orden)), _a_utc(x.creado), x.id))]
        desde = datetime.now(timezone.utc) - timedelta(hours=HISTORIAL_HORAS)
        anteriores = s.scalars(select(Pregunta).where(Pregunta.alumno_id == yo["alumno_id"])
                               .order_by(Pregunta.fecha.desc()).limit(3)).all()
        historial = [{"pregunta": q.texto, "respuesta": q.respuesta, "fuentes": [f["titulo"] for f in q.fuentes]}
                     for q in reversed(anteriores) if _a_utc(q.fecha) >= desde]
        nombre, limite = c.nombre, c.limite_diario
    try:
        resultado = await responder(p.pregunta, nombre, config(), lecciones, materiales, ejercicios, historial)
    except IANoDisponible as e:
        # La pregunta no se guarda ni cuenta para el tope: el estudiante la puede volver a mandar.
        registrar_falla(e, "tutor", yo["curso_id"])
        raise HTTPException(503, TUTOR_NO_DISPONIBLE) from e
    with sesion() as s:
        preg = Pregunta(alumno_id=yo["alumno_id"], curso_id=yo["curso_id"], texto=p.pregunta,
                        respuesta=resultado["respuesta"], fuentes=resultado["fuentes"], en_tema=resultado["en_tema"])
        s.add(preg)
        s.commit()
        return {**pregunta_dict(preg), "modo": resultado.get("modo", "pista"), "ejercicio": resultado["ejercicio"],
                "restantes": max(0, limite - hechas - 1)}
