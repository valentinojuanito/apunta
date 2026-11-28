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
  Armar el recorrido (Claude Sonnet)           hasta USD 0,17
  3 preguntas al tutor (Claude Haiku)          hasta USD 0,01
  Total                                        hasta USD 0,18
```

Escribí `SI` para seguir. Vas a ver los módulos y las lecciones que armó, y las respuestas del tutor a tres preguntas: una del material, una que no está en el material y un pedido de que haga el trabajo práctico. Las dos últimas las tiene que rechazar.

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
