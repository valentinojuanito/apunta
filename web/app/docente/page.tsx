"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type CursoResumen } from "@/lib/api";

const EJEMPLO = `Unidad 1. Qué es la IA generativa: usos y límites en el trabajo.
Unidad 2. Cómo pedirle cosas a la IA: contexto, ejemplos y formato.
Unidad 3. Casos del área: mails, resúmenes, planillas e informes.
Unidad 4. Riesgos: datos confidenciales, errores y verificación.`;

export default function Docente() {
  const router = useRouter();
  const [cursos, setCursos] = useState<CursoResumen[]>([]);
  const [form, setForm] = useState({ nombre: "", institucion: "", docente: "", programa: "" });
  const [creando, setCreando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.cursos().then(setCursos).catch(() => setError("No se pudo conectar con la API."));
  }, []);

  async function crear(e: React.FormEvent) {
    e.preventDefault();
    setCreando(true);
    setError(null);
    try {
      const curso = await api.crearCurso({ ...form, docente: form.docente || "Docente" });
      router.push(`/docente/cursos/${curso.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear el curso.");
      setCreando(false);
    }
  }

  const campo = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm({ ...form, [k]: e.target.value });

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
      <section className="space-y-4">
        <h1 className="text-2xl font-bold tracking-tight">Mis cursos</h1>
        {cursos.map((c) => (
          <Link
            key={c.id}
            href={`/docente/cursos/${c.id}`}
            className="block rounded-xl border border-stone-200 bg-white p-5 shadow-sm hover:border-marca"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold">{c.nombre}</h2>
                <p className="text-sm text-stone-500">{c.institucion}</p>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  c.lecciones_aprobadas === c.lecciones_total
                    ? "bg-marca-claro text-marca"
                    : "bg-amber-100 text-amber-800"
                }`}
              >
                {c.lecciones_aprobadas === c.lecciones_total
                  ? "Publicado"
                  : `${c.lecciones_total - c.lecciones_aprobadas} lecciones por revisar`}
              </span>
            </div>
            <p className="mt-3 text-sm text-stone-600">
              {c.lecciones_total} lecciones · {c.alumnos} estudiantes
            </p>
          </Link>
        ))}
        {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      </section>

      <form onSubmit={crear} className="space-y-4 rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
        <div>
          <h2 className="text-xl font-bold">Crear un curso desde el programa</h2>
          <p className="mt-1 text-sm text-stone-600">
            Pegá el programa de la materia. La IA arma módulos, lecciones y ejercicios, y todo queda en borrador
            hasta que lo apruebes.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <input
            required
            value={form.nombre}
            onChange={campo("nombre")}
            placeholder="Materia o curso"
            className="rounded-lg border border-stone-300 px-3 py-2 focus:border-marca focus:outline-none"
          />
          <input
            required
            value={form.institucion}
            onChange={campo("institucion")}
            placeholder="Institución o empresa"
            className="rounded-lg border border-stone-300 px-3 py-2 focus:border-marca focus:outline-none"
          />
        </div>
        <input
          value={form.docente}
          onChange={campo("docente")}
          placeholder="Docente (opcional)"
          className="w-full rounded-lg border border-stone-300 px-3 py-2 focus:border-marca focus:outline-none"
        />
        <textarea
          required
          minLength={10}
          rows={8}
          value={form.programa}
          onChange={campo("programa")}
          placeholder="Unidad 1. …"
          className="w-full rounded-lg border border-stone-300 px-3 py-2 font-mono text-sm focus:border-marca focus:outline-none"
        />
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() =>
              setForm({ nombre: "IA para el trabajo", institucion: "Empresa (demo)", docente: "", programa: EJEMPLO })
            }
            className="text-sm text-marca hover:underline"
          >
            Usar un programa de ejemplo
          </button>
          <button
            type="submit"
            disabled={creando}
            className="rounded-lg bg-marca px-4 py-2 font-semibold text-white hover:opacity-90 disabled:opacity-60"
          >
            {creando ? "Armando el recorrido… (puede tardar un minuto)" : "Armar el recorrido"}
          </button>
        </div>
      </form>
    </div>
  );
}
