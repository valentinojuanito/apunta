"use client";

import { useState } from "react";
import { api, type Duda } from "@/lib/api";

// Resumen pre-clase: las 3 dudas más frecuentes de la semana, a partir de las preguntas al tutor.
export function ResumenSemana({ cursoId }: { cursoId: string }) {
  const [estado, setEstado] = useState<"inicio" | "cargando" | "listo" | "error">("inicio");
  const [datos, setDatos] = useState<{ dudas: Duda[]; origen: "ia" | "demo"; preguntas: number } | null>(null);
  const [falla, setFalla] = useState("No se pudo armar el resumen. Probá de nuevo.");

  async function resumir() {
    setEstado("cargando");
    try {
      setDatos(await api.dudasSemana(cursoId));
      setEstado("listo");
    } catch (e) {
      // Si la IA no respondió, la API dice el motivo (sin saldo, clave inválida…).
      setFalla(e instanceof Error ? e.message : "No se pudo armar el resumen. Probá de nuevo.");
      setEstado("error");
    }
  }

  return (
    <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold">Antes de la clase</h2>
          <p className="text-sm text-stone-600">Las 3 dudas más frecuentes de los últimos 7 días, para saber qué reforzar.</p>
        </div>
        <button
          onClick={resumir}
          disabled={estado === "cargando"}
          className="rounded-lg bg-marca px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
        >
          {estado === "cargando" ? "Resumiendo…" : datos ? "Actualizar" : "Resumir las dudas de la semana"}
        </button>
      </div>
      {estado === "error" && <p className="mt-3 text-sm text-red-700">{falla}</p>}
      {datos && datos.dudas.length === 0 && (
        <p className="mt-3 text-sm text-stone-600">Esta semana nadie le preguntó al tutor todavía.</p>
      )}
      {datos && datos.dudas.length > 0 && (
        <>
          <ol className="mt-4 grid gap-3 md:grid-cols-3">
            {datos.dudas.map((d, i) => (
              <li key={d.tema} className="rounded-lg bg-stone-50 p-4">
                <p className="text-xs font-semibold text-stone-500">
                  {i + 1}. {d.preguntas} {d.preguntas === 1 ? "pregunta" : "preguntas"}
                </p>
                <h3 className="mt-1 font-semibold">{d.tema}</h3>
                <p className="mt-1 text-sm text-stone-700">{d.que_preguntan}</p>
                <p className="mt-2 text-sm">
                  <strong>Para reforzar:</strong> {d.como_reforzar}
                </p>
                {d.ejemplos.length > 0 && (
                  <ul className="mt-2 space-y-1 text-xs text-stone-500">
                    {d.ejemplos.map((e) => (
                      <li key={e}>«{e}»</li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ol>
          <p className="mt-3 text-xs text-stone-500">
            Sobre {datos.preguntas} preguntas. {datos.origen === "ia" ? "Agrupadas con IA." : "Agrupadas por lección (modo demo)."}
          </p>
        </>
      )}
    </div>
  );
}
