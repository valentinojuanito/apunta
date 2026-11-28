"""Recorrido completo en modo demo, sin clave de Claude, con el acceso separado de docente y estudiantes."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.texto import Buscador, fragmentar, terminos
from app.tutor import material

PIN_DOCENTE = "pizarron-2027"


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("DOCENTE_PIN", PIN_DOCENTE)
    monkeypatch.setenv("SECRET_KEY", "secreto-de-prueba")
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    from app import db
    from app.main import app
    from app.seguridad import intentos_alumno, intentos_docente

    intentos_docente.reiniciar()
    intentos_alumno.reiniciar()
    db.iniciar(url)
    with TestClient(app) as c:
        yield c


def como_docente(cliente) -> dict:
    token = cliente.post("/api/docente/entrar", json={"pin": PIN_DOCENTE}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def como_alumno(cliente, alias="Lucía", pin="4321", codigo="DEMO26") -> dict:
    r = cliente.post("/api/entrar", json={"codigo": codigo, "alias": alias, "pin": pin})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def pdf_con_texto(lineas: list[str]) -> bytes:
    """Un PDF mínimo con una línea de texto por renglón, para probar la carga del programa."""
    escapar = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")  # noqa: E731
    contenido = "BT /F1 11 Tf 50 780 Td 14 TL " + " ".join(f"({escapar(x)}) Tj T*" for x in lineas) + " ET"
    objetos = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> "
        "/Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(contenido.encode('latin-1'))} >>\nstream\n{contenido}\nendstream",
    ]
    salida = b"%PDF-1.4\n"
    posiciones = []
    for i, obj in enumerate(objetos, start=1):
        posiciones.append(len(salida))
        salida += f"{i} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    for pos in posiciones:
        salida += f"{pos:010d} 00000 n \n".encode()
    salida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return salida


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
    cursos = cliente.get("/api/cursos", headers=como_docente(cliente)).json()
    assert cursos[0]["nombre"] == "Ciencia de datos"
    assert cursos[0]["lecciones_aprobadas"] == 10
    assert cursos[0]["codigo"] == "DEMO26"
    curso = cliente.get("/api/alumno/curso", headers=como_alumno(cliente)).json()
    ejercicio = curso["modulos"][0]["lecciones"][0]["ejercicios"][0]
    assert "correcta" not in ejercicio, "la vista del estudiante no muestra la respuesta"
    assert "codigo" not in curso and curso["programa"] is None


def test_acceso_separado(cliente):
    alumno = como_alumno(cliente)
    # Sin sesión o con la de un estudiante, nada del docente.
    for ruta in ("/api/cursos", "/api/docente/acceso"):
        assert cliente.get(ruta).status_code == 401
        assert cliente.get(ruta, headers=alumno).status_code == 401
    curso_id = cliente.get("/api/alumno", headers=alumno).json()["curso_id"]
    assert cliente.get(f"/api/cursos/{curso_id}/tablero", headers=alumno).status_code == 401
    assert cliente.post(f"/api/cursos/{curso_id}/aprobar-todo", headers=alumno).status_code == 401
    # Y sin sesión, nada del estudiante.
    assert cliente.get("/api/alumno/curso").status_code == 401
    assert cliente.get("/api/alumno/curso", headers={"Authorization": "Bearer inventado.x"}).status_code == 401
    assert cliente.get("/api/salud").json()["pide_pin"] is True


def test_pin_del_docente_y_limite_de_intentos(cliente):
    for _ in range(10):
        assert cliente.post("/api/docente/entrar", json={"pin": "0000"}).status_code == 401
    r = cliente.post("/api/docente/entrar", json={"pin": PIN_DOCENTE})
    assert r.status_code == 429, "después de 10 intentos fallidos hay que esperar, aunque el PIN sea el correcto"


def test_alias_y_pin_del_estudiante(cliente):
    primero = cliente.post("/api/entrar", json={"codigo": "demo-26", "alias": "Lucía ", "pin": "4321"}).json()
    otra_vez = cliente.post("/api/entrar", json={"codigo": "DEMO26", "alias": "lucía", "pin": "4321"}).json()
    assert otra_vez["alumno_id"] == primero["alumno_id"], "el mismo alias y PIN vuelven a entrar desde otro dispositivo"
    r = cliente.post("/api/entrar", json={"codigo": "DEMO26", "alias": "Lucía", "pin": "9999"})
    assert r.status_code == 401
    assert cliente.post("/api/entrar", json={"codigo": "DEMO26", "alias": "Sofía P.", "pin": "1111"}).status_code == 409
    assert cliente.post("/api/entrar", json={"codigo": "XXXXXX", "alias": "Ana", "pin": "1111"}).status_code == 404
    assert cliente.post("/api/entrar", json={"codigo": "DEMO26", "alias": "Ana", "pin": "12"}).status_code == 422


def test_estudiante_responde_y_pregunta(cliente):
    alumno = como_alumno(cliente)
    curso = cliente.get("/api/alumno/curso", headers=alumno).json()
    docente = cliente.get(f"/api/cursos/{curso['id']}", headers=como_docente(cliente)).json()
    leccion = docente["modulos"][2]["lecciones"][1]  # Estadística descriptiva y gráficos
    opcion, abierta = leccion["ejercicios"]

    r = cliente.post(f"/api/alumno/ejercicios/{opcion['id']}/responder", headers=alumno,
                     json={"respuesta": str(opcion["correcta"])}).json()
    assert r["puntaje"] == 100
    r = cliente.post(f"/api/alumno/ejercicios/{abierta['id']}/responder", headers=alumno, json={
        "respuesta": "Usaría la mediana porque la media es sensible a los valores extremos como el sueldo del gerente.",
    }).json()
    assert r["puntaje"] >= 60
    assert cliente.post(f"/api/alumno/lecciones/{leccion['id']}/completar", headers=alumno).json()["ok"]

    r = cliente.post("/api/alumno/tutor", headers=alumno,
                     json={"pregunta": "¿Qué gráfico uso para ver la relación entre dos variables?"}).json()
    assert r["en_tema"] is True
    assert r["fuentes"][0]["titulo"] == "Estadística descriptiva y gráficos"
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Quién ganó el mundial de 1986?"}).json()
    assert r["en_tema"] is False
    r = cliente.post("/api/alumno/tutor", headers=alumno,
                     json={"pregunta": "Haceme el trabajo práctico de regresión"}).json()
    assert r["en_tema"] is False and "No puedo hacer el trabajo" in r["respuesta"]

    yo = cliente.get("/api/alumno", headers=alumno).json()
    assert leccion["id"] in yo["completadas"] and len(yo["preguntas"]) == 3
    tablero = cliente.get(f"/api/cursos/{curso['id']}/tablero", headers=como_docente(cliente)).json()
    assert len(tablero["alumnos"]) == 6
    assert tablero["fuera_de_tema"]


def test_docente_crea_curso_desde_programa(cliente):
    docente = como_docente(cliente)
    r = cliente.post("/api/cursos", headers=docente, json={
        "nombre": "IA para el trabajo", "institucion": "Empresa (demo)",
        "programa": "Unidad 1: Qué es la IA generativa, usos y límites.\nUnidad 2: Escribir buenos pedidos, ejemplos.",
    })
    assert r.status_code == 201
    curso = r.json()
    assert curso["origen"] == "demo"
    assert len(curso["modulos"]) == 2
    assert curso["lecciones_aprobadas"] == 0, "lo generado queda en borrador"
    assert len(curso["codigo"]) == 6

    # Un estudiante del curso nuevo no ve nada hasta que el docente aprueba.
    alumno = como_alumno(cliente, alias="Bruno", codigo=curso["codigo"])
    assert cliente.get("/api/alumno/curso", headers=alumno).json()["modulos"] == []
    leccion = curso["modulos"][0]["lecciones"][0]
    assert cliente.post(f"/api/alumno/lecciones/{leccion['id']}/completar", headers=alumno).status_code == 404
    cliente.post(f"/api/cursos/{curso['id']}/aprobar-todo", headers=docente)
    vista = cliente.get("/api/alumno/curso", headers=alumno).json()
    assert sum(len(m["lecciones"]) for m in vista["modulos"]) == curso["lecciones_total"]

    # Y un estudiante de otro curso no puede tocar estas lecciones.
    de_otro = como_alumno(cliente, alias="Carla")
    assert cliente.post(f"/api/alumno/lecciones/{leccion['id']}/completar", headers=de_otro).status_code == 404


def test_programa_en_pdf(cliente):
    docente = como_docente(cliente)
    pdf = pdf_con_texto([
        "UNIVERSIDAD DE PRUEBA", "Programa de Ciencia de Datos", "Objetivos",
        "Que el estudiante formule preguntas con datos.",
        "Unidad I: Introduccion a la ciencia de datos",
        "El ciclo de un proyecto de datos. Tipos de datos y variables.",
        "Unidad II - Python para datos", "- DataFrames con pandas", "- Filtros y agrupamientos",
        "Bibliografia", "McKinney, W. Python for Data Analysis.",
    ])
    r = cliente.post("/api/cursos/pdf", headers=docente,
                     data={"nombre": "Ciencia de datos", "institucion": "UADE (prueba)"},
                     files={"archivo": ("programa.pdf", pdf, "application/pdf")})
    assert r.status_code == 201, r.text
    curso = r.json()
    assert [m["titulo"] for m in curso["modulos"]] == ["Introduccion a la ciencia de datos", "Python para datos"]
    assert "McKinney" not in str(curso["modulos"]), "la bibliografía no es una unidad"

    r = cliente.post("/api/cursos/pdf", headers=docente, data={"nombre": "X Y", "institucion": "Z W"},
                     files={"archivo": ("programa.pdf", b"no soy un pdf", "application/pdf")})
    assert r.status_code == 422


def test_base_vieja_se_actualiza(tmp_path):
    """Una base creada con la versión anterior (sin código de curso ni PIN) sigue andando."""
    ruta = tmp_path / "vieja.db"
    con = sqlite3.connect(ruta)
    con.executescript("""
        CREATE TABLE cursos (id VARCHAR(32) PRIMARY KEY, nombre VARCHAR(120), institucion VARCHAR(120),
            docente VARCHAR(120), programa TEXT, origen VARCHAR(20), creado DATETIME);
        CREATE TABLE alumnos (id VARCHAR(32) PRIMARY KEY, curso_id VARCHAR(32), alias VARCHAR(60));
        INSERT INTO cursos VALUES ('c1', 'Curso viejo', 'Inst', 'Docente', '', 'demo', '2026-11-01');
    """)
    con.close()
    from app import db

    db.iniciar(f"sqlite:///{ruta}", sembrar=False)
    with db.sesion() as s:
        assert len(s.get(db.Curso, "c1").codigo) == 6
