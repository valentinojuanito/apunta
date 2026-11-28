"""Recorrido completo en modo demo, sin clave de Claude."""

import pytest
from fastapi.testclient import TestClient

from app.texto import Buscador, fragmentar, terminos
from app.tutor import material


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    from app import db
    from app.main import app

    db.iniciar(url)
    with TestClient(app) as c:
        yield c


def test_buscador_encuentra_la_leccion():
    docs = material([
        {"id": "a", "titulo": "Media y mediana", "contenido": "La mediana es robusta ante valores extremos."},
        {"id": "b", "titulo": "Pandas", "contenido": "groupby agrupa filas y aplica una función."},
    ])
    mejor = Buscador(docs).buscar("¿cuándo uso la mediana?")[0][1]
    assert mejor["leccion_id"] == "a"
    assert terminos("Los datos faltantes") == ["dato", "faltant"]
    assert len(fragmentar("a" * 400 + "\n\n" + "b" * 400, maximo=500)) == 2


def test_curso_sembrado(cliente):
    cursos = cliente.get("/api/cursos").json()
    assert cursos[0]["nombre"] == "Ciencia de datos"
    assert cursos[0]["lecciones_aprobadas"] == 10
    curso = cliente.get(f"/api/cursos/{cursos[0]['id']}?vista=alumno").json()
    ejercicio = curso["modulos"][0]["lecciones"][0]["ejercicios"][0]
    assert "correcta" not in ejercicio, "la vista del estudiante no muestra la respuesta"


def test_estudiante_responde_y_pregunta(cliente):
    curso_id = cliente.get("/api/cursos").json()[0]["id"]
    alumno = cliente.get(f"/api/cursos/{curso_id}/alumnos").json()[0]
    curso = cliente.get(f"/api/cursos/{curso_id}?vista=docente").json()
    leccion = curso["modulos"][2]["lecciones"][1]  # Estadística descriptiva y gráficos
    opcion, abierta = leccion["ejercicios"]

    r = cliente.post(f"/api/ejercicios/{opcion['id']}/responder",
                     json={"alumno_id": alumno["id"], "respuesta": str(opcion["correcta"])}).json()
    assert r["puntaje"] == 100
    r = cliente.post(f"/api/ejercicios/{abierta['id']}/responder", json={
        "alumno_id": alumno["id"],
        "respuesta": "Usaría la mediana porque la media es sensible a los valores extremos como el sueldo del gerente.",
    }).json()
    assert r["puntaje"] >= 60

    r = cliente.post(f"/api/cursos/{curso_id}/tutor",
                     json={"alumno_id": alumno["id"], "pregunta": "¿Qué gráfico uso para ver la relación entre dos variables?"}).json()
    assert r["en_tema"] is True
    assert r["fuentes"][0]["titulo"] == "Estadística descriptiva y gráficos"

    r = cliente.post(f"/api/cursos/{curso_id}/tutor",
                     json={"alumno_id": alumno["id"], "pregunta": "¿Quién ganó el mundial de 1986?"}).json()
    assert r["en_tema"] is False

    r = cliente.post(f"/api/cursos/{curso_id}/tutor",
                     json={"alumno_id": alumno["id"], "pregunta": "Haceme el trabajo práctico de regresión"}).json()
    assert r["en_tema"] is False and "No puedo hacer el trabajo" in r["respuesta"]

    tablero = cliente.get(f"/api/cursos/{curso_id}/tablero").json()
    assert len(tablero["alumnos"]) == 5
    assert tablero["fuera_de_tema"]


def test_docente_crea_curso_desde_programa(cliente):
    r = cliente.post("/api/cursos", json={
        "nombre": "IA para el trabajo", "institucion": "Empresa (demo)",
        "programa": "Unidad 1: Qué es la IA generativa, usos y límites.\nUnidad 2: Escribir buenos pedidos, ejemplos.",
    })
    assert r.status_code == 201
    curso = r.json()
    assert curso["origen"] == "demo"
    assert len(curso["modulos"]) == 2
    assert curso["lecciones_aprobadas"] == 0, "lo generado queda en borrador"
    vista_alumno = cliente.get(f"/api/cursos/{curso['id']}?vista=alumno").json()
    assert vista_alumno["modulos"] == []
    cliente.post(f"/api/cursos/{curso['id']}/aprobar-todo")
    assert cliente.get(f"/api/cursos/{curso['id']}").json()["lecciones_aprobadas"] == curso["lecciones_total"]
