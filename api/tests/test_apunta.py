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
    return pdf_con_paginas([lineas])


def pdf_con_paginas(paginas: list[list[str]]) -> bytes:
    """Un PDF mínimo de varias páginas, con una línea de texto por renglón."""
    escapar = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")  # noqa: E731
    objetos = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "",  # la lista de páginas, cuando se sepa cuáles son
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    hijos = []
    for lineas in paginas:
        contenido = "BT /F1 11 Tf 50 780 Td 14 TL " + " ".join(f"({escapar(x)}) Tj T*" for x in lineas) + " ET"
        numero = len(objetos) + 1
        objetos.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
                       f"/Contents {numero + 1} 0 R >>")
        objetos.append(f"<< /Length {len(contenido.encode('latin-1'))} >>\nstream\n{contenido}\nendstream")
        hijos.append(f"{numero} 0 R")
    objetos[1] = f"<< /Type /Pages /Kids [{' '.join(hijos)}] /Count {len(hijos)} >>"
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


# ---------- Tutor con IA, sin gastar saldo: un cliente falso reemplaza a Claude ----------

class ClaudeFalso:
    """Guarda cada pedido y devuelve una respuesta fija (o texto crudo), o falla, o tarda. No gasta nada."""

    def __init__(self, respuesta: dict | None = None, error: BaseException | None = None, demora: float = 0,
                 texto: str | None = None, parada: str = "end_turn"):
        self.respuesta, self.error, self.demora, self.texto, self.pedidos = respuesta, error, demora, texto, []
        self.parada, self.messages = parada, self

    async def create(self, **pedido):
        import asyncio
        import json
        from types import SimpleNamespace

        self.pedidos.append(pedido)
        if self.demora:
            await asyncio.sleep(self.demora)
        if self.error:
            raise self.error
        texto = self.texto if self.texto is not None else json.dumps(self.respuesta)
        uso = SimpleNamespace(input_tokens=60, output_tokens=90, cache_creation_input_tokens=12_000,
                              cache_read_input_tokens=0)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=texto)], usage=uso, stop_reason=self.parada)


def error_de_api(codigo: int, mensaje: str):
    import anthropic
    import httpx

    respuesta = httpx.Response(codigo, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    clase = {400: anthropic.BadRequestError, 401: anthropic.AuthenticationError,
             429: anthropic.RateLimitError}.get(codigo, anthropic.APIStatusError)
    return clase(mensaje, response=respuesta, body={"type": "error", "error": {"message": mensaje}})


@pytest.fixture()
def con_ia(cliente, monkeypatch):
    """La API con clave de Claude, pero con un cliente falso: devuelve una función para elegir qué contesta."""
    from app import tutor

    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(tutor, "ULTIMA_FALLA", None)

    def usar(falso: ClaudeFalso) -> ClaudeFalso:
        monkeypatch.setattr(tutor, "cliente", lambda cfg: falso)
        return falso

    return usar


def test_fragmentar_pdf_largo():
    pdf = "\n".join(f"Diapositiva {i}: un renglón de la clase, sin renglones en blanco." for i in range(500))
    partes = fragmentar(pdf)
    assert len(partes) > 10 and max(len(p) for p in partes) <= 1200
    assert all(any(r in p for p in partes) for r in pdf.splitlines()), "un renglón que entra no se parte"
    oraciones = " ".join(f"Esta es la oración {i} de un párrafo sin cortes." for i in range(150))
    assert len(fragmentar(oraciones)) > 1 and max(len(p) for p in fragmentar(oraciones)) <= 1200
    assert [len(p) for p in fragmentar("x" * 2500)] == [1200, 1200, 100]


def test_pdf_con_una_diapositiva_por_bloque():
    from app.programa import texto_de_pdf

    texto = texto_de_pdf(pdf_con_paginas([["Clase 9", "Matriz de confusion"], ["Clase 9", "Precision y recall"]]))
    bloques = texto.split("\n\n")
    assert len(bloques) == 2 and "Matriz" in bloques[0] and "recall" in bloques[1]


def test_contexto_del_tutor_sin_respuestas_ni_criterios():
    from pathlib import Path

    from app.recorrido import leer
    from app.tutor import FRAGMENTOS_SIN_CACHE, MAX_CONTEXTO, contexto

    recorrido = leer(Path(__file__).resolve().parents[1] / "cursos" / "ciencia-de-datos-uade.json")
    lecciones, ejercicios, criterios = [], [], []
    for m in recorrido["modulos"]:
        for i, lec in enumerate(m["lecciones"]):
            lecciones.append({"id": f"{m['titulo']}-{i}", "titulo": lec["titulo"], "contenido": lec["contenido"],
                              "unidad": m["titulo"]})
            ejercicios += [{"leccion": lec["titulo"], "enunciado": e["enunciado"]} for e in lec["ejercicios"]]
            criterios += [e["criterio"] for e in lec["ejercicios"] if e["criterio"]]
    fijo, variable = contexto(lecciones, ejercicios, [], "¿qué es el lift?")
    assert variable == "" and len(fijo) <= MAX_CONTEXTO, "el curso entero va en el bloque con caché"
    assert "<ejercicios>" in fijo and all(e["enunciado"] in fijo for e in ejercicios)
    assert not any(c in fijo for c in criterios), "los criterios de corrección nunca van al tutor"
    assert fijo.index("Del dato a la decisión") < fijo.index("Redes neuronales"), "en orden de unidad"

    # Si el material no entra, las lecciones y los ejercicios siguen en caché y del material van 6 fragmentos.
    enorme = [{"nombre": f"Clase {i}.pdf",
               "texto": "\n".join(f"Diapositiva {j}: soporte, confianza y lift ({i}-{j})" for j in range(1500))}
              for i in range(8)]
    fijo2, variable2 = contexto(lecciones, ejercicios, enorme, "¿qué es el lift?")
    assert fijo2 == fijo and variable2.count("<material") == FRAGMENTOS_SIN_CACHE


def test_tutor_con_ia_usa_cache_y_la_regla_de_ejercicios(cliente, con_ia):
    from datetime import datetime, timedelta, timezone

    from app import db
    from app.db import Pregunta

    alumno = como_alumno(cliente, alias="Nico")
    curso = cliente.get("/api/alumno/curso", headers=alumno).json()
    primera = curso["modulos"][0]["lecciones"][0]
    falso = con_ia(ClaudeFalso({"respuesta": "**Pista:** fijate qué pasa con los valores extremos. ¿Qué notás?",
                                "en_tema": True, "modo": "pista", "ejercicio": False,
                                "lecciones": [primera["titulo"]]}))
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Cuándo conviene usar la mediana?"})
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["en_tema"] and datos["ejercicio"] is False
    assert datos["fuentes"] == [{"leccion_id": primera["id"], "titulo": primera["titulo"]}]

    pedido = falso.pedidos[0]
    instrucciones, bloque = pedido["system"][0]["text"], pedido["system"][1]
    assert pedido["model"] == "claude-haiku-5-5" and bloque["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    assert "NUNCA das el resultado final" in instrucciones and "ni confirmás si la opción" in instrucciones
    docente = cliente.get(f"/api/cursos/{curso['id']}", headers=como_docente(cliente)).json()
    for m in docente["modulos"]:
        for lec in m["lecciones"]:
            for e in lec["ejercicios"]:
                assert e["enunciado"] in bloque["text"]
                assert not e["criterio"] or e["criterio"] not in bloque["text"]
    assert len(pedido["system"]) == 2, "el curso de ejemplo entra entero: no hay fragmentos sin caché"

    # Historial: solo las preguntas de las últimas 3 horas.
    alumno_id = cliente.get("/api/alumno", headers=alumno).json()["id"]
    with db.sesion() as s:
        s.add(Pregunta(alumno_id=alumno_id, curso_id=curso["id"], texto="Pregunta de esta mañana", respuesta="R",
                       fuentes=[], en_tema=True, fecha=datetime.now(timezone.utc) - timedelta(hours=5)))
        s.commit()
    cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "No me sale, explicamelo"})
    textos = [m["content"] for m in falso.pedidos[1]["messages"]]
    assert "¿Cuándo conviene usar la mediana?" in textos and "Pregunta de esta mañana" not in textos

    # Pedir un ejercicio para practicar llega al modelo; «haceme el TP» no.
    cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "Dame un ejercicio para practicar la mediana"})
    assert len(falso.pedidos) == 3
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "Haceme el TP de regresión"}).json()
    assert len(falso.pedidos) == 3 and r["ejercicio"] is True and "No puedo hacer el trabajo" in r["respuesta"]


def test_tutor_que_falla_avisa_y_no_cuenta(cliente, con_ia):
    con_ia(ClaudeFalso(error=error_de_api(400, "Your credit balance is too low to access the Anthropic API.")))
    alumno = como_alumno(cliente, alias="Juli")
    antes = cliente.get("/api/alumno", headers=alumno).json()
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Qué es la mediana?"})
    assert r.status_code == 503
    assert r.json()["detail"] == "El tutor no está disponible en este momento. Probá de nuevo en unos minutos."
    despues = cliente.get("/api/alumno", headers=alumno).json()
    assert despues["preguntas_hoy"] == antes["preguntas_hoy"] and despues["preguntas"] == antes["preguntas"]
    falla = cliente.get(f"/api/cursos/{antes['curso_id']}", headers=como_docente(cliente)).json()["falla_ia"]
    assert falla["motivo"] == "sin saldo" and falla["donde"] == "tutor" and len(falla["hora"]) == 5

    con_ia(ClaudeFalso(texto='{"respuesta": "cortada'))  # JSON roto, por ejemplo si se corta la salida
    assert cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Y la media?"}).status_code == 503
    falla = cliente.get(f"/api/cursos/{antes['curso_id']}", headers=como_docente(cliente)).json()["falla_ia"]
    assert falla["motivo"] == "respuesta inválida"


def test_tutor_sin_respuesta_en_30_segundos(cliente, con_ia, monkeypatch):
    from app import tutor

    monkeypatch.setattr(tutor, "TOPE_TOTAL", 0.05)  # el tope real es 30 s; acá se achica para no esperar
    con_ia(ClaudeFalso({"respuesta": "tarde", "en_tema": True, "modo": "pista", "ejercicio": False,
                        "lecciones": []}, demora=1))
    alumno = como_alumno(cliente, alias="Pau")
    r = cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "¿Qué es la mediana?"})
    assert r.status_code == 503 and tutor.ULTIMA_FALLA["motivo"] == "sin respuesta en 30 s"
    assert cliente.get("/api/alumno", headers=alumno).json()["preguntas_hoy"] == 0


def test_motivos_de_falla():
    import json

    import anthropic
    import httpx

    from app.tutor import clasificar

    casos = [
        (error_de_api(401, "invalid x-api-key"), "clave inválida"),
        (error_de_api(400, "Your credit balance is too low to access the Anthropic API."), "sin saldo"),
        (error_de_api(429, "rate_limit_error"), "límite de uso"),
        (error_de_api(529, "overloaded_error"), "Claude saturado"),
        (TimeoutError(), "sin respuesta en 30 s"),
        (anthropic.APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com")), "sin respuesta en 30 s"),
        (json.JSONDecodeError("roto", "{", 1), "respuesta inválida"),
    ]
    assert [clasificar(e).motivo for e, _ in casos] == [m for _, m in casos]


def test_respuesta_cortada_o_rechazada_dice_el_motivo(monkeypatch):
    """Si Claude llega al tope de tokens o se niega, el JSON puede venir cortado: se avisa eso, con la demora real,
    en vez de «respuesta inválida»."""
    import asyncio

    from app import tutor
    from app.config import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    for parada, motivo in (("max_tokens", "respuesta demasiado larga"), ("refusal", "Claude se negó a responder")):
        falso = ClaudeFalso(texto='{"respuesta": "La precision mide', parada=parada, demora=0.05)
        monkeypatch.setattr(tutor, "cliente", lambda cfg, falso=falso: falso)
        with pytest.raises(tutor.IANoDisponible) as e:
            asyncio.run(tutor.pedir_json(config(), "claude-haiku-5-5", 800, [{"role": "user", "content": "Hola"}],
                                         tutor.ESQUEMA))
        assert e.value.motivo == motivo and e.value.demora >= 0.05


def test_el_tutor_pide_sin_razonamiento_y_dice_como_termino_la_respuesta(monkeypatch):
    """Haiku 5.5 razona por defecto y eso cuenta en max_tokens: si se gastaba los 800 pensando, la respuesta venía sin
    texto y fallaba como «respuesta inválida». Ahora se pide sin razonamiento y, si igual llega vacía, cortada o
    rechazada, se dice cómo terminó (parada, bloques y tokens), sin el texto."""
    import asyncio
    from types import SimpleNamespace

    from app import tutor
    from app.config import config

    class Falso:
        def __init__(self, bloques: list, parada: str, categoria: str | None = None):
            self.bloques, self.parada, self.categoria, self.pedidos, self.messages = bloques, parada, categoria, [], self

        async def create(self, **pedido):
            self.pedidos.append(pedido)
            await asyncio.sleep(0.05)
            uso = SimpleNamespace(input_tokens=60, output_tokens=800, cache_creation_input_tokens=0,
                                  cache_read_input_tokens=0, output_tokens_details=SimpleNamespace(thinking_tokens=800))
            detalles = SimpleNamespace(type="refusal", category=self.categoria) if self.categoria else None
            return SimpleNamespace(content=self.bloques, usage=uso, stop_reason=self.parada, stop_details=detalles)

    pensando = SimpleNamespace(type="thinking", thinking="", signature="firma")
    casos = [
        (Falso([pensando], "max_tokens"), "respuesta demasiado larga",
         "parada max_tokens, bloques: thinking, 800 tokens de salida (800 de razonamiento)"),
        (Falso([pensando, SimpleNamespace(type="text", text=" ")], "end_turn"), "respuesta vacía",
         "parada end_turn, bloques: thinking, text"),
        (Falso([SimpleNamespace(type="text", text="No puedo")], "refusal", "reasoning_extraction"),
         "Claude se negó a responder", "parada refusal (reasoning_extraction), bloques: text"),
    ]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    for falso, motivo, detalle in casos:
        monkeypatch.setattr(tutor, "cliente", lambda cfg, falso=falso: falso)
        with pytest.raises(tutor.IANoDisponible) as e:
            asyncio.run(tutor.pedir_json(config(), "claude-haiku-5-5", 800, [{"role": "user", "content": "Hola"}],
                                         tutor.ESQUEMA))
        assert (e.value.motivo, e.value.demora >= 0.05) == (motivo, True)
        assert e.value.detalle.startswith(detalle), e.value.detalle
        assert falso.pedidos[0]["thinking"] == {"type": "disabled"}


def test_filtro_de_tareas():
    from app.tutor import PEDIDO_DE_TAREA

    frenan = ["Haceme el TP", "hacé el tp por mí", "resolveme el parcial de la semana pasada",
              "completame el trabajo práctico 2", "pasame las respuestas del examen"]
    pasan = ["Dame un ejercicio para practicar entropía", "pasame un ejemplo de ejercicio de lift",
             "no entiendo, dame la respuesta", "¿me hacés un resumen del parcial?"]
    assert all(PEDIDO_DE_TAREA.search(t) for t in frenan)
    assert not any(PEDIDO_DE_TAREA.search(t) for t in pasan)


def test_correccion_que_falla_no_guarda_la_entrega(cliente, con_ia):
    con_ia(ClaudeFalso(error=error_de_api(529, "overloaded_error")))
    alumno = como_alumno(cliente, alias="Rocío")
    curso = cliente.get("/api/alumno/curso", headers=alumno).json()
    docente = como_docente(cliente)
    cliente.patch(f"/api/cursos/{curso['id']}", headers=docente, json={"desbloqueo_progresivo": False})
    abierta = next(e for m in cliente.get(f"/api/cursos/{curso['id']}", headers=docente).json()["modulos"]
                   for lec in m["lecciones"] for e in lec["ejercicios"] if e["tipo"] == "abierta")
    r = cliente.post(f"/api/alumno/ejercicios/{abierta['id']}/responder", headers=alumno,
                     json={"respuesta": "Usaría la mediana porque la media se mueve con los valores extremos."})
    assert r.status_code == 503 and "no se guardó" in r.json()["detail"]
    assert abierta["id"] not in cliente.get("/api/alumno", headers=alumno).json()["entregas"]
    falla = cliente.get(f"/api/cursos/{curso['id']}", headers=docente).json()["falla_ia"]
    assert falla["motivo"] == "Claude saturado" and falla["donde"] == "corrección"


def test_resumen_que_falla_avisa_el_motivo(cliente, con_ia):
    alumno = como_alumno(cliente, alias="Lu")
    cliente.post("/api/alumno/tutor", headers=alumno, json={"pregunta": "Haceme el TP"})  # no llama a la IA
    curso_id = cliente.get("/api/alumno", headers=alumno).json()["curso_id"]
    con_ia(ClaudeFalso(error=error_de_api(401, "invalid x-api-key")))
    r = cliente.post(f"/api/cursos/{curso_id}/dudas-semana", headers=como_docente(cliente))
    assert r.status_code == 503 and "clave inválida" in r.json()["detail"]


def test_el_cliente_real_usa_el_timeout_del_sdk(monkeypatch):
    """Arma el cliente de verdad, sin red: el SDK rechaza un httpx.Timeout (usa httpx2) y eso tiraba «respuesta
    inválida» en 0,0 s antes de mandar nada."""
    import asyncio

    from app import tutor
    from app.config import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-prueba")
    monkeypatch.setattr(tutor, "_compartido", None)

    async def armar():
        return tutor.cliente(config())

    c = asyncio.run(armar())
    assert (c.timeout.read, c.timeout.connect, c.max_retries) == (25.0, 5.0, 1)


def test_el_aviso_del_recorrido_dice_por_que_fallo_la_ia(monkeypatch):
    import asyncio

    from app import generador, tutor
    from app.config import config

    class SinClaveValida:
        def __init__(self, *args, **kwargs):
            self.messages = self

        async def create(self, **pedido):
            raise error_de_api(401, "invalid x-api-key")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-prueba")
    monkeypatch.setattr(tutor, "ULTIMA_FALLA", None)  # el generador ahora deja la falla en el aviso del panel
    monkeypatch.setattr(generador.anthropic, "AsyncAnthropic", SinClaveValida)
    modulos, origen, aviso = asyncio.run(generador.generar("Datos", "Unidad 1. Datos.\nUnidad 2. Modelos.", config()))
    assert origen == "demo" and modulos
    assert "clave inválida" in aviso


def test_sonnet_va_sin_razonamiento_previo_y_dice_por_que_fallo(cliente, monkeypatch):
    """Sonnet 5.5 razona por defecto y eso cuenta en max_tokens: el recorrido y las actividades van con
    «between_tools». Si igual fallan, el recorrido dice el motivo real y las actividades, en vez de tragarse el error,
    lo dejan en la lección, en el aviso del panel y en la respuesta."""
    import asyncio
    import json
    from types import SimpleNamespace

    from app import generador, tutor
    from app.config import config

    pedidos, respuestas = [], []

    class Falso:
        def __init__(self, *args, **kwargs):
            self.messages = self

        async def create(self, **pedido):
            pedidos.append(pedido)
            texto, parada, categoria = respuestas.pop(0)
            uso = SimpleNamespace(input_tokens=900, output_tokens=pedido["max_tokens"] if parada == "max_tokens" else 60)
            detalles = SimpleNamespace(type="refusal", category=categoria) if categoria else None
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=texto)], usage=uso, stop_reason=parada,
                                   stop_details=detalles)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(tutor, "ULTIMA_FALLA", None)
    monkeypatch.setattr(generador.anthropic, "AsyncAnthropic", Falso)

    # Recorrido: sin razonamiento previo, si la respuesta llena el tope es que el programa es largo de verdad.
    respuestas.append(('{"modulos": [{"titulo": "Datos", "objetivo": "Entender', "max_tokens", None))
    modulos, origen, aviso = asyncio.run(generador.generar("Datos", "Unidad 1. Datos.\nUnidad 2. Modelos.", config()))
    assert origen == "demo" and modulos and "el programa es muy largo para armarlo de una vez" in aviso
    assert tutor.ULTIMA_FALLA["donde"] == "recorrido" and tutor.ULTIMA_FALLA["motivo"] == "respuesta demasiado larga"

    # Actividades con IA.
    docente = como_docente(cliente)
    curso = cliente.get("/api/cursos", headers=docente).json()[0]
    modulo = cliente.get(f"/api/cursos/{curso['id']}", headers=docente).json()["modulos"][0]
    actividades = [{"tipo": "opcion", "enunciado": "¿Qué mide la precision?", "opciones": ["a", "b", "c", "d"],
                    "correcta": 1, "criterio": ""},
                   {"tipo": "abierta", "enunciado": "Explicá el lift con un ejemplo.", "opciones": [], "correcta": -1,
                    "criterio": "Define el lift y da un ejemplo."}]
    respuestas.append((json.dumps({"actividades": actividades}), "end_turn", None))
    r = cliente.post(f"/api/modulos/{modulo['id']}/actividades", headers=docente).json()
    assert (r["origen_actividades"], r["motivo_actividades"]) == ("ia", None)

    # Si Claude se niega, queda el borrador sin IA, pero con el motivo a la vista.
    respuestas.append(("No puedo ayudar con eso.", "refusal", "frontier_llm"))
    r = cliente.post(f"/api/modulos/{modulo['id']}/actividades", headers=docente).json()
    assert (r["origen_actividades"], r["motivo_actividades"]) == ("demo", "Claude se negó a responder")
    leccion = [lec for m in r["modulos"] if m["id"] == modulo["id"] for lec in m["lecciones"]][-1]
    assert leccion["titulo"].startswith("Actividades:") and leccion["ejercicios"]
    assert "La IA no respondió (Claude se negó a responder)" in leccion["contenido"]
    assert (r["falla_ia"]["donde"], r["falla_ia"]["motivo"]) == ("actividades", "Claude se negó a responder")
    assert tutor.ULTIMA_FALLA["curso_id"] == curso["id"]

    assert [p["thinking"] for p in pedidos] == [{"type": "between_tools"}] * 3
    assert [p["max_tokens"] for p in pedidos] == [16000, 4000, 4000]
