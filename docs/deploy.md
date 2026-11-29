# Publicar Apuntá

La meta: un link que el profesor abre desde el celular o la compu y prueba en 2 minutos, sin instalar nada.

| Pieza | Dónde | Costo |
| --- | --- | --- |
| Base de datos | Postgres en [Neon](https://neon.com) | Gratis: 1 GB por proyecto. |
| API | Web service de Python en [Render](https://render.com) | Gratis para armarlo. Para la demo y el piloto, USD 7 por mes (plan `0.5c-512mb`). |
| Web | Sitio estático en Render | Gratis. |

**Por qué pagar la API para la demo.** El plan gratis de Render se duerme a los 15 minutos sin uso y tarda cerca de un minuto en despertar. El profesor que abre el link vería la página sin datos durante ese minuto.

**Por qué no Vercel gratis.** Sus términos dicen que el plan Hobby es solo para uso personal o no comercial; un piloto con una universidad es comercial. La web es un sitio estático (`npm run build` genera `web/out`), así que en Render se publica gratis. En Vercel haría falta el plan Pro (USD 20 por mes).

## Paso a paso

Las claves, el PIN y la conexión a la base se pegan en los paneles de Neon y Render. Nunca en un chat ni en el código.

1. **Neon.** *New Project*, región *AWS US East 1 (N. Virginia)*. Copiá la *connection string*: es la `DATABASE_URL`. Usá un proyecto distinto del de Aparecé: los datos de cada producto quedan separados.
2. **Render.** *New > Blueprint* y elegí el repositorio `apunta`. Render arma `apunta-api` y `apunta-web` y te pide los valores marcados (tabla de abajo). `SECRET_KEY` la genera Render solo.
3. **Probá la API.** `https://apunta-api.onrender.com/api/salud` tiene que decir `"modo": "real"` y `"pide_pin": true`.
4. **Ajustá las direcciones** si Render les puso otro nombre: `CORS_ORIGINS` en la API y `NEXT_PUBLIC_API_URL` en la web. La web se tiene que volver a publicar (*Manual Deploy*) cuando cambia esa variable.
5. **Probá los dos accesos.** En la web: como estudiante con el código `DEMO26`, y como docente con tu PIN.

Después de esto, cada push a `main` publica solo.

## Variables de entorno

**API (`apunta-api`)**

| Variable | Qué es | Ejemplo |
| --- | --- | --- |
| `DATABASE_URL` | Conexión a Neon. Sin esto, la API usa SQLite y **pierde los datos en cada deploy**. | `postgresql://usuario:clave@ep-xxx.us-east-1.aws.neon.tech/neondb?sslmode=require` |
| `ANTHROPIC_API_KEY` | Clave de Claude: arma recorridos, responde en el tutor y corrige respuestas abiertas. | `sk-ant-…` |
| `DOCENTE_PIN` | PIN o clave del panel docente. Largo: lo vas a compartir con el profesor. Sin esto, el panel docente queda abierto. | una frase de 3 o 4 palabras que inventes |
| `SECRET_KEY` | Firma las sesiones. Render la genera solo. Si la cambiás, todos tienen que volver a entrar. | (al azar) |
| `CORS_ORIGINS` | Dirección de la web, sin barra al final. | `https://apunta-web.onrender.com` |
| `MODELO_GENERACION`, `MODELO_TUTOR` | Modelos de Claude para armar recorridos y para el tutor. | `claude-sonnet-5-5`, `claude-haiku-5-5` |
| `CODIGO_DEMO` | Código del curso de ejemplo de Ciencia de datos. | `DEMO26` |
| `INSTITUCION_DEMO` | Institución que figura en el curso de ejemplo. | `Universidad (demo)` |
| `PYTHON_VERSION` | Versión de Python en Render. | `3.13.5` |

**Web (`apunta-web`)**

| Variable | Qué es | Ejemplo |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | Dirección de la API. Se graba al compilar. | `https://apunta-api.onrender.com` |
| `NEXT_PUBLIC_CODIGO_DEMO` | Muestra en la portada "Para probar, usá el código DEMO26". Vaciala cuando arranque el piloto real. | `DEMO26` |

## Cargar el borrador de Ciencia de datos (UADE)

Ya está escrito en `api/cursos/ciencia-de-datos-uade.json` y se carga sin gastar IA. Desde `api/`, con la `DATABASE_URL` de Neon en `api/.env` y las presentaciones de las clases en una carpeta (cada archivo tiene que decir «Clase N» en el nombre; el cronograma y el trabajo práctico quedan afuera):

```bash
python scripts/cargar_curso.py --recorrido cursos/ciencia-de-datos-uade.json --carpeta-material "C:/Users/vos/Downloads/Ciencia de datos"
```

Queda todo en borrador, con el material de cada clase en su unidad. Si lo corrés dos veces, la segunda no carga nada. Las presentaciones son material del docente: no las publiques en otro lado y, si él no quiere usarlas, borralas desde el panel.

## Antes del piloto (25 de enero)

- Revisá con el docente el curso real (o crealo desde el programa de la materia) y aprobalo.
- Vaciá `NEXT_PUBLIC_CODIGO_DEMO` en la web y volvé a publicarla, así los estudiantes no entran al curso de ejemplo por error.
- Pasá a los estudiantes el link con el código del curso: el panel docente tiene el botón "Copiar link para estudiantes".

## Alternativas

**Railway para la API.** *New Project > Deploy from GitHub repo*, *Root Directory* `api`, *Start Command* `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, mismas variables (y una `SECRET_KEY` larga inventada por vos). El plan Hobby cuesta USD 5 por mes e incluye USD 5 de uso.

**Vercel para la web.** *Root Directory* `web`, variables `NEXT_PUBLIC_API_URL` y `NEXT_PUBLIC_CODIGO_DEMO`. Para un piloto con una institución hace falta el plan Pro.
