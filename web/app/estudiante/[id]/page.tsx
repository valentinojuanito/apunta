"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Markdown } from "@/components/Markdown";
import { api, type Alumno, type Curso, type Ejercicio, type Entrega, type PreguntaTutor } from "@/lib/api";

function BloqueEjercicio({
  ejercicio,
  alumnoId,
  previa,
  onEntrega,
}: {
  ejercicio: Ejercicio;
  alumnoId: string;
  previa?: Entrega;
  onEntrega: () => void;
}) {
  const [respuesta, setRespuesta] = useState<string>("");
  const [resultado, setResultado] = useState<Entrega | undefined>(previa);
  const [enviando, setEnviando] = useState(false);

  async function enviar() {
    if (!respuesta) return;
    setEnviando(true);
    try {
      const r = await api.responder(ejercicio.id, alumnoId, respuesta);
      setResultado({ ...r, respuesta });
      onEntrega();
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4">
      <p className="font-medium">{ejercicio.enunciado}</p>
      {ejercicio.tipo === "opcion" ? (
        <div className="mt-3 space-y-1.5">
          {ejercicio.opciones.map((o, i) => (
            <label key={i} className="flex cursor-pointer items-start gap-2 text-sm">
              <input
                type="radio"
                name={ejercicio.id}
                value={i}
                checked={respuesta === String(i)}
                onChange={() => setRespuesta(String(i))}
                className="mt-1 accent-[var(--color-marca)]"
              />
              <span>{o}</span>
            </label>
          ))}
        </div>
      ) : (
        <textarea
          value={respuesta}
          onChange={(e) => setRespuesta(e.target.value)}
          rows={4}
          placeholder="Escribí tu respuesta"
          className="mt-3 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-marca focus:outline-none"
        />
      )}
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          onClick={enviar}
          disabled={enviando || !respuesta}
          className="rounded-lg bg-marca px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-50"
        >
          {enviando ? "Corrigiendo…" : resultado ? "Responder de nuevo" : "Responder"}
        </button>
        {resultado && (
          <p className={`text-sm ${resultado.puntaje >= 60 ? "text-marca" : "text-amber-700"}`}>
            <strong>{resultado.puntaje} / 100.</strong> {resultado.devolucion}
          </p>
        )}
      </div>
    </div>
  );
}

function Tutor({
  cursoId,
  alumnoId,
  historial,
  onIrALeccion,
}: {
  cursoId: string;
  alumnoId: string;
  historial: PreguntaTutor[];
  onIrALeccion: (id: string) => void;
}) {
  const [mensajes, setMensajes] = useState<PreguntaTutor[]>(historial);
  const [texto, setTexto] = useState("");
  const [pensando, setPensando] = useState(false);
  const fin = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fin.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [mensajes, pensando]);

  async function preguntar(e: React.FormEvent) {
    e.preventDefault();
    const pregunta = texto.trim();
    if (!pregunta) return;
    setTexto("");
    setPensando(true);
    try {
      const r = await api.preguntar(cursoId, alumnoId, pregunta);
      setMensajes((m) => [...m, r]);
    } finally {
      setPensando(false);
    }
  }

  return (
    <aside className="flex h-[calc(100vh-7rem)] flex-col rounded-xl border border-stone-200 bg-white shadow-sm lg:sticky lg:top-4">
      <div className="border-b border-stone-100 px-4 py-3">
        <p className="font-semibold">Tutor</p>
        <p className="text-xs text-stone-500">
          Estás hablando con una IA. Responde solo con el material que aprobó tu docente, y tu docente puede ver las
          preguntas.
        </p>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-3">
        {mensajes.length === 0 && (
          <p className="text-sm text-stone-500">Preguntá lo que no te quedó claro de las lecciones.</p>
        )}
        {mensajes.map((m) => (
          <div key={m.id} className="space-y-2">
            <p className="ml-8 rounded-2xl rounded-br-sm bg-marca px-3 py-2 text-sm text-white">{m.texto}</p>
            <div
              className={`mr-4 rounded-2xl rounded-bl-sm px-3 py-2 ${
                m.en_tema ? "bg-stone-100" : "bg-amber-50 text-amber-900"
              }`}
            >
              <Markdown texto={m.respuesta} className="!text-sm" />
              {m.fuentes.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {m.fuentes.map((f) => (
                    <button
                      key={f.leccion_id}
                      onClick={() => onIrALeccion(f.leccion_id)}
                      className="rounded-full border border-marca/40 bg-white px-2 py-0.5 text-xs text-marca hover:bg-marca-claro"
                    >
                      Lección: {f.titulo}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        {pensando && <p className="text-sm text-stone-500">Pensando…</p>}
        <div ref={fin} />
      </div>
      <form onSubmit={preguntar} className="flex gap-2 border-t border-stone-100 p-3">
        <input
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder="Escribí tu pregunta"
          className="flex-1 rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-marca focus:outline-none"
        />
        <button
          disabled={pensando || !texto.trim()}
          className="rounded-lg bg-marca px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
        >
          Enviar
        </button>
      </form>
    </aside>
  );
}

export default function Estudiante() {
  const { id } = useParams<{ id: string }>();
  const [alumno, setAlumno] = useState<Alumno | null>(null);
  const [curso, setCurso] = useState<Curso | null>(null);
  const [actual, setActual] = useState<string | null>(null);

  const cargar = useCallback(async () => {
    const a = await api.alumno(id);
    setAlumno(a);
    const c = await api.curso(a.curso_id, "alumno");
    setCurso(c);
    return { a, c };
  }, [id]);

  useEffect(() => {
    cargar().then(({ a, c }) => {
      const lecciones = c.modulos.flatMap((m) => m.lecciones);
      const siguiente = lecciones.find((l) => !a.completadas.includes(l.id)) ?? lecciones[0];
      setActual(siguiente?.id ?? null);
    });
  }, [cargar]);

  if (!alumno || !curso) return <p className="text-stone-500">Cargando…</p>;

  const lecciones = curso.modulos.flatMap((m) => m.lecciones);
  const leccion = lecciones.find((l) => l.id === actual);
  const hechas = lecciones.filter((l) => alumno.completadas.includes(l.id)).length;
  const avance = lecciones.length ? Math.round((100 * hechas) / lecciones.length) : 0;
  const indice = leccion ? lecciones.indexOf(leccion) : -1;

  async function marcarVista() {
    if (!leccion || !alumno) return;
    await api.completar(leccion.id, alumno.id);
    await cargar();
    const proxima = lecciones[indice + 1];
    if (proxima) setActual(proxima.id);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link href="/" className="text-sm text-marca hover:underline">
            ← Inicio
          </Link>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">{curso.nombre}</h1>
          <p className="text-sm text-stone-600">
            {curso.institucion} · Hola, {alumno.alias}
          </p>
        </div>
        <div className="w-56">
          <div className="flex justify-between text-xs text-stone-600">
            <span>Tu avance</span>
            <span>
              {hechas} de {lecciones.length}
            </span>
          </div>
          <div className="mt-1 h-2 rounded-full bg-stone-200">
            <div className="h-full rounded-full bg-marca" style={{ width: `${avance}%` }} />
          </div>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[230px_1fr_340px]">
        <nav className="space-y-4 rounded-xl border border-stone-200 bg-white p-4 shadow-sm lg:sticky lg:top-4 lg:self-start">
          {curso.modulos.map((m) => (
            <div key={m.id}>
              <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                {m.orden}. {m.titulo}
              </p>
              <ul className="mt-1.5 space-y-1">
                {m.lecciones.map((l) => {
                  const hecha = alumno.completadas.includes(l.id);
                  return (
                    <li key={l.id}>
                      <button
                        onClick={() => setActual(l.id)}
                        className={`flex w-full items-start gap-2 rounded-md px-2 py-1 text-left text-sm ${
                          l.id === actual ? "bg-marca-claro font-semibold text-marca" : "hover:bg-stone-50"
                        }`}
                      >
                        <span className={hecha ? "text-marca" : "text-stone-300"}>{hecha ? "✓" : "○"}</span>
                        <span>{l.titulo}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        <article className="space-y-5 rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
          {leccion ? (
            <>
              <div>
                <p className="text-xs uppercase tracking-wide text-stone-500">
                  Lección {indice + 1} de {lecciones.length} · {leccion.minutos} min
                </p>
                <h2 className="mt-1 text-2xl font-bold">{leccion.titulo}</h2>
              </div>
              <Markdown texto={leccion.contenido} />
              {leccion.ejercicios.length > 0 && (
                <div className="space-y-3">
                  <h3 className="font-bold">Practicá</h3>
                  {leccion.ejercicios.map((e) => (
                    <BloqueEjercicio
                      key={e.id}
                      ejercicio={e}
                      alumnoId={alumno.id}
                      previa={alumno.entregas[e.id]}
                      onEntrega={() => {}}
                    />
                  ))}
                </div>
              )}
              <div className="flex justify-end border-t border-stone-100 pt-4">
                <button
                  onClick={marcarVista}
                  className="rounded-lg bg-marca px-4 py-2 text-sm font-semibold text-white hover:opacity-90"
                >
                  {alumno.completadas.includes(leccion.id) ? "Seguir con la próxima" : "Listo, siguiente lección"}
                </button>
              </div>
            </>
          ) : (
            <p className="text-stone-500">Tu docente todavía no publicó lecciones.</p>
          )}
        </article>

        <Tutor
          key={alumno.id}
          cursoId={curso.id}
          alumnoId={alumno.id}
          historial={alumno.preguntas}
          onIrALeccion={(lid) => setActual(lid)}
        />
      </div>
    </div>
  );
}
