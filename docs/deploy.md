# Publicar Apuntá

La meta: un link que el profesor abre desde el celular o la compu y prueba en 2 minutos, sin instalar nada.

| Pieza | Dónde | Costo |
| --- | --- | --- |
| Base de datos | Postgres en [Neon](https://neon.com) | Gratis: 1 GB por proyecto y 100 horas de cómputo (CU-horas) por mes. Se duerme a los 5 minutos sin consultas y se despierta sola con la siguiente. |
| API | Web service de Python en [Render](https://render.com) | USD 7 por mes, prorrateado por segundo (plan `0.5c-512mb`, antes llamado *Starter*). |
| Web | Sitio estático en Render | Gratis. |

**Por qué pagar la API.** El plan gratis de Render se duerme a los 15 minutos sin tráfico y tarda cerca de un minuto en despertar: el profesor que abre el link vería la página sin datos durante ese minuto. Por eso `render.yaml` ya crea la API en el plan de USD 7, y Render te va a pedir una tarjeta. No la cambies de plan desde el panel: el Blueprint vuelve al valor de `render.yaml` en la próxima sincronización.

**Por qué no Vercel gratis.** Sus términos dicen que el plan Hobby es solo para uso personal o no comercial; un piloto con una universidad es comercial. La web es un sitio estático (`npm run build` genera `web/out`), así que en Render se publica gratis. En Vercel haría falta el plan Pro (USD 20 por mes).

## Checklist paso a paso

Las claves, el PIN y la conexión a la base se pegan en los paneles de Neon y Render o en tu `api\.env`. Nunca en un chat ni en el código.

**0. GitHub al día.** `main` en GitHub tiene el último commit (por ejemplo, `git log -1 --oneline origin/main` en tu compu) y los tests pasan.

**1. Neon.**
- *New Project*, nombre `apunta`, región *AWS US East 1 (N. Virginia)*, la misma de la API en Render. Usá un proyecto distinto del de Aparecé: los datos de cada producto quedan separados.
- En *Connect*, apagá *Connection pooling* y copiá la *connection string*. El host no tiene que decir `-pooler`. Para una sola API alcanza la conexión directa, que además es la recomendada para los cambios de esquema que la API hace al arrancar.
- Esa es la `DATABASE_URL`. Termina en `?sslmode=require` (a veces con `&channel_binding=require`): dejala entera.

**2. Render.**
- *New > Blueprint* y elegí el repositorio `apunta`. Render arma `apunta-api` (plan de USD 7) y `apunta-web` (gratis) y te pide los valores marcados (tabla de abajo). `SECRET_KEY` la genera Render solo.
- La primera vez cargá `CORS_ORIGINS` con `https://apunta-web.onrender.com` y `NEXT_PUBLIC_API_URL` con `https://apunta-api.onrender.com`. Si Render les pone otro nombre, corregilos en el paso 4.

**3. Probá la API.**
- `https://apunta-api.onrender.com/api/salud` tiene que decir `"modo": "real"` y `"pide_pin": true`.
- En *Logs* de `apunta-api` tiene que aparecer `Uvicorn running` y ningún error de conexión a la base.
- En Neon, *Tables* tiene que mostrar las tablas de Apuntá y el curso de ejemplo (código `DEMO26`), que la API crea sola si la base está vacía.

**4. Ajustá las direcciones** si Render les puso otro nombre: `CORS_ORIGINS` en la API y `NEXT_PUBLIC_API_URL` en la web. La web se tiene que volver a publicar (*Manual Deploy*) cuando cambia esa variable.

**5. Cargá el borrador de Ciencia de datos (UADE)** desde tu compu, sin gastar IA (ver la sección de abajo).
- La salida dice «Curso «Ciencia de datos» de UADE cargado en borrador: 12 unidades y 37 lecciones» y el código para estudiantes. En «Material:» va una línea por presentación con su unidad, y en «No se cargaron:», lo que quedó afuera (el cronograma y el TP).
- Las 109 actividades no aparecen en esa salida: se confirman con la consulta SQL de la sección de abajo, en el *SQL Editor* de Neon (tiene que dar 12, 37 y 109).
- En el panel docente aparece en borrador.

**6. Probá los dos accesos.** En la web, desde el celular: como estudiante con el código `DEMO26` y como docente con tu PIN.

**7. Probá una pregunta real al tutor.** Con un estudiante del curso de UADE, una vez aprobadas sus lecciones.
- La primera pregunta de cada hora escribe el curso en la caché (con las 37 lecciones aprobadas, unos USD 0,007); las siguientes salen alrededor de USD 0,001.
- Con todas las presentaciones de UADE el material no entra en ese bloque: el tutor suma, sin caché, los fragmentos más parecidos a cada pregunta. Así la consulta queda debajo de los 100.000 tokens, a partir de los cuales Haiku 5.5 cobra 5 veces más.
- Si querés, probá también «Generar actividades de la unidad» en una unidad con su presentación: hasta USD 0,15 (con una presentación de UADE, entre USD 0,02 y 0,06). Quedan en borrador al final de la unidad; si la IA falla, queda un borrador sin IA y el mensaje dice por qué.

**8. Probá una falla, sin gastar.**
- En Render, en *Environment* de `apunta-api`, cambiá `MODELO_TUTOR` por `claude-no-existe` y guardá. Render vuelve a publicar la API en uno o dos minutos.
- Como estudiante, preguntale algo al tutor:
  - Tiene que aparecer «El tutor no está disponible en este momento. Probá de nuevo en unos minutos.».
  - Lo que escribiste sigue en el cuadro.
  - «Te quedan N preguntas hoy» no baja.
- Como docente, en el curso: aviso «Hoy a las HH:MM la IA no respondió (tutor): error de la API de Claude…».
- En *Logs*: una línea `Falla de IA en tutor: error de la API de Claude (tipo=api, código=404, …, curso=…)`, sin el texto del estudiante.
- Volvé a poner `MODELO_TUTOR=claude-haiku-5-5` y guardá. Con la nueva publicación el aviso del docente se borra (vive en memoria) y el tutor vuelve a responder.

**9. Cuidá el consumo de Neon.**
- Durante la primera semana, mirá en Neon *Monitoring* las CU-horas del mes.
- El plan gratis da 100 por proyecto. Si se agotan, Neon suspende la base hasta el mes siguiente.
- Si van a pasar de 100, pasá Neon al plan pago antes del piloto.

Después de esto, cada push a `main` publica solo.

## Variables de entorno

**API (`apunta-api`)**

| Variable | Qué es | Ejemplo |
| --- | --- | --- |
| `DATABASE_URL` | Conexión directa a Neon (sin `-pooler`). Sin esto, la API usa SQLite y **pierde los datos en cada deploy**. | `postgresql://usuario:clave@ep-xxx.us-east-1.aws.neon.tech/neondb?sslmode=require` |
| `ANTHROPIC_API_KEY` | Clave de Claude: arma recorridos, responde en el tutor y corrige respuestas abiertas. | `sk-ant-…` |
| `DOCENTE_PIN` | PIN o clave del panel docente. Largo: lo vas a compartir con el profesor. Sin esto, el panel docente queda abierto. | una frase de 3 o 4 palabras que inventes |
| `SECRET_KEY` | Firma las sesiones. Render la genera solo. Si la cambiás, todos tienen que volver a entrar. | (al azar) |
| `CORS_ORIGINS` | Dirección de la web, sin barra al final. | `https://apunta-web.onrender.com` |
| `MODELO_GENERACION`, `MODELO_TUTOR` | Modelos de Claude para armar recorridos y actividades, y para el tutor. Los dos razonan por defecto: el de generación va con `thinking: between_tools` y el del tutor con `thinking: disabled`, así que el del tutor tiene que aceptarlo (Haiku 5.5 sí; Sonnet 5.5 da error 400). | `claude-sonnet-5-5`, `claude-haiku-5-5` |
| `CODIGO_DEMO` | Código del curso de ejemplo de Ciencia de datos. | `DEMO26` |
| `INSTITUCION_DEMO` | Institución que figura en el curso de ejemplo. | `Universidad (demo)` |
| `PYTHON_VERSION` | Versión de Python en Render. | `3.13.5` |

**Web (`apunta-web`)**

| Variable | Qué es | Ejemplo |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | Dirección de la API. Se graba al compilar. | `https://apunta-api.onrender.com` |
| `NEXT_PUBLIC_CODIGO_DEMO` | Muestra en la portada "Para probar, usá el código DEMO26". Vaciala cuando arranque el piloto real. | `DEMO26` |

## Cargar el borrador de Ciencia de datos (UADE)

Ya está escrito en `api/cursos/ciencia-de-datos-uade.json` y se carga sin gastar IA. Desde `api\`, con las presentaciones de las clases en una carpeta (cada archivo tiene que decir «Clase N» en el nombre; el cronograma y el trabajo práctico quedan afuera):

1. En `api\.env`, cambiá por un rato `DATABASE_URL` por la de Neon (la misma del paso 1).
2. Corré:

```
python scripts\cargar_curso.py --recorrido cursos\ciencia-de-datos-uade.json --carpeta-material "C:\Users\vos\Downloads\Ciencia de datos"
```

3. Volvé a dejar `DATABASE_URL=sqlite:///./apunta.db` en `api\.env`, así las pruebas en tu compu no escriben en producción.
4. En Neon, en *SQL Editor*, confirmá los totales. Tiene que dar 12 unidades, 37 lecciones y 109 actividades:

```sql
SELECT c.codigo,
  (SELECT count(*) FROM modulos m WHERE m.curso_id = c.id) AS unidades,
  (SELECT count(*) FROM lecciones l JOIN modulos m ON l.modulo_id = m.id WHERE m.curso_id = c.id) AS lecciones,
  (SELECT count(*) FROM ejercicios e JOIN lecciones l ON e.leccion_id = l.id JOIN modulos m ON l.modulo_id = m.id WHERE m.curso_id = c.id) AS actividades
FROM cursos c WHERE c.institucion = 'UADE';
```

Queda todo en borrador, con el material de cada clase en su unidad. Si lo corrés dos veces, la segunda no carga nada. Las presentaciones son material del docente: no las publiques en otro lado y, si él no quiere usarlas, borralas desde el panel.

## Antes de la demo con el profesor

- `https://apunta-api.onrender.com/api/salud` responde al toque (plan de USD 7: no se duerme).
- Entraste como docente desde el celular, el curso de UADE está en borrador y tenés a mano el link para estudiantes.
- Si querés que el profesor pruebe el tutor, aprobá antes al menos una unidad: los estudiantes solo ven lecciones aprobadas.

## Antes del piloto (25 de enero)

- Revisá con el docente el curso real (o crealo desde el programa de la materia) y aprobalo.
- Vaciá `NEXT_PUBLIC_CODIGO_DEMO` en la web y volvé a publicarla, así los estudiantes no entran al curso de ejemplo por error.
- Pasá a los estudiantes el link con el código del curso: el panel docente tiene el botón "Copiar link para estudiantes".

## Alternativas

**Railway para la API.** *New Project > Deploy from GitHub repo*, *Root Directory* `api`, *Start Command* `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, mismas variables (y una `SECRET_KEY` larga inventada por vos). El plan Hobby cuesta USD 5 por mes e incluye USD 5 de uso.

**Vercel para la web.** *Root Directory* `web`, variables `NEXT_PUBLIC_API_URL` y `NEXT_PUBLIC_CODIGO_DEMO`. Para un piloto con una institución hace falta el plan Pro.
