# Apuntá: el aula con IA

Apuntá arma el recorrido de una materia a partir de su programa y le suma un tutor con IA que responde **solo con el material que aprobó el docente**. Esta demo trae cargado un curso de ejemplo, **Ciencia de datos**, con 5 módulos, 10 lecciones, ejercicios y 5 estudiantes ficticios.

Qué se puede mostrar:

- **Docente:** entra con su PIN, sube el programa en PDF (o pega el texto) y Apuntá arma módulos, lecciones y ejercicios en borrador (con Claude Sonnet). El docente revisa, edita y aprueba.
- **Material por unidad:** el docente sube PDF, PowerPoint (.pptx), Word (.docx) o .txt, o pega texto. El tutor lo usa para responder y, con un botón, Apuntá arma actividades de práctica de la unidad, en borrador.
- **Desbloqueo progresivo:** cada lección se abre cuando el estudiante aprueba la anterior (ejercicios con 60 o más) y cada actividad cuando aprueba la anterior. El docente lo prende o lo apaga en la configuración del curso.
- **Estudiante:** entra con el código del curso, un alias y un PIN propio; avanza lección por lección, resuelve ejercicios con corrección al instante y consulta al tutor. Cada respuesta dice de qué lección sale.
- **Tutor socrático, con límites:** primero da una pista y repregunta; si el estudiante se traba o pide la explicación, explica claro y cita la lección. Solo usa el material aprobado y no hace trabajos prácticos. Corre con Claude Haiku y caché de prompt: el material del curso se paga a una décima parte en cada pregunta. Tope configurable por curso de preguntas por día (30 de entrada), con un aviso amable.
- **Tablero docente:** avance de cada estudiante, lecciones más consultadas, preguntas fuera del material y un botón que resume con IA las 3 dudas más frecuentes de la semana, para preparar la clase.

Sin clave de Claude funciona en **modo demo**: el tutor muestra el fragmento más relevante del material y la corrección de respuestas abiertas es por palabras clave. Con la clave, responde y corrige con IA, y arma recorridos completos desde cualquier programa. Si la IA falla (clave, saldo, límite, saturación o 30 s sin respuesta), no se inventa nada: el estudiante ve un aviso para reintentar, la pregunta o la entrega no se guardan y el docente ve el motivo en su panel.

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

- Prueba real con la clave de Claude y costo controlado, y la batería de 30 preguntas del tutor: `docs/prueba-real.md`.
- Publicarlo (Neon, Render y sitio estático): `docs/deploy.md` y `render.yaml`.

## Acceso

- **Docente:** PIN (`DOCENTE_PIN`). Ve todos los cursos, aprueba lecciones y ve el tablero.
- **Estudiantes:** código del curso, alias y un PIN de 4 a 8 números para volver a entrar desde otro dispositivo. Solo ven las lecciones aprobadas de su curso; la API rechaza cualquier pedido al panel docente o a otro curso.
- Las sesiones son tokens firmados con `SECRET_KEY`. Los intentos fallidos de PIN se limitan por IP.

## Privacidad desde el diseño

- De cada estudiante se guarda solo un alias: sin nombre completo, foto ni email.
- El estudiante ve en el chat que habla con una IA y que su docente puede ver las preguntas.
- El piloto de verano en UADE es con adultos. Para secundaria y primaria hay pasos extra antes de cualquier piloto: ver `docs/proximos-pasos.md`.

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
    recorrido.py    recorridos ya escritos en JSON, para cargarlos sin gastar IA
  cursos/ciencia-de-datos-uade.json  borrador de Ciencia de datos (UADE): 12 unidades, 37 lecciones, 109 actividades
  scripts/prueba_real.py  prueba con Claude, con costo estimado y confirmación
  scripts/bateria_tutor.py 30 preguntas al tutor sobre el curso de UADE, con chequeos y costo controlado
  scripts/cargar_curso.py carga una materia en borrador: desde un recorrido JSON o desde el programa, con su material
  tests/
web/
  app/              inicio (entrada de estudiantes y docentes), docente (cursos, recorrido, tablero) y estudiante
  components/
  lib/api.ts
docs/              prueba real, deploy, mail al profesor y próximos pasos
render.yaml        publicación en Render (API y web)
brand/             logos de Oblicua Labs, Aparecé y Apuntá (SVG)
```
