# Apuntá

Producto de Oblicua Labs, el venture studio de Valentino. Apuntá es capacitación en IA para empresas y recorridos de aprendizaje con IA para instituciones privadas (universidad, secundaria y, con la IA del lado del docente, primaria). Un mismo motor para los tres clientes. Pilotos: verano en UADE (Ciencia de datos, desde el 25 de enero de 2027), una empresa de 10 o más personas en febrero y secundaria desde marzo.

## Stack

- `api/`: FastAPI + SQLAlchemy 2 (SQLite en local; Postgres con `DATABASE_URL`). Python 3.11+.
- `web/`: Next.js 15 (App Router) + React 19 + Tailwind 4 + react-markdown. TypeScript estricto.
- IA: SDK oficial de Anthropic, con salidas estructuradas (`output_config.format` con JSON schema). Los modelos 5.5 razonan por defecto y ese razonamiento cuenta dentro de `max_tokens`: el tutor, la corrección y el resumen (todo lo que pasa por `pedir_json`, con Haiku 5.5) lo apagan con `thinking: {"type": "disabled"}`; el recorrido y las actividades (`pedir_a_sonnet`, con Sonnet 5.5, que no acepta `disabled`) usan `{"type": "between_tools"}`. Los dos leen la respuesta con `leer_json` (cortada, rechazada, vacía o inválida, con el motivo).
- Tokens: en castellano, con Haiku 5.5, unos 2,3 caracteres por token (medido). Arriba de 100.000 tokens por consulta, Haiku 5.5 cobra 5 veces más: por eso `MAX_CONTEXTO` es de 180.000 caracteres.

## Comandos

- API: `cd api && uvicorn app.main:app --reload --port 8001`
- Tests: `cd api && pytest` (tienen que pasar antes de dar algo por terminado)
- Web: `cd web && npm run dev`; antes de terminar, `npm run build`
- Borrador de Ciencia de datos (UADE), sin gastar IA: `cd api && python scripts/cargar_curso.py --recorrido cursos/ciencia-de-datos-uade.json --carpeta-material <carpeta con las clases>`. Las presentaciones son del docente: no se suben al repositorio.

## Reglas del producto

- **El docente aprueba todo.** Lo que genera la IA queda en borrador; los estudiantes solo ven lecciones aprobadas.
- **El tutor responde solo con el material aprobado** (lecciones aprobadas y material que sube el docente) y dice de qué lección sale. Si no está en el material, no inventa. Es socrático: primero pista y repregunta; si el estudiante se traba, explica. No hace trabajos prácticos ni evaluaciones por el estudiante.
- **Costos:** Sonnet para generar recorridos y actividades; Haiku con caché de prompt para el tutor; tope de preguntas por día por curso.
- **Datos mínimos.** Estudiantes con alias; nada de nombre completo, foto ni email. Los datos de cada institución quedan separados.
- **Menores.** No sumar ninguna función donde un menor hable directo con la IA sin antes cumplir las salvaguardas de Anthropic para organizaciones que atienden a menores (verificación de edad, moderación, monitoreo, aviso de que es una IA) y revisar el acuerdo con la institución con un abogado. En primaria, la IA trabaja solo para el docente.
- **Se avisa que es una IA** en todo lugar donde un estudiante interactúa con ella.

## Convenciones

- Textos de la interfaz en castellano rioplatense, con voseo, claros y cortos.
- Nombres de variables y funciones en castellano, como el código que ya existe.
- Cambios chicos, con tests. Nada de secretos en el repositorio.

## Qué sigue

Ver `docs/proximos-pasos.md`.
