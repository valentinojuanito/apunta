# Próximos pasos de Apuntá

En orden. Cada uno es una tarea para pedirle a Claude Code.

## Hecho

- Carga del programa en PDF o texto, con un borrador limpio por unidades aunque no haya IA.
- Acceso separado: PIN del docente; código del curso, alias y PIN para estudiantes.
- Archivos para publicar (`render.yaml`, `docs/deploy.md`) y prueba real con costo estimado.
- Borrador del mail al profesor (`docs/mail-santiago.md`).
- Material por unidad (PDF, PowerPoint, Word, texto), actividades generadas y desbloqueo progresivo con interruptor.
- Tutor socrático con Claude Haiku y caché de prompt, y tope de preguntas por día por curso.
- Resumen de las 3 dudas de la semana en el tablero docente.
- Script para cargar una materia completa desde archivos (`scripts/cargar_curso.py`).
- Borrador de Ciencia de datos (UADE) escrito a partir de las presentaciones del segundo cuatrimestre de 2026, sin gastar IA: 12 unidades, 37 lecciones y 109 actividades (`api/cursos/ciencia-de-datos-uade.json`). Se carga con `--recorrido` y `--carpeta-material` (`docs/deploy.md`).

## Con el profesor (mail el lunes 30 de noviembre)

1. **Mandar el mail** (`docs/mail-santiago.md`): pide 15 minutos para mostrarle el borrador de su materia.
2. **Publicar la demo** siguiendo `docs/deploy.md`, con la API en el plan pago para que no tarde en abrir, y cargar el borrador con el material de las clases.
3. **Prueba real** con la clave de Claude (`docs/prueba-real.md`).
4. **Video corto de 2 minutos** recorriendo docente y estudiante, para la charla y para la primera semana de cursada.
5. **Después de la charla:** pasarle el link, el PIN y el código para que lo pruebe solo.

## Para el piloto de verano (desde el 25 de enero)

6. **Revisar el borrador con el profesor:** que edite y apruebe unidad por unidad antes del 25 de enero. Falta material sobre tableros de control.
7. **Más actividades por unidad,** si las pide: con la clave de Claude se generan con el material de cada clase y quedan en borrador.
8. **Métricas del piloto:** uso semanal por estudiante y el criterio de éxito acordado (por ejemplo, 70% de uso semanal durante el mes).
9. **Encuesta de cierre** para estudiantes y docente, y un resumen para la reunión con la dirección.

## Para empresas (febrero)

10. **Curso «IA para el trabajo»** desde el programa de ejemplo, con casos por área y un proyecto aplicado.
11. **Reporte para RR. HH.:** avance por persona y casos aplicados.

## Para secundaria (marzo) y primaria

12. **Separación por institución** en toda la base, con roles de dirección, docente y estudiante.
13. **Modo docente para primaria:** la IA arma ejercicios para el docente; el estudiante no chatea con la IA.
14. **Salvaguardas para menores** antes de cualquier uso directo: verificación de edad, moderación, monitoreo, aviso de que es una IA y consentimiento de los padres a través de la institución. Revisión con abogado.

## Más adelante

- Juego de historia alternativa, estilo Pax Historia, como actividad dentro de una materia.
- Búsqueda con embeddings cuando el material de un curso crezca.
