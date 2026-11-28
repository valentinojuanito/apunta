# Apuntá: el aula con IA

Apuntá arma el recorrido de una materia a partir de su programa y le suma un tutor con IA que responde **solo con el material que aprobó el docente**. Esta demo trae cargado un curso de ejemplo, **Ciencia de datos**, con 5 módulos, 10 lecciones, ejercicios y 5 estudiantes ficticios.

Qué se puede mostrar:

- **Docente:** entra con su PIN, sube el programa en PDF (o pega el texto) y Apuntá arma módulos, lecciones y ejercicios en borrador. El docente revisa, edita y aprueba. En el tablero ve el avance de cada estudiante, las lecciones más consultadas y las preguntas que quedaron fuera del material.
- **Estudiante:** entra con el código del curso, un alias y un PIN propio; avanza lección por lección, resuelve ejercicios con corrección al instante y consulta al tutor. Cada respuesta dice de qué lección sale.
- **Tutor con límites:** si la pregunta no está en el material, no la responde. Si le piden que haga el trabajo práctico, no lo hace y ofrece ayuda para entender.

Sin clave de Claude funciona en **modo demo**: el tutor muestra el fragmento más relevante del material y la corrección de respuestas abiertas es por palabras clave. Con la clave, responde y corrige con IA, y arma recorridos completos desde cualquier programa.

## Cómo correrlo

Necesitás Python 3.11 o más nuevo y Node 20 o más nuevo. Usa los puertos 8001 y 3001, así podés tener Aparecé abierto al mismo tiempo.

**API** (puerto 8001):

```bash
cd api
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # opcional: ANTHROPIC_API_KEY para el modo real
uvicorn app.main:app --reload --port 8001
```

**Web** (puerto 3001):

```bash
cd web
npm install
npm run dev
```

Abrí http://localhost:3001. Como estudiante, entrá con el código `DEMO26`. El panel docente pide PIN solo si la API tiene `DOCENTE_PIN`. Para volver al curso de ejemplo limpio, borrá `api/apunta.db` y reiniciá la API.

**Tests:** `cd api && pytest`. **Web:** `npm run build` revisa tipos y lint y genera el sitio estático en `web/out`.

- Prueba real con la clave de Claude y costo controlado: `docs/prueba-real.md`.
- Publicarlo (Neon, Render y sitio estático): `docs/deploy.md` y `render.yaml`.

## Acceso

- **Docente:** PIN (`DOCENTE_PIN`). Ve todos los cursos, aprueba lecciones y ve el tablero.
- **Estudiantes:** código del curso, alias y un PIN de 4 a 8 números para volver a entrar desde otro dispositivo. Solo ven las lecciones aprobadas de su curso; la API rechaza cualquier pedido al panel docente o a otro curso.
- Las sesiones son tokens firmados con `SECRET_KEY`. Los intentos fallidos de PIN se limitan por IP.

## Privacidad desde el diseño

- De cada estudiante se guarda solo un alias: sin nombre completo, foto ni email.
- El estudiante ve en el chat que habla con una IA y que su docente puede ver las preguntas.
- El piloto de verano en UADE es con adultos. Para secundaria y primaria hay pasos extra antes de cualquier piloto: ver `docs/              prueba real, deploy, mail al profesor y próximos pasos
render.yaml        publicación en Render (API y web)`.

## Estructura

```
api/
  app/
    main.py         rutas de la API (públicas, docente y estudiante)
    seguridad.py    PIN del docente, código de curso, sesiones firmadas y límite de intentos
    programa.py     lectura del programa en PDF o texto
    semilla.py      curso de ejemplo de Ciencia de datos y estudiantes ficticios
    generador.py    recorrido desde el programa (Claude o borrador de demo)
    tutor.py        tutor limitado al material aprobado, con fuentes
    correccion.py   corrección de ejercicios
    texto.py        búsqueda BM25 sobre las lecciones
  scripts/prueba_real.py  prueba con Claude, con costo estimado y confirmación
  tests/
web/
  app/              inicio (entrada de estudiantes y docentes), docente (cursos, recorrido, tablero) y estudiante
  components/
  lib/api.ts
docs/              prueba real, deploy, mail al profesor y próximos pasos
render.yaml        publicación en Render (API y web)
```
