"""API de Tiza: recorridos de aprendizaje con IA, aprobados por el docente."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import db
from .config import config
from .correccion import corregir_abierta, corregir_opcion
from .db import Alumno, Avance, Curso, Ejercicio, Entrega, Leccion, Pregunta, sesion
from .generador import generar
from .semilla import crear_curso
from .tutor import material, responder


@asynccontextmanager
async def ciclo(app: FastAPI):
    db.iniciar()
    yield


app = FastAPI(title="Tiza API", version="0.1.0", lifespan=ciclo)
app.add_middleware(CORSMiddleware, allow_origins=config().cors_origins, allow_methods=["*"], allow_headers=["*"])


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


class NuevoAlumno(BaseModel):
    alias: str = Field(min_length=2, max_length=60)


class AlumnoRef(BaseModel):
    alumno_id: str


class RespuestaEjercicio(BaseModel):
    alumno_id: str
    respuesta: str = Field(min_length=1, max_length=5000)


class PreguntaTutor(BaseModel):
    alumno_id: str
    pregunta: str = Field(min_length=2, max_length=1000)


# ---------- Serialización ----------

def curso_dict(c: Curso, vista: str = "docente") -> dict:
    docente = vista == "docente"
    modulos = []
    for m in c.modulos:
        lecciones = []
        for lec in m.lecciones:
            if not docente and not lec.aprobada:
                continue
            ejercicios = []
            for e in lec.ejercicios:
                ej = {"id": e.id, "tipo": e.tipo, "enunciado": e.enunciado, "opciones": e.opciones}
                if docente:
                    ej.update({"correcta": e.correcta, "criterio": e.criterio})
                ejercicios.append(ej)
            lecciones.append({"id": lec.id, "orden": lec.orden, "titulo": lec.titulo, "contenido": lec.contenido,
                              "minutos": lec.minutos, "aprobada": lec.aprobada, "ejercicios": ejercicios})
        if lecciones or docente:
            modulos.append({"id": m.id, "orden": m.orden, "titulo": m.titulo, "objetivo": m.objetivo,
                            "lecciones": lecciones})
    todas = [lec for m in c.modulos for lec in m.lecciones]
    return {
        "id": c.id, "nombre": c.nombre, "institucion": c.institucion, "docente": c.docente, "origen": c.origen,
        "programa": c.programa if docente else None, "modulos": modulos,
        "lecciones_total": len(todas), "lecciones_aprobadas": sum(1 for lec in todas if lec.aprobada),
        "alumnos": len(c.alumnos),
    }


def pregunta_dict(p: Pregunta) -> dict:
    return {"id": p.id, "texto": p.texto, "respuesta": p.respuesta, "fuentes": p.fuentes, "en_tema": p.en_tema,
            "fecha": p.fecha.isoformat()}


def _curso(s, curso_id: str) -> Curso:
    c = s.get(Curso, curso_id)
    if c is None:
        raise HTTPException(404, "No existe ese curso")
    return c


def _alumno(s, alumno_id: str) -> Alumno:
    a = s.get(Alumno, alumno_id)
    if a is None:
        raise HTTPException(404, "No existe ese estudiante")
    return a


# ---------- Rutas ----------

@app.get("/api/salud")
def salud() -> dict:
    cfg = config()
    return {"ok": True, "modo": "real" if cfg.ia_disponible else "demo"}


@app.get("/api/cursos")
def listar_cursos() -> list[dict]:
    with sesion() as s:
        cursos = s.scalars(select(Curso).order_by(Curso.creado)).all()
        return [{k: v for k, v in curso_dict(c).items() if k not in ("modulos", "programa")} for c in cursos]


@app.post("/api/cursos", status_code=201)
async def crear(nuevo: NuevoCurso) -> dict:
    """Crea el curso y arma el recorrido a partir del programa. Todo queda en borrador."""
    modulos, origen = await generar(nuevo.nombre, nuevo.programa, config())
    with sesion() as s:
        c = crear_curso(s, nuevo.nombre, nuevo.institucion, nuevo.programa, modulos, origen, aprobadas=False)
        c.docente = nuevo.docente
        s.commit()
        return curso_dict(c)


@app.get("/api/cursos/{curso_id}")
def ver_curso(curso_id: str, vista: str = Query("docente", pattern="^(docente|alumno)$")) -> dict:
    with sesion() as s:
        return curso_dict(_curso(s, curso_id), vista)


@app.post("/api/cursos/{curso_id}/aprobar-todo")
def aprobar_todo(curso_id: str) -> dict:
    with sesion() as s:
        c = _curso(s, curso_id)
        for m in c.modulos:
            for lec in m.lecciones:
                lec.aprobada = True
        s.commit()
        return curso_dict(c)


@app.patch("/api/lecciones/{leccion_id}")
def cambiar_leccion(leccion_id: str, cambio: CambioLeccion) -> dict:
    with sesion() as s:
        lec = s.get(Leccion, leccion_id)
        if lec is None:
            raise HTTPException(404, "No existe esa lección")
        for campo, valor in cambio.model_dump(exclude_none=True).items():
            setattr(lec, campo, valor)
        s.commit()
        return {"id": lec.id, "titulo": lec.titulo, "contenido": lec.contenido, "aprobada": lec.aprobada}


@app.get("/api/cursos/{curso_id}/alumnos")
def listar_alumnos(curso_id: str) -> list[dict]:
    with sesion() as s:
        return [{"id": a.id, "alias": a.alias} for a in _curso(s, curso_id).alumnos]


@app.post("/api/cursos/{curso_id}/alumnos", status_code=201)
def sumar_alumno(curso_id: str, nuevo: NuevoAlumno) -> dict:
    with sesion() as s:
        _curso(s, curso_id)
        a = Alumno(curso_id=curso_id, alias=nuevo.alias.strip())
        s.add(a)
        s.commit()
        return {"id": a.id, "alias": a.alias}


@app.get("/api/alumnos/{alumno_id}")
def ver_alumno(alumno_id: str) -> dict:
    with sesion() as s:
        a = _alumno(s, alumno_id)
        avances = s.scalars(select(Avance).where(Avance.alumno_id == alumno_id)).all()
        entregas = s.scalars(select(Entrega).where(Entrega.alumno_id == alumno_id).order_by(Entrega.fecha)).all()
        preguntas = s.scalars(
            select(Pregunta).where(Pregunta.alumno_id == alumno_id).order_by(Pregunta.fecha)).all()
        return {
            "id": a.id, "alias": a.alias, "curso_id": a.curso_id,
            "completadas": sorted({x.leccion_id for x in avances}),
            # la última entrega de cada ejercicio
            "entregas": {e.ejercicio_id: {"respuesta": e.respuesta, "puntaje": e.puntaje,
                                          "devolucion": e.devolucion} for e in entregas},
            "preguntas": [pregunta_dict(p) for p in preguntas],
        }


@app.post("/api/lecciones/{leccion_id}/completar")
def completar(leccion_id: str, ref: AlumnoRef) -> dict:
    with sesion() as s:
        _alumno(s, ref.alumno_id)
        if s.get(Leccion, leccion_id) is None:
            raise HTTPException(404, "No existe esa lección")
        ya = s.scalar(select(Avance).where(Avance.alumno_id == ref.alumno_id, Avance.leccion_id == leccion_id))
        if ya is None:
            s.add(Avance(alumno_id=ref.alumno_id, leccion_id=leccion_id))
            s.commit()
        return {"ok": True}


@app.post("/api/ejercicios/{ejercicio_id}/responder")
async def responder_ejercicio(ejercicio_id: str, r: RespuestaEjercicio) -> dict:
    with sesion() as s:
        _alumno(s, r.alumno_id)
        e = s.get(Ejercicio, ejercicio_id)
        if e is None:
            raise HTTPException(404, "No existe ese ejercicio")
        tipo, correcta, enunciado, criterio = e.tipo, e.correcta, e.enunciado, e.criterio
    if tipo == "opcion":
        puntaje, devolucion = corregir_opcion(correcta, r.respuesta)
    else:
        puntaje, devolucion = await corregir_abierta(enunciado, criterio, r.respuesta, config())
    with sesion() as s:
        s.add(Entrega(alumno_id=r.alumno_id, ejercicio_id=ejercicio_id, respuesta=r.respuesta, puntaje=puntaje,
                      devolucion=devolucion))
        s.commit()
    return {"puntaje": puntaje, "devolucion": devolucion}


@app.post("/api/cursos/{curso_id}/tutor")
async def tutor(curso_id: str, p: PreguntaTutor) -> dict:
    with sesion() as s:
        c = _curso(s, curso_id)
        a = _alumno(s, p.alumno_id)
        if a.curso_id != curso_id:
            raise HTTPException(403, "El estudiante no es de este curso")
        lecciones = [{"id": lec.id, "titulo": lec.titulo, "contenido": lec.contenido}
                     for m in c.modulos for lec in m.lecciones if lec.aprobada]
        nombre = c.nombre
    resultado = await responder(p.pregunta, nombre, material(lecciones), config())
    with sesion() as s:
        preg = Pregunta(alumno_id=p.alumno_id, curso_id=curso_id, texto=p.pregunta, respuesta=resultado["respuesta"],
                        fuentes=resultado["fuentes"], en_tema=resultado["en_tema"])
        s.add(preg)
        s.commit()
        return pregunta_dict(preg)


@app.get("/api/cursos/{curso_id}/tablero")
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
                      "lecciones_aprobadas": len(aprobadas)},
            "alumnos": sorted(filas, key=lambda f: f["avance"], reverse=True),
            "mas_consultadas": [{"titulo": t, "veces": n}
                                for t, n in sorted(consultas.items(), key=lambda x: x[1], reverse=True)[:5]],
            "fuera_de_tema": [{"alias": alias.get(p.alumno_id, "?"), "texto": p.texto, "fecha": p.fecha.isoformat()}
                              for p in preguntas if not p.en_tema][:10],
            "recientes": [{"alias": alias.get(p.alumno_id, "?"), "texto": p.texto, "fecha": p.fecha.isoformat()}
                          for p in preguntas if p.en_tema][:10],
        }
