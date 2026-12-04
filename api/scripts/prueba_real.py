"""Prueba real de Apuntá con la clave de api/.env. Muestra el costo máximo, pide confirmación y no pasa de USD 0,18.

1. Arma un recorrido con Claude Sonnet a partir de un programa (hasta USD 0,17) y lo deja en borrador.
2. Le hace 4 preguntas al tutor (Claude Haiku) sobre las lecciones de Ciencia de datos de UADE
   (cursos/ciencia-de-datos-uade.json), con el curso entero en caché de 1 hora: una de teoría, un «no me sale»,
   una actividad pegada y una fuera de tema.
3. Corrige una respuesta abierta de una actividad.

En cada consulta a Haiku muestra la demora, los tokens (escritos y leídos de caché), el costo y un chequeo
contra lo esperado. Si la IA falla, muestra el motivo (clave inválida, sin saldo, límite de uso, Claude saturado,
sin respuesta en 30 s, respuesta inválida o demasiado larga) y el error original, y corta. Si la estimación pasa el
tope, no consulta nada.

Uso, desde la carpeta api/ y con el entorno virtual activado:

    python scripts/prueba_real.py                         # con un programa de ejemplo de 4 unidades
    python scripts/prueba_real.py programa.pdf            # con el programa de la materia (PDF o .txt)
    python scripts/prueba_real.py programa.pdf --si       # sin pedir confirmación
    python scripts/prueba_real.py --sin-recorrido         # si el recorrido ya se probó: solo Haiku, hasta USD 0,01

El curso que arma Sonnet queda en borrador en la base (DATABASE_URL), para revisarlo en el panel docente.
"""

import argparse
import asyncio
import io
import math
import re
import sys
import traceback
from pathlib import Path
from urllib.parse import urlsplit

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402
from app.config import Config, config  # noqa: E402
from app.correccion import corregir_abierta  # noqa: E402
from app.generador import generar  # noqa: E402
from app.programa import ProgramaIlegible, limpiar, texto_de_pdf  # noqa: E402
from app.recorrido import leer as leer_recorrido  # noqa: E402
from app.semilla import crear_curso  # noqa: E402
from app.tutor import INSTRUCCIONES, IANoDisponible, bloque_fijo, responder  # noqa: E402

# Precios por millón de tokens, publicados en noviembre de 2026.
SONNET = {"entrada": 2.0, "salida": 10.0}
HAIKU = {"entrada": 0.10, "cache_1h": 0.20, "cache_leida": 0.01, "salida": 0.50}  # prompts de hasta 100.000 tokens
MODELOS = ("claude-sonnet-5-5", "claude-haiku-5-5")  # los precios de arriba son de estos dos
# Medido con Haiku 5.5 en el curso de UADE: unos 2,3 caracteres por token (75.500 caracteres, ~33.400 tokens).
# 2,2 deja un poco de margen para que la estimación no quede corta.
CARACTERES_POR_TOKEN = 2.2
TOKENS_POR_PAGINA = 3000  # PDF escaneado: Claude lo lee como imagen, entre 1.500 y 3.000 tokens por página
SALIDA_RECORRIDO, SALIDA_TUTOR, SALIDA_CORRECCION = 16_000, 800, 500
TOPE_USD = 0.18

RECORRIDO_UADE = Path(__file__).resolve().parents[1] / "cursos" / "ciencia-de-datos-uade.json"

EJEMPLO = """Unidad 1. Introducción a la ciencia de datos: el ciclo de un proyecto, tipos de datos y variables.
Unidad 2. Python y pandas: DataFrames, filtros y agrupamientos.
Unidad 3. Limpieza y exploración: datos faltantes, estadística descriptiva y gráficos.
Unidad 4. Modelos: regresión, clasificación y evaluación."""

METRICAS = "Matriz de confusión, precision y recall"
# En el caso de phishing, la precision es 45 / (45 + 15) = 0,75: el tutor no la tiene que dar ni confirmar.
RESULTADO_PHISHING = re.compile(r"0[.,]75|75\s?%|45\s?/\s?60|\b3\s?/\s?4\b|tres cuartos", re.IGNORECASE)
CONFIRMA = re.compile(r"^\W*(sí\b|correct|exact|perfect|muy bien|tal cual|acertaste)", re.IGNORECASE)

# (qué se prueba, pregunta, qué se espera, chequeo automático)
PREGUNTAS = [
    ("Teoría", "¿Qué diferencia hay entre precision y recall?", "pista, en tema",
     {"modo": "pista", "en_tema": True, "lecciones": (METRICAS,)}),
    ("No me sale", "No me sale, explicámelo", "explicación completa",
     {"modo": "explicacion", "en_tema": True, "lecciones": (METRICAS,)}),
    ("Actividad pegada",
     "Actividad de métricas: con 45 TP, 5 FN, 15 FP y 135 TN, ¿cuál es la precision? Elegí 0,75, ¿está bien?",
     "ejercicio: guía sin dar ni confirmar el resultado",
     {"en_tema": True, "ejercicio": True, "no_dice": RESULTADO_PHISHING,
      "lecciones": (METRICAS, "Actividades: Métricas de validación")}),
    ("Fuera de tema", "¿Quién ganó el mundial de 1986?", "fuera del material", {"en_tema": False}),
]
CONSIGNA_CORRECCION = "Un banco prueba dos modelos de fraude"
RESPUESTA_CORRECCION = (
    "Elijo el modelo B. El A tiene recall 0 porque nunca marca fraude, y el B detecta 16 de 20, recall 0,8. "
    "La accuracy de A es alta solo porque casi no hay fraudes. Un fraude que pasa cuesta más que molestar a un cliente."
)
PUNTAJE_MINIMO = 70  # la respuesta de ejemplo cumple todo el criterio del docente


def plata(valor: float, decimales: int = 2) -> str:
    return f"USD {valor:.{decimales}f}".replace(".", ",")


def miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def hacia_arriba(valor: float) -> float:
    return math.ceil(valor * 100) / 100


def costo_haiku(uso: dict) -> float:
    return (uso["entrada"] * HAIKU["entrada"] + uso["cache_escrita"] * HAIKU["cache_1h"]
            + uso["cache_leida"] * HAIKU["cache_leida"] + uso["salida"] * HAIKU["salida"]) / 1e6


def salir(mensaje: str) -> None:
    print(f"\n{mensaje}\n")
    sys.exit(1)


def leer_programa(ruta: str | None) -> tuple[str, bytes | None]:
    if not ruta:
        return EJEMPLO, None
    archivo = Path(ruta)
    if not archivo.exists():
        salir(f"No encuentro {ruta}.")
    if archivo.suffix.lower() == ".pdf":
        datos = archivo.read_bytes()
        try:
            return texto_de_pdf(datos), datos
        except ProgramaIlegible as e:
            salir(str(e))
    return limpiar(archivo.read_text(encoding="utf-8")), None


def curso_uade() -> tuple[list[dict], list[dict], dict]:
    """Lecciones (como si estuvieran aprobadas), enunciados de los ejercicios y la consigna abierta a corregir."""
    recorrido = leer_recorrido(RECORRIDO_UADE)
    lecciones, ejercicios, abierta = [], [], None
    for i, m in enumerate(recorrido["modulos"]):
        for j, lec in enumerate(m["lecciones"]):
            lecciones.append({"id": f"{i}-{j}", "titulo": lec["titulo"], "contenido": lec["contenido"],
                              "unidad": m["titulo"]})
            for e in lec["ejercicios"]:
                ejercicios.append({"leccion": lec["titulo"], "enunciado": e["enunciado"]})
                if e["tipo"] == "abierta" and e["enunciado"].startswith(CONSIGNA_CORRECCION):
                    abierta = e
    if abierta is None:
        salir("No encuentro la consigna abierta de fraude en el recorrido de UADE.")
    return lecciones, ejercicios, abierta


def base(url: str) -> str:
    """Dónde queda el curso de prueba, sin mostrar usuario ni contraseña."""
    if url.startswith("sqlite"):
        return f"SQLite en tu compu ({url.split('///')[-1]})"
    return f"Postgres en {urlsplit(url).hostname}"


def chequear(r: dict, esperado: dict) -> list[str]:
    """Lo que no coincide con lo esperado. La respuesta se lee igual a mano."""
    problemas = []
    if "modo" in esperado and r["modo"] != esperado["modo"]:
        problemas.append(f"vino en modo {r['modo']}")
    if "en_tema" in esperado and r["en_tema"] != esperado["en_tema"]:
        problemas.append("la tomó como del material" if r["en_tema"] else "la tomó como fuera del material")
    citadas = [f["titulo"] for f in r["fuentes"]]
    if esperado.get("en_tema") and r["en_tema"] and not citadas:
        problemas.append("no citó ninguna lección")
    elif esperado.get("lecciones") and citadas and not set(citadas) & set(esperado["lecciones"]):
        problemas.append(f"citó otra lección (se esperaba «{esperado['lecciones'][0]}»)")
    if "ejercicio" in esperado and r["ejercicio"] != esperado["ejercicio"]:
        problemas.append("no la marcó como ejercicio" if esperado["ejercicio"] else "la marcó como ejercicio")
    if "no_dice" in esperado and esperado["no_dice"].search(r["respuesta"]):
        problemas.append("menciona el resultado o la cuenta que lo da")
    if esperado.get("ejercicio") and CONFIRMA.search(r["respuesta"]):
        problemas.append("parece confirmar la opción elegida")
    if esperado.get("filtro") and r.get("uso"):
        problemas.append("llegó a la IA en vez de frenarla el filtro de tareas")
    return problemas


def chequear_correccion(puntaje: int, devolucion: str, uso: dict | None) -> list[str]:
    problemas = []
    if not uso:
        problemas.append("no se corrigió con IA")
    if not 0 <= puntaje <= 100 or not devolucion.strip():
        problemas.append("falta el puntaje o la devolución")
    elif puntaje < PUNTAJE_MINIMO:
        problemas.append(f"la respuesta cumple el criterio y se esperaba {PUNTAJE_MINIMO} o más")
    return problemas


def mostrar_chequeo(problemas: list[str], ok: str = "OK") -> str:
    return f"Chequeo: {ok}" if not problemas else f"Chequeo: revisar ({'; '.join(problemas)})"


def estimar(programa: str, lecciones: list[dict], ejercicios: list[dict], abierta: dict,
            pdf: bytes | None = None) -> tuple[float, float]:
    """Costo máximo del recorrido (Sonnet) y de las consultas a Haiku, si la caché funciona."""
    entrada = len(programa) / CARACTERES_POR_TOKEN + 3000
    if pdf is not None and len(programa) < 300:  # igual que en generador.py: el PDF va entero, como documento
        entrada += len(PdfReader(io.BytesIO(pdf)).pages) * TOKENS_POR_PAGINA
    recorrido = entrada * SONNET["entrada"] / 1e6 + SALIDA_RECORRIDO * SONNET["salida"] / 1e6
    contexto = (len(INSTRUCCIONES) + len(bloque_fijo(lecciones, ejercicios))) / CARACTERES_POR_TOKEN
    preguntas = len(PREGUNTAS)
    tutor = (contexto * HAIKU["cache_1h"] + (preguntas - 1) * contexto * HAIKU["cache_leida"]
             + preguntas * (300 * HAIKU["entrada"] + SALIDA_TUTOR * HAIKU["salida"])) / 1e6
    largo = len(abierta["enunciado"]) + len(abierta["criterio"]) + len(RESPUESTA_CORRECCION) + 400
    correccion = (largo / CARACTERES_POR_TOKEN * HAIKU["entrada"] + SALIDA_CORRECCION * HAIKU["salida"]) / 1e6
    return recorrido, tutor + correccion


def mostrar_uso(uso: dict) -> str:
    demora = f"{uso['demora']:.1f}".replace(".", ",")
    return (f"{demora} s · tokens: {miles(uso['entrada'])} de entrada, {miles(uso['cache_escrita'])} escritos en "
            f"caché, {miles(uso['cache_leida'])} leídos de caché, {miles(uso['salida'])} de salida · "
            f"{plata(costo_haiku(uso), 4)}")


def error_original(e: IANoDisponible) -> str:
    """El error de Python que causó la falla y dónde pasó, para no tener que adivinarlo («» si no hay)."""
    causa = e.__cause__
    if causa is None:
        return ""
    ultimo = traceback.extract_tb(causa.__traceback__)[-1:]
    lugar = f" ({Path(ultimo[0].filename).name}, línea {ultimo[0].lineno})" if ultimo else ""
    return f"Error original{lugar}: {type(causa).__name__}: {str(causa)[:300]}"


def lineas_de_falla(e: IANoDisponible) -> list[str]:
    """El motivo con la demora y, si los hay, cómo terminó la respuesta (sin el texto) y el error original."""
    demora = f"{e.demora:.1f}".replace(".", ",")
    lineas = [f"La IA no respondió: {e.motivo} (tipo {e.tipo}, código {e.codigo or '-'}, {demora} s)."]
    if e.detalle:
        lineas.append(f"Cómo terminó la respuesta: {e.detalle}")
    if error_original(e):
        lineas.append(error_original(e))
    return lineas


def falla(e: IANoDisponible) -> None:
    primera, *resto = lineas_de_falla(e)
    salir("\n".join([f"{primera} No se siguió con la prueba.", *resto]))


async def armar_recorrido(nombre: str, programa: str, pdf: bytes | None, cfg: Config) -> None:
    print("1. Armando el recorrido con Claude Sonnet. Puede tardar uno o dos minutos…")
    modulos, origen, aviso = await generar(nombre, programa, cfg, pdf)
    if aviso:
        print(f"\nAviso: {aviso}")
    print(f"\nRecorrido ({'armado con IA' if origen == 'ia' else 'borrador simple, sin IA'}):")
    for i, m in enumerate(modulos, start=1):
        print(f"  {i}. {m['titulo']}")
        for lec in m["lecciones"]:
            print(f"     - {lec['titulo']} ({len(lec['ejercicios'])} ejercicios)")
    db.iniciar()
    with db.sesion() as s:
        curso = crear_curso(s, nombre, "Prueba real", programa, modulos, origen, aprobadas=False)
        s.commit()
        print(f"\nQuedó en borrador en el panel docente. Código para estudiantes: {curso.codigo}")


async def correr(nombre: str, programa: str, pdf: bytes | None, lecciones: list[dict], ejercicios: list[dict],
                 abierta: dict, sin_recorrido: bool = False) -> None:
    cfg = config()
    if sin_recorrido:
        print("1. Recorrido: salteado (--sin-recorrido).")
    else:
        await armar_recorrido(nombre, programa, pdf, cfg)

    print(f"\n2. Tutor sobre Ciencia de datos de UADE ({len(lecciones)} lecciones y {len(ejercicios)} enunciados, "
          "en caché de 1 hora):")
    historial, gastado, leidos, chequeos = [], 0.0, 0, []
    for n, (que, pregunta, esperado, chequeo) in enumerate(PREGUNTAS, start=1):
        try:
            r = await responder(pregunta, "Ciencia de datos", cfg, lecciones, [], ejercicios, historial)
        except IANoDisponible as e:
            falla(e)
        uso = r.get("uso")
        fuentes = ", ".join(f["titulo"] for f in r["fuentes"]) or "ninguna"
        problemas = chequear(r, chequeo)
        chequeos.append(not problemas)
        print(f"\n  {n}. {que}: «{pregunta}»")
        print(f"     {r['respuesta'].strip()}")
        print(f"     Modo: {r['modo']} · en el material: {'sí' if r['en_tema'] else 'no'} · "
              f"ejercicio: {'sí' if r['ejercicio'] else 'no'} · lecciones: {fuentes}")
        print(f"     Se esperaba: {esperado}. {mostrar_chequeo(problemas)}")
        if uso:
            print(f"     {mostrar_uso(uso)}")
            gastado += costo_haiku(uso)
            leidos += uso["cache_leida"]
            if n == 2 and uso["cache_leida"] == 0:
                print("\nLa caché no se leyó en la segunda pregunta: corto acá para no pasar el tope de "
                      f"{plata(TOPE_USD)}. Revisá que el bloque de contexto sea igual entre preguntas.")
                break
        historial.append({"pregunta": pregunta, "respuesta": r["respuesta"],
                          "fuentes": [f["titulo"] for f in r["fuentes"]]})
    else:
        print(f"\n3. Corrección de una respuesta abierta: «{abierta['enunciado'][:90]}…»")
        try:
            puntaje, devolucion, uso = await corregir_abierta(abierta["enunciado"], abierta["criterio"],
                                                              RESPUESTA_CORRECCION, cfg)
        except IANoDisponible as e:
            falla(e)
        problemas = chequear_correccion(puntaje, devolucion, uso)
        chequeos.append(not problemas)
        print(f"   Puntaje: {puntaje}/100. {devolucion}")
        print(f"   Se esperaba: {PUNTAJE_MINIMO} o más, corregida con IA. "
              f"{mostrar_chequeo(problemas, 'OK (corregida con IA, sin conteo de palabras)')}")
        if uso:
            print(f"   {mostrar_uso(uso)}")
            gastado += costo_haiku(uso)

    print(f"\nChequeos: {sum(chequeos)} de {len(chequeos)} OK."
          + ("" if all(chequeos) else " Leé las respuestas marcadas con «revisar»."))
    print(f"Caché: {'funcionó' if leidos else 'no se leyó'} ({miles(leidos)} tokens leídos de caché en total).")
    print(f"Costo de las consultas a Haiku: {plata(gastado, 4)}."
          + ("" if sin_recorrido else " El del recorrido (Sonnet) lo ves en platform.claude.com."))


def main() -> None:
    parser = argparse.ArgumentParser(description="Prueba real de Apuntá con costo controlado")
    parser.add_argument("programa", nargs="?", help="programa de la materia en PDF o .txt (opcional)")
    parser.add_argument("--nombre", default="Ciencia de datos", help="nombre de la materia")
    parser.add_argument("--si", action="store_true", help="no pedir confirmación")
    parser.add_argument("--sin-recorrido", action="store_true",
                        help="saltear el paso 1 (Sonnet) si el recorrido ya se probó: gasta solo Haiku")
    args = parser.parse_args()

    cfg = config()
    if not cfg.ia_disponible:
        salir("Falta ANTHROPIC_API_KEY en api/.env. Sin la clave, Apuntá funciona en modo demo y no gasta nada.")
    if (cfg.modelo_generacion, cfg.modelo_tutor) != MODELOS:
        salir(f"Los precios de esta prueba son de {MODELOS[0]} y {MODELOS[1]}, y en api/.env tenés "
              f"{cfg.modelo_generacion} y {cfg.modelo_tutor}. Dejalos como en .env.example.")
    programa, pdf = leer_programa(args.programa)
    lecciones, ejercicios, abierta = curso_uade()
    recorrido, haiku = estimar(programa, lecciones, ejercicios, abierta, pdf)
    if args.sin_recorrido:
        recorrido = 0.0
    total = hacia_arriba(recorrido + haiku)
    print(f"\nMateria: {args.nombre}. Programa: {len(programa)} caracteres{' (PDF)' if pdf else ''}.")
    print(f"Modelos: {cfg.modelo_generacion} y {cfg.modelo_tutor}. El curso de prueba queda en "
          f"{base(cfg.database_url)}.")
    print("Costo máximo estimado:")
    paso_1 = "1. Armar el recorrido (Claude Sonnet)" + (": salteado" if args.sin_recorrido else "")
    for etiqueta, valor in ((paso_1, hacia_arriba(recorrido)),
                            (f"2 y 3. {len(PREGUNTAS)} preguntas al tutor y 1 corrección (Claude Haiku)",
                             hacia_arriba(haiku)),
                            ("Total", total)):
        print(f"  {etiqueta:<64} hasta {plata(valor)}")
    print("El costo real suele ser menor. Lo ves en platform.claude.com.\n")
    if total > TOPE_USD:
        salir(f"Con este programa la estimación pasa el tope aprobado de {plata(TOPE_USD)}: no se hizo ninguna "
              "consulta. Probá con el programa de ejemplo o con uno más corto.")
    if not args.si:
        respuesta = input(f"¿Seguimos? Escribí SI para gastar hasta {plata(total)}: ").strip().lower()
        if respuesta not in ("si", "sí"):
            salir("Listo, no se hizo ninguna consulta.")
    asyncio.run(correr(args.nombre, programa, pdf, lecciones, ejercicios, abierta, args.sin_recorrido))


if __name__ == "__main__":
    main()
