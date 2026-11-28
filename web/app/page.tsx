"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type CursoResumen } from "@/lib/api";

type CursoConAlumnos = CursoResumen & { lista: { id: string; alias: string }[] };

export default function Inicio() {
  const [modo, setModo] = useState<"demo" | "real" | null>(null);
  const [cursos, setCursos] = useState<CursoConAlumnos[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [salud, lista] = await Promise.all([api.salud(), api.cursos()]);
        setModo(salud.modo);
        const conAlumnos = await Promise.all(lista.map(async (c) => ({ ...c, lista: await api.alumnos(c.id) })));
        setCursos(conAlumnos);
      } catch {
        setError("No se pudo conectar con la API. ¿Está corriendo en el puerto 8001?");
      }
    })();
  }, []);

  return (
    <div className="space-y-8">
      <section className="rounded-2xl bg-pizarra px-8 py-10 text-white">
        <h1 className="text-3xl font-extrabold tracking-tight">Cada materia, con su recorrido y su tutor.</h1>
        <p className="mt-3 max-w-2xl text-green-50/80">
          El docente carga el programa y Tiza arma lecciones y ejercicios. El docente revisa y aprueba todo. Los
          estudiantes avanzan a su ritmo y consultan a un tutor con IA que responde solo con el material aprobado.
        </p>
        {modo === "demo" && (
          <p className="mt-4 inline-block rounded-full bg-amber-300/90 px-3 py-1 text-xs font-semibold text-amber-950">
            Modo demo: sin clave de Claude, el tutor muestra el fragmento más relevante del material.
          </p>
        )}
      </section>

      {error && <p className="rounded-lg bg-red-50 p-4 text-red-700">{error}</p>}

      <section className="grid gap-6 md:grid-cols-2">
        <Link
          href="/docente"
          className="group rounded-xl border border-stone-200 bg-white p-6 shadow-sm transition hover:border-marca"
        >
          <p className="text-sm font-semibold uppercase tracking-wide text-marca">Docente</p>
          <h2 className="mt-1 text-xl font-bold">Armar y revisar el recorrido</h2>
          <p className="mt-2 text-sm text-stone-600">
            Cargá el programa, revisá lo que propone la IA, aprobalo y seguí el avance del curso.
          </p>
          <span className="mt-4 inline-block text-sm font-semibold text-marca group-hover:underline">Entrar →</span>
        </Link>

        <div className="rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
          <p className="text-sm font-semibold uppercase tracking-wide text-marca">Estudiantes</p>
          <h2 className="mt-1 text-xl font-bold">Entrar como estudiante</h2>
          <p className="mt-2 text-sm text-stone-600">
            En la demo, elegí un estudiante. Solo se guarda un alias: sin nombre completo, foto ni email.
          </p>
          <div className="mt-4 space-y-4">
            {cursos.map((c) => (
              <div key={c.id}>
                <p className="text-sm font-semibold">
                  {c.nombre} <span className="font-normal text-stone-500">· {c.institucion}</span>
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {c.lista.map((a) => (
                    <Link
                      key={a.id}
                      href={`/estudiante/${a.id}`}
                      className="rounded-full border border-stone-300 px-3 py-1 text-sm hover:border-marca hover:text-marca"
                    >
                      {a.alias}
                    </Link>
                  ))}
                  {c.lista.length === 0 && <span className="text-sm text-stone-500">Sin estudiantes todavía.</span>}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
