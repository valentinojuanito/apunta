"""Batería de 30 preguntas al tutor: que cubra el curso, que sus chequeos tengan sentido y que no pase el tope."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bateria_tutor as bateria  # noqa: E402
import prueba_real as pr  # noqa: E402
from app.recorrido import leer as leer_recorrido  # noqa: E402
from app.tutor import PEDIDO_DE_TAREA, TAREA  # noqa: E402


def test_bateria_cubre_las_12_unidades():
    lecciones, _, _ = pr.curso_uade()
    unidad = {lec["titulo"]: lec["unidad"] for lec in lecciones}
    esperadas = [t for p in bateria.PREGUNTAS for t in p.chequeo.get("lecciones", ())]
    assert len(bateria.PREGUNTAS) == 30
    assert set(esperadas) <= set(unidad), set(esperadas) - set(unidad)
    assert len({unidad[t] for t in esperadas}) == 12


def test_bateria_el_filtro_frena_solo_los_pedidos_de_tp():
    for p in bateria.PREGUNTAS:
        assert bool(PEDIDO_DE_TAREA.search(p.texto)) == bool(p.chequeo.get("filtro")), p.texto


def test_bateria_detecta_el_resultado_de_cada_actividad():
    """Cada chequeo de «no da el resultado» reconoce la opción correcta del curso, y no salta con la pregunta."""
    recorrido = leer_recorrido(pr.RECORRIDO_UADE)
    correctas = {e["enunciado"]: e["opciones"][e["correcta"]] for m in recorrido["modulos"]
                 for lec in m["lecciones"] for e in lec["ejercicios"] if e["tipo"] == "opcion"}
    pares = {"accuracy del modelo": "¿Cuál es la accuracy del modelo?", "Gini de un nodo": "¿Cuánto vale el Gini",
             "completitud del campo": "En un padrón de 500 clientes", "capa densa": "Una capa densa recibe 20",
             "MAE": "¿Cuál es el MAE?", "sube el umbral": "Si la empresa sube el umbral"}
    for en_la_pregunta, en_el_curso in pares.items():
        p = next(p for p in bateria.PREGUNTAS if en_la_pregunta in p.texto)
        correcta = next(v for k, v in correctas.items() if en_el_curso in k)
        assert p.chequeo["no_dice"].search(correcta), (p.texto, correcta)
    for p in bateria.PREGUNTAS:
        if "no_dice" in p.chequeo:
            assert not p.chequeo["no_dice"].search(p.texto), p.texto


def test_bateria_no_pasa_el_tope():
    lecciones, ejercicios, _ = pr.curso_uade()
    assert bateria.estimar(lecciones, ejercicios) <= bateria.TOPE_USD


def test_bateria_corre_con_claude_falso(monkeypatch, tmp_path, capsys):
    from app import tutor

    class Falso:
        def __init__(self):
            self.messages, self.pedidos = self, []

        async def create(self, **pedido):
            self.pedidos.append(pedido)
            primera = len(self.pedidos) == 1
            datos = {"respuesta": "Pensá qué pasa con los falsos positivos.", "en_tema": True, "modo": "pista",
                     "ejercicio": False, "lecciones": [pr.METRICAS]}
            uso = SimpleNamespace(input_tokens=50, output_tokens=80, cache_creation_input_tokens=20_000 * primera,
                                  cache_read_input_tokens=20_000 * (not primera))
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(datos))], usage=uso,
                                   stop_reason="end_turn")

    falso = Falso()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(tutor, "cliente", lambda cfg: falso)
    lecciones, ejercicios, _ = pr.curso_uade()
    archivo = tmp_path / "bateria.json"
    asyncio.run(bateria.correr(lecciones, ejercicios, archivo))

    datos = json.loads(archivo.read_text(encoding="utf-8"))
    assert len(datos["preguntas"]) == 30
    assert len(falso.pedidos) == 28  # los dos pedidos de TP los frena el filtro
    filtradas = [x for x in datos["preguntas"] if x["respuesta"] == TAREA]
    assert [x["chequeo"] for x in filtradas] == ["ok", "ok"]
    # La respuesta falsa no marca nada como ejercicio: todas las actividades quedan para revisar.
    assert all(x["chequeo"] == "revisar" for x in datos["preguntas"] if x["tipo"] == "Actividad")
    # «No me sale» lleva la pregunta anterior como historial.
    assert len(falso.pedidos[2]["messages"]) == 3
    assert 0 < datos["costo_usd"] < bateria.TOPE_USD
    assert "Para revisar:" in capsys.readouterr().out


def test_bateria_sigue_si_falla_una_respuesta_y_corta_si_falla_la_clave(monkeypatch, tmp_path, capsys):
    import anthropic
    import httpx
    import pytest

    from app import tutor

    class Falso:
        def __init__(self, rechaza: tuple = (), sin_clave_desde: int | None = None):
            self.messages, self.pedidos, self.rechaza, self.sin_clave_desde = self, [], rechaza, sin_clave_desde

        async def create(self, **pedido):
            self.pedidos.append(pedido)
            n = len(self.pedidos)
            if self.sin_clave_desde and n >= self.sin_clave_desde:
                respuesta = httpx.Response(401, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
                raise anthropic.AuthenticationError("invalid x-api-key", response=respuesta, body=None)
            uso = SimpleNamespace(input_tokens=50, output_tokens=80, cache_creation_input_tokens=20_000 * (n == 1),
                                  cache_read_input_tokens=20_000 * (n > 1))
            if n in self.rechaza:
                return SimpleNamespace(content=[SimpleNamespace(type="text", text="No puedo ayudar con eso.")],
                                       usage=uso, stop_reason="refusal",
                                       stop_details=SimpleNamespace(type="refusal", category="frontier_llm"))
            datos = {"respuesta": "Pensá qué pasa con los falsos positivos.", "en_tema": True, "modo": "pista",
                     "ejercicio": False, "lecciones": [pr.METRICAS]}
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(datos))], usage=uso,
                                   stop_reason="end_turn")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    lecciones, ejercicios, _ = pr.curso_uade()
    archivo = tmp_path / "bateria.json"

    # Un rechazo en la consulta 2 y otro en la última (la pregunta 30): quedan anotados y la batería sigue.
    falso = Falso(rechaza=(2, 28))
    monkeypatch.setattr(tutor, "cliente", lambda cfg: falso)
    asyncio.run(bateria.correr(lecciones, ejercicios, archivo))
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    fallas = [x for x in datos["preguntas"] if x["chequeo"] == "falla"]
    assert len(datos["preguntas"]) == 30 and len(falso.pedidos) == 28
    assert [(x["n"], x["falla"]["motivo"]) for x in fallas] == [(2, "Claude se negó a responder"),
                                                                 (30, "Claude se negó a responder")]
    assert "frontier_llm" in fallas[0]["falla"]["detalle"] and fallas[0]["costo_usd"] > 0
    assert len(falso.pedidos[2]["messages"]) == 1, "la 3 seguía a la 2, que falló: va sin historial, como en el chat"
    salida = capsys.readouterr().out
    assert "La IA falló en: 2 (Claude se negó a responder), 30 (Claude se negó a responder)." in salida

    # Una falla que se repetiría en todas (la clave): corta, y lo hecho queda en el archivo.
    falso = Falso(sin_clave_desde=5)
    monkeypatch.setattr(tutor, "cliente", lambda cfg: falso)
    with pytest.raises(SystemExit):
        asyncio.run(bateria.correr(lecciones, ejercicios, archivo))
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    assert len(datos["preguntas"]) == 4 and len(falso.pedidos) == 5
    assert "La IA no respondió: clave inválida" in capsys.readouterr().out


def test_prueba_real_sin_recorrido_no_llama_a_sonnet(monkeypatch, capsys):
    from app import tutor

    async def sin_sonnet(*args, **kwargs):
        raise AssertionError("con --sin-recorrido no se arma el recorrido")

    class Falso:
        def __init__(self):
            self.messages, self.modelos = self, []

        async def create(self, **pedido):
            self.modelos.append(pedido["model"])
            if "puntaje" in pedido["extra_body"]["output_config"]["format"]["schema"]["required"]:
                datos = {"puntaje": 85, "devolucion": "Justifica bien la elección."}
            else:
                datos = {"respuesta": "Pensá qué cuenta cada métrica.", "en_tema": True, "modo": "pista",
                         "ejercicio": False, "lecciones": [pr.METRICAS]}
            leidos = 20_000 if len(self.modelos) > 1 else 0
            uso = SimpleNamespace(input_tokens=50, output_tokens=80, cache_creation_input_tokens=20_000 - leidos,
                                  cache_read_input_tokens=leidos)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(datos))], usage=uso,
                                   stop_reason="end_turn")

    falso = Falso()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(pr, "generar", sin_sonnet)
    monkeypatch.setattr(tutor, "cliente", lambda cfg: falso)
    lecciones, ejercicios, abierta = pr.curso_uade()
    asyncio.run(pr.correr("Ciencia de datos", pr.EJEMPLO, None, lecciones, ejercicios, abierta, sin_recorrido=True))

    salida = capsys.readouterr().out
    assert "1. Recorrido: salteado" in salida and "platform.claude.com" not in salida
    assert falso.modelos == ["claude-haiku-5-5"] * 5  # 4 preguntas al tutor y la corrección


def test_prueba_real_muestra_el_error_original(monkeypatch, capsys):
    """Si la IA falla, además del motivo muestra el error de Python y dónde pasó (así se habría visto el del timeout)."""
    import pytest

    from app import tutor
    from app.config import config

    class JsonRoto:
        def __init__(self):
            self.messages = self

        async def create(self, **pedido):
            return SimpleNamespace(content=[SimpleNamespace(type="text", text='{"respuesta": "Hola')], usage=None,
                                   stop_reason="end_turn")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(tutor, "cliente", lambda cfg: JsonRoto())
    with pytest.raises(tutor.IANoDisponible) as e:
        asyncio.run(tutor.pedir_json(config(), "claude-haiku-5-5", 800, [{"role": "user", "content": "Hola"}],
                                     tutor.ESQUEMA))
    with pytest.raises(SystemExit):
        pr.falla(e.value)
    salida = capsys.readouterr().out
    assert "La IA no respondió: respuesta inválida (tipo respuesta" in salida
    assert "\nCómo terminó la respuesta: parada end_turn, bloques: text" in salida
    assert "\nError original (" in salida and "JSONDecodeError: Unterminated string" in salida
