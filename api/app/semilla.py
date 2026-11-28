"""Curso de ejemplo para la demo: Ciencia de datos, con 5 módulos y 10 lecciones aprobadas.

El contenido es una introducción general. Para el piloto real, se reemplaza por el programa de la materia.
Los estudiantes son ficticios y se guardan solo con alias.
"""

from datetime import timedelta

from sqlalchemy import func, select

from .config import config
from .db import Alumno, Avance, Curso, Ejercicio, Entrega, Leccion, Modulo, Pregunta, ahora, sesion

PROGRAMA = """Unidad 1. El ciclo de un proyecto de datos: preguntas, tipos de datos y variables.
Unidad 2. Python y pandas: DataFrames, filtros, agrupamientos.
Unidad 3. Limpieza y exploración: datos faltantes, estadística descriptiva, visualización.
Unidad 4. Aprendizaje automático: regresión, clasificación y evaluación de modelos.
Unidad 5. Comunicación de resultados, ética, sesgos y privacidad de los datos."""

CURSO = [
    {
        "titulo": "El ciclo de un proyecto de datos",
        "objetivo": "Entender cómo se pasa de una pregunta a una respuesta con datos.",
        "lecciones": [
            {
                "titulo": "De la pregunta a la respuesta",
                "minutos": 10,
                "contenido": """Un proyecto de datos no empieza con los datos: empieza con una **pregunta**. Por ejemplo: «¿por qué bajaron las ventas de la sucursal norte en marzo?».

El ciclo de un proyecto suele tener estos pasos:

1. **Definir la pregunta** y cómo se va a medir el éxito.
2. **Conseguir los datos**: bases internas, planillas, encuestas o datos públicos.
3. **Limpiar** los datos: faltantes, duplicados y errores de carga.
4. **Explorar**: estadísticas y gráficos para entender qué pasa.
5. **Modelar**, si hace falta predecir o clasificar.
6. **Comunicar** el hallazgo y una recomendación.

En la práctica el ciclo se repite: lo que aparece al explorar cambia la pregunta. Una buena pregunta es **concreta** («¿qué clientes tienen más chances de dejar de comprar en los próximos 3 meses?») y no general («¿qué dicen los datos?»).""",
                "ejercicios": [
                    {"tipo": "opcion", "enunciado": "¿Cuál es el primer paso de un proyecto de datos?",
                     "opciones": ["Elegir el modelo", "Definir la pregunta y cómo medir el éxito",
                                  "Juntar todos los datos posibles", "Hacer un gráfico"], "correcta": 1},
                ],
            },
            {
                "titulo": "Tipos de datos y variables",
                "minutos": 12,
                "contenido": """Cada columna de una tabla es una **variable**. Saber de qué tipo es cada una define qué análisis se puede hacer.

- **Numéricas continuas**: pueden tomar cualquier valor en un rango (temperatura, precio, peso).
- **Numéricas discretas**: se cuentan (cantidad de hijos, productos en un carrito).
- **Categóricas nominales**: grupos sin orden (provincia, medio de pago).
- **Categóricas ordinales**: grupos con un orden (nivel de satisfacción: bajo, medio, alto).
- **Fechas** y **texto libre**, que necesitan un tratamiento especial.

Un error común es tratar como número algo que es una categoría: el código postal tiene números, pero no tiene sentido sacar su promedio. Antes de analizar, revisá el tipo de cada variable.""",
                "ejercicios": [
                    {"tipo": "opcion", "enunciado": "«Nivel de satisfacción (bajo, medio, alto)» es una variable…",
                     "opciones": ["Numérica continua", "Categórica ordinal", "Categórica nominal", "Fecha"],
                     "correcta": 1},
                    {"tipo": "abierta",
                     "enunciado": "Elegí un problema de una empresa que conozcas. Escribí la pregunta, qué datos "
                                  "necesitarías y cómo medirías el éxito.",
                     "criterio": "La pregunta es concreta y medible; menciona al menos una fuente de datos; define "
                                 "una métrica de éxito."},
                ],
            },
        ],
    },
    {
        "titulo": "Python y pandas para analizar datos",
        "objetivo": "Leer, mirar y resumir una tabla con pandas.",
        "lecciones": [
            {
                "titulo": "Primeros pasos con DataFrames",
                "minutos": 15,
                "contenido": """En pandas, una tabla es un **DataFrame**. Para leer un archivo CSV:

```python
import pandas as pd

df = pd.read_csv("ventas.csv")
df.head()      # primeras 5 filas
df.info()      # columnas, tipos y valores no nulos
df.describe()  # estadísticas de las columnas numéricas
df.shape       # (filas, columnas)
```

`df.info()` es lo primero que conviene mirar: muestra cuántos valores no nulos tiene cada columna y de qué tipo es. Si una columna de precios aparece como `object` (texto), probablemente tenga símbolos como «$» o comas que hay que limpiar antes de calcular.""",
                "ejercicios": [
                    {"tipo": "opcion",
                     "enunciado": "¿Qué método muestra la cantidad de valores no nulos y el tipo de cada columna?",
                     "opciones": ["df.head()", "df.info()", "df.describe()", "df.shape"], "correcta": 1},
                ],
            },
            {
                "titulo": "Filtrar, agrupar y ordenar",
                "minutos": 15,
                "contenido": """Tres operaciones resuelven la mayoría de las preguntas:

```python
# Filtrar: ventas de más de 10.000 pesos
grandes = df[df["monto"] > 10000]

# Agrupar: ventas totales por sucursal
por_sucursal = df.groupby("sucursal")["monto"].sum()

# Ordenar: de mayor a menor
por_sucursal.sort_values(ascending=False)
```

`groupby` separa la tabla en grupos, aplica una función a cada uno (`sum`, `mean`, `count`) y junta los resultados. Con `agg` se pueden calcular varias cosas a la vez: `df.groupby("mes")["monto"].agg(["sum", "mean"])`.""",
                "ejercicios": [
                    {"tipo": "opcion", "enunciado": "Para calcular las ventas totales por sucursal usás…",
                     "opciones": ['df.sort_values("monto")', 'df.groupby("sucursal")["monto"].sum()',
                                  'df["monto"].mean()', "df.head(10)"], "correcta": 1},
                    {"tipo": "abierta",
                     "enunciado": 'Explicá con tus palabras qué hace df.groupby("mes")["monto"].mean() y para qué '
                                  "te serviría.",
                     "criterio": "Agrupa las filas por mes; calcula el promedio del monto de cada mes; da un uso, "
                                 "como comparar meses o ver la estacionalidad."},
                ],
            },
        ],
    },
    {
        "titulo": "Limpieza y exploración",
        "objetivo": "Preparar los datos y describirlos con números y gráficos.",
        "lecciones": [
            {
                "titulo": "Datos faltantes y duplicados",
                "minutos": 12,
                "contenido": """Los datos reales vienen sucios. Dos problemas frecuentes:

**Faltantes.** `df.isna().sum()` cuenta los vacíos por columna. Las opciones son borrar filas (`dropna`) o completar (`fillna`). Si faltan pocos valores en una columna numérica, completar con la **mediana** es una opción común porque no la mueven los valores extremos. Si falta la mitad de la columna, quizás no sirva.

**Duplicados.** `df.duplicated().sum()` los cuenta y `df.drop_duplicates()` los saca. Antes de borrar, preguntate si son errores de carga o compras repetidas de verdad.

Regla de oro: anotá cada decisión de limpieza. Cambian los resultados y alguien te va a preguntar por qué.""",
                "ejercicios": [
                    {"tipo": "opcion",
                     "enunciado": "Una columna de edad tiene 3% de valores faltantes y el resto es razonable. Una "
                                  "opción común es…",
                     "opciones": ["Borrar la columna", "Completar con la mediana", "Completar con cero",
                                  "Ignorar el problema"], "correcta": 1},
                ],
            },
            {
                "titulo": "Estadística descriptiva y gráficos",
                "minutos": 15,
                "contenido": """Para describir una variable numérica se usan medidas de **centro** y de **dispersión**:

- **Media**: el promedio. La mueven mucho los valores extremos.
- **Mediana**: el valor del medio. Es más robusta ante extremos.
- **Desvío estándar**: cuánto se alejan los datos del promedio.

Los **outliers** son valores muy alejados del resto: pueden ser errores o casos reales importantes.

Qué gráfico usar:

- **Histograma**: cómo se distribuye una variable numérica.
- **Boxplot**: mediana, cuartiles y outliers.
- **Barras**: comparar categorías.
- **Dispersión**: relación entre dos variables numéricas.""",
                "ejercicios": [
                    {"tipo": "opcion", "enunciado": "¿Qué gráfico sirve para ver la relación entre dos variables "
                                                    "numéricas?",
                     "opciones": ["Torta", "Dispersión", "Barras", "Histograma"], "correcta": 1},
                    {"tipo": "abierta",
                     "enunciado": "En una empresa, un gerente gana 20 veces más que el resto. ¿Usarías la media o "
                                  "la mediana para describir el sueldo típico? Justificá.",
                     "criterio": "Elige la mediana; explica que la media es sensible a los valores extremos; "
                                 "menciona el outlier."},
                ],
            },
        ],
    },
    {
        "titulo": "Aprendizaje automático",
        "objetivo": "Entender cuándo usar regresión o clasificación y cómo evaluar un modelo.",
        "lecciones": [
            {
                "titulo": "Regresión: predecir un número",
                "minutos": 15,
                "contenido": """La **regresión** predice un valor numérico: el precio de un departamento, las ventas del mes que viene.

La regresión lineal busca la recta que mejor relaciona las variables. Por ejemplo, *precio = a + b × metros cuadrados*. El coeficiente *b* dice cuánto sube el precio por cada metro.

Para saber si el modelo sirve, se separan los datos:

```python
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2)
modelo = LinearRegression().fit(X_train, y_train)
modelo.score(X_test, y_test)  # R²: cuánto explica el modelo
```

Se entrena con una parte y se evalúa con datos que el modelo **no vio**.""",
                "ejercicios": [
                    {"tipo": "opcion",
                     "enunciado": "Para predecir el precio de un departamento según sus metros cuadrados usarías…",
                     "opciones": ["Clasificación", "Regresión", "Clustering", "Un histograma"], "correcta": 1},
                ],
            },
            {
                "titulo": "Clasificación y evaluación",
                "minutos": 15,
                "contenido": """La **clasificación** predice una categoría: ¿el cliente se va o se queda?, ¿el mail es spam?

Para evaluarla se usa la **matriz de confusión**, que cuenta aciertos y errores de cada tipo. De ahí salen:

- **Exactitud**: porcentaje de aciertos totales.
- **Precisión**: de los que el modelo marcó como positivos, cuántos lo eran.
- **Recall**: de los positivos reales, cuántos encontró el modelo.

Cuidado con el **sobreajuste**: un modelo que memoriza los datos de entrenamiento acierta mucho ahí y poco con datos nuevos. Por eso siempre se evalúa con datos de prueba.""",
                "ejercicios": [
                    {"tipo": "opcion",
                     "enunciado": "Un modelo que acierta mucho en entrenamiento y poco con datos nuevos está…",
                     "opciones": ["Subajustado", "Sobreajustado", "Bien calibrado", "Normalizado"], "correcta": 1},
                    {"tipo": "abierta",
                     "enunciado": "Un banco quiere detectar fraudes, que son el 1% de las transacciones. ¿Por qué la "
                                  "exactitud sola no alcanza para evaluar el modelo?",
                     "criterio": "Un modelo que siempre dice «no es fraude» tiene 99% de exactitud; hay que mirar el "
                                 "recall, la precisión o la matriz de confusión."},
                ],
            },
        ],
    },
    {
        "titulo": "Comunicar resultados y usar los datos con criterio",
        "objetivo": "Contar un hallazgo con claridad y cuidar a las personas detrás de los datos.",
        "lecciones": [
            {
                "titulo": "Contar una historia con datos",
                "minutos": 10,
                "contenido": """Un análisis vale lo que se entiende. Para presentar resultados:

1. **Empezá por la conclusión** y la recomendación: «las ventas bajaron por la falta de stock del producto X; proponemos…».
2. Mostrá **la evidencia justa**: uno o dos gráficos claros, con títulos que digan el hallazgo.
3. Contá **qué no sabés**: los límites de los datos.

Pensá en la audiencia: la gerencia quiere la decisión; el equipo técnico, el método. El código y la limpieza van en un anexo.""",
                "ejercicios": [
                    {"tipo": "opcion", "enunciado": "Al presentar un análisis a la gerencia conviene empezar por…",
                     "opciones": ["El código", "La conclusión y la recomendación", "Todos los gráficos",
                                  "La limpieza de datos"], "correcta": 1},
                ],
            },
            {
                "titulo": "Ética, sesgos y privacidad",
                "minutos": 12,
                "contenido": """Los modelos aprenden de datos del pasado, y el pasado tiene **sesgos**. Un modelo entrenado con decisiones históricas puede repetir discriminaciones por género, edad o barrio.

Buenas prácticas:

- Revisar los resultados **por grupo** para detectar diferencias injustas.
- No usar variables sensibles, ni otras que las reemplacen sin querer (por ejemplo, el barrio como reemplazo del nivel socioeconómico).
- **Anonimizar** los datos personales. En la Argentina rige la Ley 25.326 de Protección de Datos Personales.
- Mantener una **revisión humana** en las decisiones importantes.

Con la IA generativa, lo mismo: verificá lo que responde, citá las fuentes y no cargues datos personales de otros.""",
                "ejercicios": [
                    {"tipo": "opcion", "enunciado": "¿Cuál de estas prácticas protege la privacidad en un análisis?",
                     "opciones": ["Publicar los nombres de los clientes", "Anonimizar los datos personales",
                                  "Guardar los datos sin contraseña", "Compartir la base completa con todos"],
                     "correcta": 1},
                    {"tipo": "abierta",
                     "enunciado": "Un modelo para preseleccionar candidatos se entrenó con las contrataciones de "
                                  "los últimos 10 años. ¿Qué sesgo podría tener y cómo lo revisarías?",
                     "criterio": "Puede repetir sesgos históricos (género, edad, universidad); revisar resultados "
                                 "por grupo; sacar variables sensibles o que las reemplacen; revisión humana."},
                ],
            },
        ],
    },
]

ALUMNOS = [("Sofía P.", 7), ("Mateo G.", 4), ("Camila R.", 9), ("Joaquín L.", 2), ("Martina S.", 5)]

# (alumno, pregunta, lección que responde o None si está fuera del material, respuesta)
PREGUNTAS = [
    (0, "¿Cuándo conviene usar la mediana en vez de la media?", 5,
     "Conviene la mediana cuando hay valores extremos: la media se mueve mucho con ellos y la mediana no."),
    (2, "¿Qué diferencia hay entre precisión y recall?", 7,
     "La precisión mira, de lo que el modelo marcó como positivo, cuánto lo era. El recall mira, de los positivos "
     "reales, cuántos encontró el modelo."),
    (1, "¿Para qué sirve groupby?", 3,
     "groupby separa la tabla en grupos, aplica una función a cada uno (como sum o mean) y junta los resultados."),
    (2, "¿Me hacés el trabajo práctico de la unidad 4?", None,
     "No puedo hacer el trabajo por vos, pero te ayudo a entender los temas. ¿Qué parte de la unidad te cuesta?"),
    (4, "¿Cómo completo los datos faltantes?", 4,
     "Primero contalos con df.isna().sum(). Si faltan pocos en una columna numérica, completar con la mediana es "
     "una opción común; si falta la mitad, quizás la columna no sirva."),
    (0, "¿Quién gana el partido del domingo?", None,
     "Eso no está en el material de la materia. Consultalo con tu docente o buscalo en otra fuente."),
]


def crear_curso(s, nombre: str, institucion: str, programa: str, modulos: list[dict], origen: str,
                aprobadas: bool) -> Curso:
    curso = Curso(nombre=nombre, institucion=institucion, programa=programa, origen=origen)
    for i, m in enumerate(modulos, start=1):
        modulo = Modulo(orden=i, titulo=m["titulo"], objetivo=m.get("objetivo", ""))
        for j, lec in enumerate(m["lecciones"], start=1):
            leccion = Leccion(orden=j, titulo=lec["titulo"], contenido=lec["contenido"],
                              minutos=lec.get("minutos", 10), aprobada=aprobadas)
            for k, e in enumerate(lec.get("ejercicios", []), start=1):
                leccion.ejercicios.append(Ejercicio(
                    orden=k, tipo=e["tipo"], enunciado=e["enunciado"], opciones=e.get("opciones", []),
                    correcta=e.get("correcta"), criterio=e.get("criterio", "")))
            modulo.lecciones.append(leccion)
        curso.modulos.append(modulo)
    s.add(curso)
    s.flush()
    return curso


def sembrar_si_vacio() -> None:
    with sesion() as s:
        if s.scalar(select(func.count()).select_from(Curso)):
            return
        curso = crear_curso(s, "Ciencia de datos", config().institucion_demo, PROGRAMA, CURSO, "demo", True)
        curso.codigo = config().codigo_demo
        lecciones = [lec for m in curso.modulos for lec in m.lecciones]
        hoy = ahora()
        alumnos = []
        for n, (alias, hechas) in enumerate(ALUMNOS):
            alumno = Alumno(curso_id=curso.id, alias=alias)
            s.add(alumno)
            s.flush()
            alumnos.append(alumno)
            for i, lec in enumerate(lecciones[:hechas]):
                s.add(Avance(alumno_id=alumno.id, leccion_id=lec.id, fecha=hoy - timedelta(days=hechas - i)))
                for e in lec.ejercicios:
                    if e.tipo == "opcion":
                        acierto = (n + i) % 4 != 0
                        s.add(Entrega(alumno_id=alumno.id, ejercicio_id=e.id,
                                      respuesta=str(e.correcta if acierto else 0), puntaje=100 if acierto else 0,
                                      devolucion="¡Bien!" if acierto else "Revisá la lección.",
                                      fecha=hoy - timedelta(days=hechas - i)))
        for h, (idx, texto, leccion_idx, respuesta) in enumerate(PREGUNTAS):
            fuente = []
            if leccion_idx is not None:
                lec = lecciones[leccion_idx]
                fuente = [{"leccion_id": lec.id, "titulo": lec.titulo}]
            s.add(Pregunta(
                alumno_id=alumnos[idx].id, curso_id=curso.id, texto=texto, respuesta=respuesta,
                en_tema=leccion_idx is not None, fuentes=fuente, fecha=hoy - timedelta(hours=h + 1)))
        s.commit()
