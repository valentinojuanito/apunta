"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Markdown } from "@/components/Markdown";
import { ConfiguracionCurso } from "@/components/ConfiguracionCurso";
import { MaterialUnidad } from "@/components/MaterialUnidad";
import { ResumenSemana } from "@/components/ResumenSemana";
import { api, haceCuanto, linkParaEstudiantes, type Curso, type Leccion, type Tablero } from "@/lib/api";

function TarjetaLeccion({ leccion, onCambio }: { leccion: Leccion; onCambio: () => void }) {
  const [abierta, setAbierta] = useState(false);
  const [editando, setEditando] = useState(false);
  const [titulo, setTitulo] = useState(leccion.titulo);
  const [contenido, setContenido] = useState(leccion.contenido);
  const [guardando, setGuardando] = useState(false);

  async function guardar(cambio: { titulo?: string; contenido?: string; aprobada?: boolean }) {
    setGuardando(true);
    try {
      await api.cambiarLeccion(leccion.id, cambio);
      setEditando(false);
      onCambio();
    } finally {
      setGuardando(false);
    }
  }

  return (
    <li className="rounded-lg border border-stone-200 bg-white">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <button onClick={() => setAbierta(!abierta)} className="text-left">
          <span className="font-semibold">{leccion.titulo}</span>
          <span className="ml-2 text-xs text-stone-500">
            {leccion.minutos} min · {leccion.ejercicios.length} ejercicio{leccion.ejercicios.length === 1 ? "" : "s"}
          </span>
        </button>
        <div className="flex items-center gap-2">
          <span
            className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
              leccion.aprobada ? "bg-marca-claro text-marca" : "bg-amber-100 text-amber-800"
            }`}
          >
            {leccion.aprobada ? "Aprobada" : "Borrador"}
          </span>
          <button
            disabled={guardando}
            onClick={() => guardar({ aprobada: !leccion.aprobada })}
            className="rounded-md border border-stone-300 px-2.5 py-1 text-xs font-semibold hover:bg-stone-50"
          >
            {leccion.aprobada ? "Quitar aprobación" : "Aprobar"}
          </button>
          <button
            onClick={() => {
              setAbierta(true);
              setEditando(!editando);
            }}
            className="rounded-md border border-stone-300 px-2.5 py-1 text-xs font-semibold hover:bg-stone-50"
          >
            {editando ? "Cancelar" : "Editar"}
          </button>
        </div>
      </div>
      {abierta && (
        <div className="space-y-4 border-t border-stone-100 px-4 py-4">
          {editando ? (
            <div className="space-y-2">
              <input
                value={titulo}
                onChange={(e) => setTitulo(e.target.value)}
                className="w-full rounded-lg border border-stone-300 px-3 py-2 font-semibold"
              />
              <textarea
                value={contenido}
                onChange={(e) => setContenido(e.target.value)}
                rows={12}
                className="w-full rounded-lg border border-stone-300 px-3 py-2 font-mono text-sm"
              />
              <button
                disabled={guardando}
                onClick={() => guardar({ titulo, contenido })}
                className="rounded-lg bg-marca px-3 py-1.5 text-sm font-semibold text-white"
              >
                Guardar cambios
              </button>
            </div>
          ) : (
            <Markdown texto={leccion.contenido} />
          )}
          {leccion.ejercicios.length > 0 && (
            <div className="space-y-2 rounded-lg bg-stone-50 p-3 text-sm">
              <p className="font-semibold">Ejercicios</p>
              {leccion.ejercicios.map((e) => (
                <div key={e.id}>
                  <p>{e.enunciado}</p>
                  {e.tipo === "opcion" ? (
                    <ul className="ml-5 list-disc text-stone-600">
                      {e.opciones.map((o, i) => (
                        <li key={i} className={i === e.correcta ? "font-semibold text-marca" : ""}>
                          {o} {i === e.correcta && "✓"}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-stone-600">
                      <span className="font-semibold">Criterio de corrección:</span> {e.criterio}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </li>
  );
}

function VistaTablero({ t }: { t: Tablero }) {
  const preguntas = t.alumnos.reduce((n, a) => n + a.preguntas, 0);
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-4">
        {[
          ["Estudiantes", t.alumnos.length],
          ["Lecciones publicadas", t.curso.lecciones_aprobadas],
          ["Preguntas al tutor", preguntas],
          ["Fuera del material", t.fuera_de_tema.length],
        ].map(([nombre, valor]) => (
          <div key={nombre} className="rounded-xl border border-stone-200 bg-white p-4 shadow-sm">
            <p className="text-xs uppercase tracking-wide text-stone-500">{nombre}</p>
            <p className="mt-1 text-2xl font-bold">{valor}</p>
          </div>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold">Avance por estudiante</h2>
        <table className="mt-3 w-full text-left text-sm">
          <thead className="text-xs uppercase text-stone-500">
            <tr>
              <th className="py-2 pr-4">Estudiante</th>
              <th className="py-2 pr-4">Avance</th>
              <th className="py-2 pr-4">Ejercicios</th>
              <th className="py-2 pr-4">Preguntas</th>
              <th className="py-2">Última actividad</th>
            </tr>
          </thead>
          <tbody>
            {t.alumnos.map((a) => (
              <tr key={a.id} className="border-t border-stone-100">
                <td className="py-2 pr-4 font-medium">{a.alias}</td>
                <td className="py-2 pr-4">
                  <div className="flex items-center gap-2">
                    <div className="h-2 w-32 rounded-full bg-stone-100">
                      <div className="h-full rounded-full bg-marca" style={{ width: `${a.avance}%` }} />
                    </div>
                    <span className="text-xs text-stone-600">
                      {a.avance}% ({a.lecciones})
                    </span>
                  </div>
                </td>
                <td className="py-2 pr-4">{a.promedio === null ? "–" : `${a.promedio} / 100`}</td>
                <td className="py-2 pr-4">{a.preguntas}</td>
                <td className="py-2 text-stone-500">{haceCuanto(a.ultima_actividad)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="font-semibold">Lecciones más consultadas al tutor</h2>
          <p className="text-xs text-stone-500">Pistas de qué temas conviene reforzar en clase.</p>
          <ol className="mt-3 space-y-1.5 text-sm">
            {t.mas_consultadas.map((m) => (
              <li key={m.titulo} className="flex justify-between gap-3">
                <span>{m.titulo}</span>
                <span className="text-stone-500">{m.veces}</span>
              </li>
            ))}
          </ol>
        </div>
        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="font-semibold">Preguntas recientes</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {t.recientes.slice(0, 5).map((p, i) => (
              <li key={i}>
                «{p.texto}» <span className="text-xs text-stone-500">· {p.alias}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 shadow-sm">
          <h2 className="font-semibold text-amber-900">Fuera del material</h2>
          <p className="text-xs text-amber-800">El tutor no las respondió: no están en lo que aprobaste.</p>
          <ul className="mt-3 space-y-2 text-sm text-amber-950">
            {t.fuera_de_tema.map((p, i) => (
              <li key={i}>
                «{p.texto}» <span className="text-xs">· {p.alias}</span>
              </li>
            ))}
            {t.fuera_de_tema.length === 0 && <li>Ninguna.</li>}
          </ul>
        </div>
      </div>
    </div>
  );
}

function CodigoDelCurso({ codigo }: { codigo: string }) {
  const [copiado, setCopiado] = useState<string | null>(null);
  const link = linkParaEstudiantes(codigo);
  async function copiar(texto: string, cual: string) {
    await navigator.clipboard.writeText(texto);
    setCopiado(cual);
    setTimeout(() => setCopiado(null), 2000);
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-stone-200 bg-white px-5 py-4 shadow-sm">
      <div>
        <p className="text-sm text-stone-600">Código para tus estudiantes</p>
        <p className="font-mono text-2xl font-bold tracking-[0.2em]">{codigo}</p>
        <p className="mt-1 text-xs text-stone-500">
          Cada estudiante entra con el código, un alias y un PIN propio. No se piden datos personales.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => copiar(codigo, "codigo")}
          className="rounded-lg border border-stone-300 px-3 py-1.5 text-sm font-semibold hover:bg-stone-50"
        >
          {copiado === "codigo" ? "¡Copiado!" : "Copiar código"}
        </button>
        <button
          onClick={() => copiar(link, "link")}
          className="rounded-lg bg-marca px-3 py-1.5 text-sm font-semibold text-white hover:opacity-90"
        >
          {copiado === "link" ? "¡Link copiado!" : "Copiar link para estudiantes"}
        </button>
      </div>
    </div>
  );
}

// La página se exporta estática: el id del curso viaja en la URL (?id=...).
export default function Pagina() {
  return (
    <Suspense fallback={<p className="text-stone-500">Cargando…</p>}>
      <CursoDocente />
    </Suspense>
  );
}

function CursoDocente() {
  const parametros = useSearchParams();
  const id = parametros.get("id") ?? "";
  const [curso, setCurso] = useState<Curso | null>(null);
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [pestana, setPestana] = useState<"recorrido" | "tablero" | "configuracion">("recorrido");
  const [error, setError] = useState<string | null>(null);

  const cargar = useCallback(async () => {
    try {
      const [c, t] = await Promise.all([api.curso(id), api.tablero(id)]);
      setCurso(c);
      setTablero(t);
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo cargar el curso.");
    }
  }, [id]);

  useEffect(() => {
    cargar();
  }, [cargar]);

  if (error) return <p className="rounded-lg bg-red-50 p-4 text-red-700">{error}</p>;
  if (!curso || !tablero) return <p className="text-stone-500">Cargando…</p>;
  const pendientes = curso.lecciones_total - curso.lecciones_aprobadas;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link href="/docente/" className="text-sm text-marca hover:underline">
            ← Mis cursos
          </Link>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">{curso.nombre}</h1>
          <p className="text-sm text-stone-600">
            {curso.institucion} · {curso.lecciones_aprobadas} de {curso.lecciones_total} lecciones aprobadas
            {curso.origen === "demo" && pendientes > 0 && " · borrador armado sin IA (modo demo)"}
          </p>
        </div>
        <div className="flex rounded-lg border border-stone-300 bg-white p-1 text-sm">
          {(["recorrido", "tablero", "configuracion"] as const).map((p) => (
            <button
              key={p}
              onClick={() => setPestana(p)}
              className={`rounded-md px-3 py-1.5 font-semibold ${
                pestana === p ? "bg-marca text-white" : "text-stone-600"
              }`}
            >
              {p === "recorrido" ? "Recorrido" : p === "tablero" ? "Tablero" : "Configuración"}
            </button>
          ))}
        </div>
      </div>

      {parametros.get("aviso") && curso.lecciones_aprobadas === 0 && (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-900">
          La IA no pudo armar el recorrido completo, así que quedó un borrador simple con las unidades del programa.
          Podés editar cada lección o crear el curso de nuevo.
        </p>
      )}

      {curso.falla_ia && (
        <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-900">
          <strong>
            Hoy a las {curso.falla_ia.hora} la IA no respondió ({curso.falla_ia.donde}): {curso.falla_ia.motivo}.
          </strong>{" "}
          Los estudiantes vieron un aviso para volver a intentar y no se guardó ninguna respuesta inventada.
          {["clave inválida", "sin saldo", "límite de uso"].includes(curso.falla_ia.motivo)
            ? " Revisá la cuenta de Claude en platform.claude.com."
            : " Suele ser pasajero."}
        </p>
      )}

      {curso.codigo && <CodigoDelCurso codigo={curso.codigo} />}

      {pestana === "configuracion" ? (
        <ConfiguracionCurso curso={curso} onCambio={setCurso} />
      ) : pestana === "tablero" ? (
        <div className="space-y-6">
          <ResumenSemana cursoId={curso.id} />
          <VistaTablero t={tablero} />
        </div>
      ) : (
        <div className="space-y-6">
          {pendientes > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-5 py-4">
              <p className="text-sm text-amber-900">
                <strong>{pendientes} lecciones en borrador.</strong> Los estudiantes solo ven lo que aprobás.
              </p>
              <button
                onClick={async () => {
                  setCurso(await api.aprobarTodo(curso.id));
                  setTablero(await api.tablero(curso.id));
                }}
                className="rounded-lg bg-marca px-3 py-1.5 text-sm font-semibold text-white"
              >
                Aprobar todo
              </button>
            </div>
          )}
          {curso.modulos.map((m) => (
            <section key={m.id}>
              <h2 className="text-lg font-bold">
                {m.orden}. {m.titulo}
              </h2>
              <p className="text-sm text-stone-600">{m.objetivo}</p>
              <ul className="mt-3 space-y-2">
                {m.lecciones.map((l) => (
                  <TarjetaLeccion key={l.id} leccion={l} onCambio={cargar} />
                ))}
              </ul>
              <MaterialUnidad curso={curso} modulo={m} onCambio={cargar} />
            </section>
          ))}
          {curso.programa && (
            <details className="rounded-xl border border-stone-200 bg-white p-5">
              <summary className="cursor-pointer font-semibold">Programa de la materia</summary>
              <pre className="mt-3 whitespace-pre-wrap font-sans text-sm text-stone-700">{curso.programa}</pre>
            </details>
          )}
        </div>
      )}
    </div>
  );
}
