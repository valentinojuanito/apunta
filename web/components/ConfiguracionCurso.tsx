"use client";

import { useState } from "react";
import { api, type Curso } from "@/lib/api";

// Desbloqueo progresivo y tope de preguntas por día al tutor, por curso.
export function ConfiguracionCurso({ curso, onCambio }: { curso: Curso; onCambio: (c: Curso) => void }) {
  const [limite, setLimite] = useState(String(curso.limite_diario ?? 30));
  const [guardado, setGuardado] = useState<string | null>(null);

  async function cambiar(cambio: { desbloqueo_progresivo?: boolean; limite_diario?: number }) {
    const c = await api.configurarCurso(curso.id, cambio);
    onCambio(c);
    setGuardado("Guardado.");
    setTimeout(() => setGuardado(null), 1800);
  }

  const progresivo = curso.desbloqueo_progresivo ?? true;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="font-semibold">Desbloqueo progresivo</h2>
            <p className="mt-1 text-sm text-stone-600">
              Cada lección se abre cuando el estudiante aprueba la anterior (todos sus ejercicios con 60 o más), y cada
              ejercicio cuando aprueba el anterior. Apagado, puede ir a cualquier lección aprobada.
            </p>
          </div>
          <button
            role="switch"
            aria-checked={progresivo}
            onClick={() => cambiar({ desbloqueo_progresivo: !progresivo })}
            className={`relative h-7 w-12 shrink-0 rounded-full transition ${progresivo ? "bg-marca" : "bg-stone-300"}`}
          >
            <span className="sr-only">Desbloqueo progresivo</span>
            <span
              className={`absolute top-1 h-5 w-5 rounded-full bg-white shadow transition-all ${progresivo ? "left-6" : "left-1"}`}
            />
          </button>
        </div>
      </div>
      <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold">Preguntas por día al tutor</h2>
        <p className="mt-1 text-sm text-stone-600">
          Tope por estudiante. Al llegar, el tutor le avisa que siga mañana y que anote la duda para la clase.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const n = Number(limite);
            if (n >= 1 && n <= 500) cambiar({ limite_diario: n });
          }}
          className="mt-3 flex items-center gap-2"
        >
          <input
            type="number"
            min={1}
            max={500}
            value={limite}
            onChange={(e) => setLimite(e.target.value)}
            className="w-24 rounded-lg border border-stone-300 px-3 py-1.5 focus:border-marca focus:outline-none"
          />
          <button className="rounded-lg bg-marca px-3 py-1.5 text-sm font-semibold text-white">Guardar</button>
          {guardado && <span className="text-sm text-marca">{guardado}</span>}
        </form>
      </div>
    </div>
  );
}
