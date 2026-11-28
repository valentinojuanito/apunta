"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type Curso, type CursoResumen } from "@/lib/api";

const EJEMPLO = `Unidad 1. Qué es la IA generativa: usos y límites en el trabajo.
Unidad 2. Cómo pedirle cosas a la IA: contexto, ejemplos y formato.
Unidad 3. Casos del área: mails, resúmenes, planillas e informes.
Unidad 4. Riesgos: datos confidenciales, errores y verificación.`;

export default function Docente() {
  const router = useRouter();
  const [cursos, setCursos] = useState<CursoResumen[]>([]);
  const [form, setForm] = useState({ nombre: "", institucion: "", docente: "", programa: "" });
  const [fuente, setFuente] = useState<"pdf" | "texto">("pdf");
  const [archivo, setArchivo] = useState<File | null>(null);
  const [creando, setCreando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.cursos().then(setCursos).catch(() => setError("No se pudo conectar con Apuntá."));
  }, []);

  async function crear(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (fuente === "pdf" && !archivo) {
      setError("Elegí el PDF del programa.");
      return;
    }
    setCreando(true);
    try {
      let curso: Curso;
      if (fuente === "pdf" && archivo) {
        const datos = new FormData();
        datos.append("nombre", form.nombre);
        datos.append("institucion", form.institucion);
        datos.append("docente", form.docente || "Docente");
        datos.append("archivo", archivo);
        curso = await api.crearCursoDesdePdf(datos);
      } else {
        curso = await api.crearCurso({ ...form, docente: form.docente || "Docente" });
      }
      router.push(`/docente/curso/?id=${curso.id}${curso.aviso ? "&aviso=1" : ""}`);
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
            href={`/docente/curso/?id=${c.id}`}
            className="block rounded-xl border border-stone-200 bg-white p-5 shadow-sm hover:border-marca"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold">{c.nombre}</h2>
                <p className="text-sm text-stone-500">{c.institucion}</p>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  c.lecciones_aprobadas === c.lecciones_total ? "bg-marca-claro text-marca" : "bg-amber-100 text-amber-800"
                }`}
              >
                {c.lecciones_aprobadas === c.lecciones_total
                  ? "Publicado"
                  : `${c.lecciones_total - c.lecciones_aprobadas} lecciones por revisar`}
              </span>
            </div>
            <p className="mt-3 text-sm text-stone-600">
              {c.lecciones_total} lecciones, {c.alumnos} estudiantes. Código para estudiantes:{" "}
              <span className="font-mono font-semibold tracking-wider text-stone-900">{c.codigo}</span>
            </p>
          </Link>
        ))}
        {error && !creando && cursos.length === 0 && (
          <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>
        )}
      </section>

      <form onSubmit={crear} className="space-y-4 rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
        <div>
          <h2 className="text-xl font-bold">Crear un curso desde el programa</h2>
          <p className="mt-1 text-sm text-stone-600">
            Subí el programa de la materia en PDF o pegá el texto. La IA arma módulos, lecciones y ejercicios, y todo
            queda en borrador hasta que lo apruebes.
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

        <div className="flex rounded-lg border border-stone-300 p-1 text-sm" role="tablist">
          {(
            [
              ["pdf", "Subir el PDF"],
              ["texto", "Pegar el texto"],
            ] as const
          ).map(([id, nombre]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={fuente === id}
              onClick={() => setFuente(id)}
              className={`flex-1 rounded-md px-3 py-1.5 font-semibold ${fuente === id ? "bg-marca text-white" : "text-stone-600"}`}
            >
              {nombre}
            </button>
          ))}
        </div>

        {fuente === "pdf" ? (
          <label className="block cursor-pointer rounded-lg border-2 border-dashed border-stone-300 px-4 py-6 text-center hover:border-marca">
            <input
              type="file"
              accept="application/pdf,.pdf"
              className="sr-only"
              onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
            />
            <span className="block font-semibold">{archivo ? archivo.name : "Elegí el PDF del programa"}</span>
            <span className="mt-1 block text-xs text-stone-500">
              Hasta 10 MB. Si es un escaneo, se lee igual cuando la IA está activa.
            </span>
          </label>
        ) : (
          <>
            <textarea
              required
              minLength={10}
              rows={8}
              value={form.programa}
              onChange={campo("programa")}
              placeholder="Unidad 1. …"
              className="w-full rounded-lg border border-stone-300 px-3 py-2 font-mono text-sm focus:border-marca focus:outline-none"
            />
            <button
              type="button"
              onClick={() =>
                setForm({ nombre: "IA para el trabajo", institucion: "Empresa (demo)", docente: "", programa: EJEMPLO })
              }
              className="text-sm text-marca hover:underline"
            >
              Usar un programa de ejemplo
            </button>
          </>
        )}

        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
        <div className="flex items-center justify-end gap-3">
          {creando && <span className="text-sm text-stone-500">Puede tardar hasta 2 minutos. No cierres la página.</span>}
          <button
            type="submit"
            disabled={creando}
            className="rounded-lg bg-marca px-4 py-2 font-semibold text-white hover:opacity-90 disabled:opacity-60"
          >
            {creando ? "Armando el recorrido…" : "Armar el recorrido"}
          </button>
        </div>
      </form>
    </div>
  );
}
