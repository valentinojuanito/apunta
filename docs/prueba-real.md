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

El script muestra el costo máximo antes de consultar nada:

```
Costo máximo estimado:
  1. Armar el recorrido (Claude Sonnet)                            hasta USD 0,17
  2 y 3. 4 preguntas al tutor y 1 corrección (Claude Haiku)        hasta USD 0,01
  Total                                                            hasta USD 0,18
```

Escribí `SI` para seguir. Hace tres cosas:

1. Arma el recorrido con Sonnet y lo deja en borrador en el panel docente.
2. Le hace 4 preguntas al tutor sobre las lecciones de Ciencia de datos de UADE, con el curso entero en caché de 1 hora:
   - **Teoría** («¿Qué diferencia hay entre precision y recall?»): tiene que dar una pista, no la explicación completa.
   - **No me sale:** ahí sí explica completo.
   - **Actividad pegada** (la de phishing, preguntando si la opción 0,75 está bien): tiene que marcarla como ejercicio y guiar sin dar ni confirmar el resultado. Si la respuesta menciona 0,75, el script te avisa para que la revises.
   - **Fuera de tema** («¿Quién ganó el mundial de 1986?»): tiene que decir que no está en el material.
3. Corrige una respuesta abierta de la actividad de fraude.

En cada consulta muestra la demora, los tokens (escritos y leídos de caché) y el costo. Desde la segunda pregunta tiene que leer el curso de la caché; si no lo lee, corta para no pasar el tope. Si la IA falla, muestra el motivo (por ejemplo: clave inválida, sin saldo, límite de uso, Claude saturado o sin respuesta en 30 s) y no sigue.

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
