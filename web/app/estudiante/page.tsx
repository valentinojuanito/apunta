"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Markdown } from "@/components/Markdown";
import { api, ErrorApi, sesiones, type Alumno, type Curso, type Ejercicio, type Entrega, type PreguntaTutor } from "@/lib/api";

function BloqueEjercicio({
  ejercicio,
  previa,
  onEntrega,
}: {
  ejercicio: Ejercicio;
  previa?: Entrega;
  onEntrega: () => void;
}) {
  const [respuesta, setRespuesta] = useState<string>("");
  const [resultado, setResultado] = useState<Entrega | undefined>(previa);
  const [enviando, setEnviando] = useState(false);
  const [falla, setFalla] = useState<string | null>(null);

  async function enviar() {
    if (!respuesta) return;
    setEnviando(true);
    setFalla(null);
    try {
      const r = await api.responder(ejercicio.id, respuesta);
      setResultado({ ...r, respuesta });
      onEntrega();
    } catch (e) {
      // No es un puntaje: la respuesta no se guardó y sigue escrita para volver a mandarla.
      setFalla(e instanceof Error ? e.message : "No se pudo enviar. Probá de nuevo.");
    } finally {
      setEnviando(false);
    }
  }

  if (ejercicio.bloqueado)
    return (
      <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 p-4 text-sm text-stone-500">
        <span aria-hidden>🔒</span> Se abre cuando apruebes el ejercicio anterior.
      </div>
    );

  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4">
      <p className="whitespace-pre-line font-medium">{ejercicio.enunciado}</p>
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
        {resultado && !falla && (
          <p className={`text-sm ${resultado.puntaje >= 60 ? "text-marca" : "text-amber-700"}`}>
            <strong>{resultado.puntaje} / 100.</strong> {resultado.devolucion}
          </p>
        )}
        {falla && (
          <p role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {falla}
          </p>
        )}
      </div>
    </div>
  );
}

function Tutor({
  historial,
  restantesAlEntrar,
  onIrALeccion,
}: {
  historial: PreguntaTutor[];
  restantesAlEntrar: number;
  onIrALeccion: (id: string) => void;
}) {
  const [mensajes, setMensajes] = useState<PreguntaTutor[]>(historial);
  const [texto, setTexto] = useState("");
  const [pensando, setPensando] = useState(false);
  const [restantes, setRestantes] = useState(restantesAlEntrar);
  const [tope, setTope] = useState<string | null>(null);
  const [falla, setFalla] = useState<string | null>(null);
  const fin = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fin.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [mensajes, pensando]);

  async function preguntar(e: React.FormEvent) {
    e.preventDefault();
    const pregunta = texto.trim();
    if (!pregunta) return;
    setTexto("");
    setFalla(null);
    setPensando(true);
    try {
      const r = await api.preguntar(pregunta);
      setMensajes((m) => [...m, r]);
      if (r.restantes !== undefined) setRestantes(r.restantes);
    } catch (err) {
      if (err instanceof ErrorApi && err.estado === 429) {
        setTope(err.message);
        setRestantes(0);
      } else if (err instanceof ErrorApi && err.estado === 503) {
        setFalla(err.message); // la IA no respondió: la pregunta no se guardó ni cuenta para el tope
      } else {
        setFalla("No se pudo enviar la pregunta. Probá de nuevo.");
      }
      setTexto(pregunta);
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
                  {m.fuentes.map((f) =>
                    f.leccion_id ? (
                      <button
                        key={f.titulo}
                        onClick={() => onIrALeccion(f.leccion_id)}
                        className="rounded-full border border-marca/40 bg-white px-2 py-0.5 text-xs text-marca hover:bg-marca-claro"
                      >
                        Lección: {f.titulo}
                      </button>
                    ) : (
                      <span key={f.titulo} className="rounded-full border border-stone-300 bg-white px-2 py-0.5 text-xs text-stone-600">
                        {f.titulo}
                      </span>
                    ),
                  )}
                </div>
              )}
            </div>
          </div>
        ))}
        {pensando && <p className="text-sm text-stone-500">Pensando…</p>}
        {tope && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{tope}</p>}
        {falla && (
          <p role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {falla}
          </p>
        )}
        <div ref={fin} />
      </div>
      <p className="px-4 pt-2 text-xs text-stone-500">
        {restantes > 0 ? `Te quedan ${restantes} preguntas hoy.` : "Por hoy llegaste al tope de preguntas."}
      </p>
      <form onSubmit={preguntar} className="flex gap-2 border-t border-stone-100 p-3">
        <input
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder="Escribí tu pregunta"
          className="flex-1 rounded-lg border border-stone-300 px-3 py-2 text-sm focus:border-marca focus:outline-none"
        />
        <button
          disabled={pensando || !texto.trim() || restantes <= 0}
          className="rounded-lg bg-marca px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
        >
          Enviar
        </button>
      </form>
    </aside>
  );
}

// El estudiante entra desde el inicio con el código del curso; acá solo ve su curso y sus lecciones aprobadas.
export default function Estudiante() {
  const router = useRouter();
  const [alumno, setAlumno] = useState<Alumno | null>(null);
  const [curso, setCurso] = useState<Curso | null>(null);
  const [actual, setActual] = useState<string | null>(null);
  const [avisoLeccion, setAvisoLeccion] = useState<string | null>(null);

  const cargar = useCallback(async () => {
    const [a, c] = await Promise.all([api.yo(), api.cursoAlumno()]);
    setAlumno(a);
    setCurso(c);
    return { a, c };
  }, []);

  useEffect(() => {
    if (!sesiones.alumno()) {
      router.replace("/");
      return;
    }
    cargar()
      .then(({ a, c }) => {
        const lecciones = c.modulos.flatMap((m) => m.lecciones);
        const siguiente =
          lecciones.find((l) => !l.bloqueada && !a.completadas.includes(l.id)) ??
          lecciones.filter((l) => !l.bloqueada).at(-1) ??
          lecciones[0];
        setActual(siguiente?.id ?? null);
      })
      .catch((e) => {
        if (e instanceof ErrorApi && e.estado === 401) {
          sesiones.salirAlumno();
          router.replace("/");
        }
      });
  }, [cargar, router]);

  if (!alumno || !curso) return <p className="text-stone-500">Cargando…</p>;

  const lecciones = curso.modulos.flatMap((m) => m.lecciones);
  const leccion = lecciones.find((l) => l.id === actual);
  const hechas = lecciones.filter((l) => alumno.completadas.includes(l.id)).length;
  const avance = lecciones.length ? Math.round((100 * hechas) / lecciones.length) : 0;
  const indice = leccion ? lecciones.indexOf(leccion) : -1;

  const faltanEjercicios =
    Boolean(curso.desbloqueo_progresivo) && leccion ? leccion.ejercicios.some((e) => !e.aprobado) : false;

  async function marcarVista() {
    if (!leccion || !alumno) return;
    try {
      await api.completar(leccion.id);
    } catch (e) {
      setAvisoLeccion(e instanceof Error ? e.message : "No se pudo guardar.");
      return;
    }
    setAvisoLeccion(null);
    await cargar();
    const proxima = lecciones[indice + 1];
    if (proxima) setActual(proxima.id);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{curso.nombre}</h1>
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
                        onClick={() => {
                          setActual(l.id);
                          setAvisoLeccion(null);
                        }}
                        className={`flex w-full items-start gap-2 rounded-md px-2 py-1 text-left text-sm ${
                          l.id === actual ? "bg-marca-claro font-semibold text-marca" : "hover:bg-stone-50"
                        } ${l.bloqueada ? "text-stone-400" : ""}`}
                      >
                        <span className={hecha ? "text-marca" : "text-stone-300"} aria-hidden>
                          {l.bloqueada ? "🔒" : hecha ? "✓" : "○"}
                        </span>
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
              {leccion.bloqueada ? (
                <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 p-6 text-center text-stone-600">
                  <p className="text-2xl" aria-hidden>
                    🔒
                  </p>
                  <p className="mt-2 font-semibold">Esta lección se abre cuando apruebes la anterior.</p>
                  <p className="mt-1 text-sm">Aprobá sus ejercicios con 60 o más y tocá «Listo, siguiente lección».</p>
                </div>
              ) : (
                <Markdown texto={leccion.contenido} />
              )}
              {!leccion.bloqueada && leccion.ejercicios.length > 0 && (
                <div className="space-y-3">
                  <h3 className="font-bold">Practicá</h3>
                  {leccion.ejercicios.map((e) => (
                    <BloqueEjercicio
                      key={e.id}
                      ejercicio={e}
                      previa={alumno.entregas[e.id]}
                      onEntrega={() => {
                        cargar();
                      }}
                    />
                  ))}
                </div>
              )}
              {!leccion.bloqueada && (
                <div className="flex flex-wrap items-center justify-end gap-3 border-t border-stone-100 pt-4">
                  {(avisoLeccion || faltanEjercicios) && (
                    <p className="text-sm text-amber-800">
                      {avisoLeccion ?? "Para seguir, aprobá los ejercicios de esta lección con 60 o más."}
                    </p>
                  )}
                  <button
                    onClick={marcarVista}
                    disabled={faltanEjercicios}
                    className="rounded-lg bg-marca px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50"
                  >
                    {alumno.completadas.includes(leccion.id) ? "Seguir con la próxima" : "Listo, siguiente lección"}
                  </button>
                </div>
              )}
            </>
          ) : (
            <p className="text-stone-500">Tu docente todavía no publicó lecciones.</p>
          )}
        </article>

        <Tutor
          key={alumno.id}
          historial={alumno.preguntas}
          restantesAlEntrar={Math.max(0, alumno.limite_diario - alumno.preguntas_hoy)}
          onIrALeccion={(lid) => setActual(lid)}
        />
      </div>
    </div>
  );
}
