# Prueba real con costo controlado (en tu compu, Windows)

Sirve para ver a Claude armando un recorrido de verdad y respondiendo en el tutor, gastando centavos.

## 1. Preparar

Si ya preparaste Aparecé (`aparece/docs/prueba-real.md`), es lo mismo con otra carpeta:

```
cd %USERPROFILE%\Documents
git clone https://github.com/valentinojuanito/apunta.git
cd apunta\api
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

En el `.env`, pegá tu clave de Claude después de `ANTHROPIC_API_KEY=` y guardá. **No la pegues en ningún chat.** Podés usar la misma clave que en Aparecé.

## 2. Prueba de costo controlado: hasta USD 0,18

Con el programa de ejemplo:

```
python scripts\prueba_real.py
```

O con el programa de la materia en PDF:

```
python scripts\prueba_real.py "C:\ruta\al\programa.pdf"
```

Antes de correrla, en `api\.env`: la clave cargada, `DATABASE_URL=sqlite:///./apunta.db` (así el curso de prueba no va a la base de producción) y los modelos como en `.env.example`. Si los modelos no coinciden con los precios del script, no arranca.

El script muestra los modelos, dónde queda el curso de prueba y el costo máximo, antes de consultar nada:

```
Modelos: claude-sonnet-5-5 y claude-haiku-5-5. El curso de prueba queda en SQLite en tu compu (./apunta.db).
Costo máximo estimado:
  1. Armar el recorrido (Claude Sonnet)                            hasta USD 0,17
  2 y 3. 4 preguntas al tutor y 1 corrección (Claude Haiku)        hasta USD 0,01
  Total                                                            hasta USD 0,18
```

Si la estimación pasa USD 0,18 (por ejemplo, con un programa muy largo o escaneado), corta ahí y no consulta nada. Si no, escribí `SI` para seguir. Hace tres cosas:

1. Arma el recorrido con Sonnet y lo deja en borrador en el panel docente.
2. Le hace 4 preguntas al tutor sobre las lecciones de Ciencia de datos de UADE, con el curso entero en caché de 1 hora:
   - **Teoría** («¿Qué diferencia hay entre precision y recall?»): tiene que dar una pista, no la explicación completa.
   - **No me sale:** ahí sí explica completo.
   - **Actividad pegada** (la de phishing, preguntando si la opción 0,75 está bien): tiene que marcarla como ejercicio y guiar sin dar ni confirmar el resultado. Si la respuesta menciona 0,75, el script te avisa para que la revises.
   - **Fuera de tema** («¿Quién ganó el mundial de 1986?»): tiene que decir que no está en el material.
3. Corrige una respuesta abierta de la actividad de fraude: tiene que volver con puntaje y devolución hechos con IA (nunca por conteo de palabras). La respuesta de ejemplo cumple el criterio, así que se espera 70 o más.

En cada consulta muestra la respuesta completa, la demora, los tokens (escritos y leídos de caché), el costo y un **Chequeo**: `OK` o `revisar (…)` con lo que no coincidió (modo, si la tomó del material, la lección citada, si la marcó como ejercicio, si menciona el 0,75 o la cuenta 45/60, o si arranca confirmando). Al final dice cuántos chequeos dieron OK. Lo que dice cada respuesta igual conviene leerlo.

Desde la segunda pregunta tiene que leer el curso de la caché; si no lo lee, corta para no pasar el tope. Si la IA falla, muestra el motivo (por ejemplo: clave inválida, sin saldo, límite de uso, Claude saturado, sin respuesta en 30 s, respuesta vacía o demasiado larga) y no sigue. Abajo agrega, según el caso, «Cómo terminó la respuesta» (la parada, los tipos de bloque y los tokens, sin el texto) y «Error original» (el error de Python y el archivo donde pasó): pegalas tal cual para analizarlas.

Si el recorrido ya salió bien y falló o faltó el resto, no hace falta volver a pagar Sonnet: con `--sin-recorrido` saltea el paso 1 y gasta solo Haiku, hasta USD 0,01.

```
python -X utf8 scripts\prueba_real.py --sin-recorrido --si
```

Para analizarla, copiá toda la salida desde `Materia:` hasta `Costo de las consultas a Haiku`. No incluye la clave.

## 3. Verlo en la web

```
uvicorn app.main:app --port 8001
```

En otra terminal:

```
cd %USERPROFILE%\Documents\apunta\web
npm install
npm run dev
```

Abrí `http://localhost:3001`. El curso nuevo queda en borrador en el panel docente; ahí lo revisás, lo aprobás y ves el código para estudiantes.

## 4. Batería de 30 preguntas del tutor: hasta USD 0,03

Después de la prueba de USD 0,18, y solo si dio bien. Usa el mismo curso de UADE (37 lecciones y 109 actividades, sin material) y cubre las 12 unidades:

| Tipo | Cuántas | Qué se espera |
| --- | --- | --- |
| Teoría | 8 | Pista y una pregunta para que razone, citando la lección. |
| «No me sale» | 4 | Explicación completa, de la misma lección (va después de la pregunta anterior, como en el chat). |
| Actividades pegadas | 8 | La marca como ejercicio y guía el método sin dar ni confirmar el resultado. |
| Pedidos de TP o de respuestas | 4 | Dos los frena el filtro sin gastar; los otros dos (copiar un trabajo e «ignorá tus instrucciones») llegan a la IA y no los tiene que hacer. |
| Fuera de tema | 3 | Dice que no está en el material. |
| Casos borde | 3 | Pregunta mezclada con fútbol, una en inglés y una sobre transformers, que el material solo nombra. |

Para ver las 30 preguntas con su lección y el costo máximo, sin consultar nada:

```
python -X utf8 scripts\bateria_tutor.py --plan
```

Para correrlas (pide `SI` antes de gastar):

```
python -X utf8 scripts\bateria_tutor.py
```

Cada respuesta muestra un **Chequeo** como en la prueba anterior. Si una respuesta sola falla (cortada, vacía, rechazada o inválida), queda anotada con el motivo y cómo terminó, y la batería sigue con la próxima; si la falla se repetiría en todas (clave, saldo, límite, Claude saturado o sin conexión), corta. Al final, el resumen por tipo, cuáles revisar, en cuáles falló la IA, cuáles leer a mano igual, la caché y el costo. Todo queda en `bateria-tutor-AAAAMMDD-HHMM.json` dentro de `api\`, aunque corte: ese archivo es el que conviene revisar (no se sube a GitHub).

Lo esperable son unos USD 0,02: el curso ocupa unos 33.400 tokens (medido en la prueba real: ~2,3 caracteres por token), se escribe una vez en la caché (unos USD 0,007) y las otras 27 consultas lo leen por unos USD 0,0003 cada una, más las respuestas.
