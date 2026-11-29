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
    # Sin desbloqueo progresivo, el estudiante puede ir a cualquier lección aprobada.
    cliente.patch(f"/api/cursos/{curso['id']}", headers=como_docente(cliente), json={"desbloqueo_progresivo": False})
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


def test_desbloqueo_progresivo(cliente):
    alumno = como_alumno(cliente, alias="Nico")
    curso = cliente.get("/api/alumno/curso", headers=alumno).json()
    assert curso["desbloqueo_progresivo"] is True
    primera, segunda = curso["modulos"][0]["lecciones"][:2]
    assert not primera["bloqueada"] and primera["contenido"]
    assert segunda["bloqueada"] and segunda["contenido"] == "", "lo bloqueado no muestra el contenido"
    assert cliente.post(f"/api/alumno/lecciones/{segunda['id']}/completar", headers=alumno).status_code == 403
    # Sin aprobar los ejercicios, no puede dar por terminada la lección.
    assert cliente.post(f"/api/alumno/lecciones/{primera['id']}/completar", headers=alumno).status_code == 409

    docente = cliente.get(f"/api/cursos/{curso['id']}", headers=como_docente(cliente)).json()
    for e in docente["modulos"][0]["lecciones"][0]["ejercicios"]:
        respuesta = str(e["correcta"]) if e["tipo"] == "opcion" else "La media es sensible a valores extremos y la mediana no."
        cliente.post(f"/api/alumno/ejercicios/{e['id']}/responder", headers=alumno, json={"respuesta": respuesta})
    assert cliente.post(f"/api/alumno/lecciones/{primera['id']}/completar", headers=alumno).json()["ok"]
    curso = cliente.get("/api/alumno/curso", headers=alumno).json()
    assert not curso["modulos"][0]["lecciones"][1]["bloqueada"], "aprobada la primera, se abre la segunda"
    assert curso["modulos"][0]["lecciones"][0]["aprobada_por_mi"] is True

    cliente.patch(f"/api/cursos/{curso['id']}", headers=como_docente(cliente), json={"desbloqueo_progresivo": False})
    curso = cliente.get("/api/alumno/curso", headers=alumno).json()
    assert not any(lec["bloqueada"] for m in curso["modulos"] for lec in m["lecciones"])


def test_tope_diario_del_tutor(cliente):
    alumno = como_alumno(cliente, alias="Flor")
    curso_id = cliente.get("/api/alumno", headers=alumno).json()["curso_id"]
    cliente.patch(f"/api/cursos/{curso_id}", headers=como_docente(cliente), json={"limite_diario": 2})
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Qué es la mediana?"}).json()
    assert r["restantes"] == 1
    cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Qué es un DataFrame?"})
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Qué es la media?"})
    assert r.status_code == 429 and "Mañana podés seguir" in r.json()["detail"]
    yo = cliente.get("/api/alumno", headers=alumno).json()
    assert yo["preguntas_hoy"] == 2 and yo["limite_diario"] == 2


def test_tutor_socratico(cliente):
    alumno = como_alumno(cliente, alias="Ema")
    r = cliente.post("/api/alumno/tutor", headers=alumno,
                     json={"pregunta": "¿Cuándo conviene usar la mediana?"}).json()
    assert r["modo"] == "pista" and "Pista" in r["respuesta"] and r["fuentes"]
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "No me sale, explicamelo"}).json()
    assert r["modo"] == "explicacion", "si se traba, explica con la lección"


def test_material_por_unidad(cliente, tmp_path):
    import io

    from docx import Document
    from pptx import Presentation

    docente = como_docente(cliente)
    curso = cliente.get("/api/cursos", headers=docente).json()[0]
    modulo = cliente.get(f"/api/cursos/{curso['id']}", headers=docente).json()["modulos"][3]

    presentacion = Presentation()
    diapositiva = presentacion.slides.add_slide(presentacion.slide_layouts[1])
    diapositiva.shapes.title.text = "Árboles de decisión"
    diapositiva.placeholders[1].text = "Un árbol de decisión divide los datos con preguntas sobre las variables."
    pptx = io.BytesIO()
    presentacion.save(pptx)
    documento = Document()
    documento.add_paragraph("La validación cruzada repite el entrenamiento con distintas particiones de los datos.")
    docx = io.BytesIO()
    documento.save(docx)
    archivos = [
        ("clase-arboles.pptx", pptx.getvalue()),
        ("apunte-validacion.docx", docx.getvalue()),
        ("glosario.txt", "Sobreajuste: cuando el modelo aprende de memoria el entrenamiento y falla con datos nuevos.".encode()),
        ("programa.pdf", pdf_con_texto(["Bosques aleatorios: muchos arboles de decision que votan entre si."])),
    ]
    for nombre, datos in archivos:
        r = cliente.post(f"/api/cursos/{curso['id']}/materiales", headers=docente,
                         data={"modulo_id": modulo["id"]}, files={"archivo": (nombre, datos)})
        assert r.status_code == 201, r.text
    r = cliente.post(f"/api/cursos/{curso['id']}/materiales", headers=docente,
                     files={"archivo": ("foto.png", b"\x89PNG...")})
    assert r.status_code == 422
    modulo = cliente.get(f"/api/cursos/{curso['id']}", headers=docente).json()["modulos"][3]
    assert {m["tipo"] for m in modulo["materiales"]} == {"pptx", "docx", "txt", "pdf"}

    # El tutor usa el material subido y lo cita.
    alumno = como_alumno(cliente, alias="Juli")
    r = cliente.post("/api/alumno/tutor", headers=alumno,
                     json={"pregunta": "¿Qué es un árbol de decisión y cómo divide los datos?"}).json()
    assert r["en_tema"] and r["fuentes"][0]["titulo"] == "Material: clase-arboles.pptx"

    # Actividades con el material de la unidad: quedan en borrador y se abren de a una.
    curso_nuevo = cliente.post(f"/api/modulos/{modulo['id']}/actividades", headers=docente).json()
    actividades = curso_nuevo["modulos"][3]["lecciones"][-1]
    assert actividades["titulo"].startswith("Actividades:") and not actividades["aprobada"]
    assert len(actividades["ejercicios"]) >= 2
    vista = cliente.get("/api/alumno/curso", headers=alumno).json()
    assert actividades["id"] not in [lec["id"] for m in vista["modulos"] for lec in m["lecciones"]]

    material_id = modulo["materiales"][0]["id"]
    assert cliente.delete(f"/api/materiales/{material_id}", headers=docente).status_code == 204


def test_dudas_de_la_semana(cliente):
    alumno = como_alumno(cliente, alias="Santi")
    for pregunta in ("¿Qué es la mediana?", "¿Cuándo uso la mediana y no la media?", "¿Qué hace groupby?"):
        cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": pregunta})
    curso_id = cliente.get("/api/alumno", headers=alumno).json()["curso_id"]
    r = cliente.post(f"/api/cursos/{curso_id}/dudas-semana", headers=como_docente(cliente)).json()
    assert r["origen"] == "demo" and r["preguntas"] >= 3
    assert 1 <= len(r["dudas"]) <= 3 and r["dudas"][0]["preguntas"] >= 1
    assert cliente.post(f"/api/cursos/{curso_id}/dudas-semana", headers=alumno).status_code == 401


def test_recorrido_de_ciencia_de_datos(cliente):
    """El borrador de Ciencia de datos (UADE) se carga sin IA, entero en borrador y con su material por clase."""
    from pathlib import Path

    from app import db
    from app.recorrido import errores, leer, numero_de_clase, unidad_de_clase
    from app.semilla import crear_curso

    recorrido = leer(Path(__file__).resolve().parents[1] / "cursos" / "ciencia-de-datos-uade.json")
    modulos = recorrido["modulos"]
    assert len(modulos) == 12
    for m in modulos:
        # Lecciones con preguntas de repaso y, al final, una lección de actividades con una sola consigna abierta.
        *lecciones, cierre = m["lecciones"]
        assert lecciones and cierre["titulo"].startswith("Actividades:")
        assert [e["tipo"] for e in cierre["ejercicios"]].count("abierta") == 1
        assert all(e["tipo"] == "opcion" for lec in lecciones for e in lec["ejercicios"])

    # Cada archivo de clase va a su unidad; el cronograma y las clases sin unidad quedan afuera.
    assert numero_de_clase("Ciencia_de_Datos_-_Clase_8_1.pdf") == 8
    assert numero_de_clase("Ciencia de Datos - Clase 10 Aprendizaje No Supervisado 2C2026 v2.pdf") == 10
    assert numero_de_clase("CIENCIA_DE_DATOS_-_Jueves_TN.pdf") is None
    assert unidad_de_clase(modulos, 5) == 4 and unidad_de_clase(modulos, 15) == 12
    assert unidad_de_clase(modulos, 7) is None

    malo = {**recorrido, "modulos": [{**modulos[0], "lecciones": [
        {"titulo": "X", "contenido": "Y", "ejercicios": [{"tipo": "opcion", "enunciado": "¿?", "opciones": ["a", "b"],
                                                          "correcta": 2}]}]}]}
    assert errores(malo) == ["unidad 1, lección 1, ejercicio 1: «correcta» no es el índice de una opción"]

    with db.sesion() as s:
        curso = crear_curso(s, recorrido["nombre"], recorrido["institucion"], recorrido["programa"], modulos,
                            recorrido["origen"], aprobadas=False)
        s.commit()
        curso_id, codigo = curso.id, curso.codigo
    detalle = cliente.get(f"/api/cursos/{curso_id}", headers=como_docente(cliente)).json()
    assert detalle["lecciones_aprobadas"] == 0
    assert detalle["lecciones_total"] == sum(len(m["lecciones"]) for m in modulos)
    vista = cliente.get("/api/alumno/curso", headers=como_alumno(cliente, alias="Caro", codigo=codigo)).json()
    assert not [lec for m in vista["modulos"] for lec in m["lecciones"]]
