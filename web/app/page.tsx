"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api, CODIGO_DEMO, ErrorApi, sesiones, type SesionAlumno } from "@/lib/api";

export default function Pagina() {
  return (
    <Suspense fallback={null}>
      <Inicio />
    </Suspense>
  );
}

function Inicio() {
  const router = useRouter();
  const parametros = useSearchParams();
  const [modo, setModo] = useState<"demo" | "real" | null>(null);
  const [alumno, setAlumno] = useState<SesionAlumno | null>(null);
  const [docente, setDocente] = useState(false);
  const [form, setForm] = useState({ codigo: parametros.get("codigo") ?? "", alias: "", pin: "" });
  const [pinDocente, setPinDocente] = useState("");
  const [error, setError] = useState<{ donde: "alumno" | "docente" | "api"; texto: string } | null>(null);
  const [enviando, setEnviando] = useState<"alumno" | "docente" | null>(null);

  useEffect(() => {
    setAlumno(sesiones.alumno());
    setDocente(Boolean(sesiones.docente()));
    api
      .salud()
      .then((s) => setModo(s.modo))
      .catch(() => setError({ donde: "api", texto: "No se pudo conectar con Apuntá. Probá de nuevo en un minuto." }));
  }, []);

  async function entrarAlumno(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setEnviando("alumno");
    try {
      const r = await api.entrarAlumno(form.codigo, form.alias, form.pin);
      sesiones.guardarAlumno({ token: r.token, alias: r.alias, curso: r.curso, curso_id: r.curso_id });
      router.push("/estudiante/");
    } catch (err) {
      setError({ donde: "alumno", texto: err instanceof ErrorApi ? err.message : "No se pudo entrar." });
      setEnviando(null);
    }
  }

  async function entrarDocente(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setEnviando("docente");
    try {
      const r = await api.entrarDocente(pinDocente);
      sesiones.guardarDocente(r.token);
      router.push("/docente/");
    } catch (err) {
      setError({ donde: "docente", texto: err instanceof ErrorApi ? err.message : "No se pudo entrar." });
      setEnviando(null);
    }
  }

  const campo = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: k === "pin" ? e.target.value.replace(/\D/g, "").slice(0, 8) : e.target.value });

  return (
    <div className="space-y-6 sm:space-y-8">
      <section className="rounded-2xl bg-pizarra px-5 py-6 text-white sm:px-8 sm:py-10">
        <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">Cada materia, con su recorrido y su tutor.</h1>
        <p className="mt-3 max-w-2xl text-sm text-green-50/80 sm:text-base">
          El docente carga el programa y Apuntá arma lecciones y ejercicios. El docente revisa y aprueba todo. Los
          estudiantes avanzan a su ritmo y consultan a un tutor con IA que responde solo con el material aprobado.
        </p>
        {modo === "demo" && (
          <p className="mt-4 inline-block rounded-full bg-amber-300/90 px-3 py-1 text-xs font-semibold text-amber-950">
            Modo demo: sin clave de Claude, el tutor muestra el fragmento más relevante del material.
          </p>
        )}
      </section>

      {error?.donde === "api" && <p className="rounded-lg bg-red-50 p-4 text-red-700">{error.texto}</p>}

      <section className="grid gap-6 md:grid-cols-[1.25fr_1fr]">
        <div className="rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
          <h2 className="text-xl font-bold">Entrar a tu curso</h2>
          {alumno && !parametros.get("codigo") ? (
            <div className="mt-3 space-y-3">
              <p className="text-sm text-stone-600">
                Estás en <strong>{alumno.curso}</strong> como <strong>{alumno.alias}</strong>.
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <Link href="/estudiante/" className="rounded-lg bg-marca px-4 py-2 font-semibold text-white">
                  Seguir donde dejaste
                </Link>
                <button
                  onClick={() => {
                    sesiones.salirAlumno();
                    setAlumno(null);
                  }}
                  className="text-sm text-stone-600 hover:underline"
                >
                  No soy {alumno.alias}
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={entrarAlumno} className="mt-3 space-y-3">
              <label className="block">
                <span className="text-sm font-medium">Código del curso</span>
                <input
                  required
                  value={form.codigo}
                  onChange={campo("codigo")}
                  placeholder={CODIGO_DEMO || "Te lo da tu docente"}
                  autoCapitalize="characters"
                  className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 font-mono uppercase tracking-widest focus:border-marca focus:outline-none"
                />
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block">
                  <span className="text-sm font-medium">Tu alias</span>
                  <input
                    required
                    minLength={2}
                    maxLength={40}
                    value={form.alias}
                    onChange={campo("alias")}
                    placeholder="Por ejemplo, Sofi R."
                    className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 focus:border-marca focus:outline-none"
                  />
                </label>
                <label className="block">
                  <span className="text-sm font-medium">Un PIN de 4 números</span>
                  <input
                    required
                    inputMode="numeric"
                    pattern="\d{4,8}"
                    value={form.pin}
                    onChange={campo("pin")}
                    placeholder="Para volver a entrar"
                    className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 focus:border-marca focus:outline-none"
                  />
                </label>
              </div>
              <p className="text-xs text-stone-500">
                No pongas tu nombre completo: con un alias alcanza. Con el mismo alias y PIN entrás desde cualquier
                dispositivo.
                {CODIGO_DEMO && ` Para probar, usá el código ${CODIGO_DEMO}.`}
              </p>
              {error?.donde === "alumno" && (
                <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error.texto}</p>
              )}
              <button
                disabled={enviando !== null}
                className="w-full rounded-lg bg-marca px-4 py-2.5 font-semibold text-white hover:opacity-90 disabled:opacity-60"
              >
                {enviando === "alumno" ? "Entrando…" : "Entrar"}
              </button>
            </form>
          )}
        </div>

        <div className="rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
          <h2 className="text-xl font-bold">Panel docente</h2>
          <p className="mt-1 text-sm text-stone-600">
            Para cargar el programa, revisar y aprobar lecciones y ver el avance del curso.
          </p>
          {docente ? (
            <Link href="/docente/" className="mt-4 inline-block rounded-lg bg-pizarra px-4 py-2 font-semibold text-white">
              Ir al panel docente
            </Link>
          ) : (
            <form onSubmit={entrarDocente} className="mt-4 space-y-3">
              <input
                required
                type="password"
                value={pinDocente}
                onChange={(e) => setPinDocente(e.target.value)}
                placeholder="PIN del docente"
                className="w-full rounded-lg border border-stone-300 px-3 py-2 focus:border-marca focus:outline-none"
              />
              {error?.donde === "docente" && (
                <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error.texto}</p>
              )}
              <button
                disabled={enviando !== null}
                className="w-full rounded-lg bg-pizarra px-4 py-2.5 font-semibold text-white hover:opacity-90 disabled:opacity-60"
              >
                {enviando === "docente" ? "Entrando…" : "Entrar"}
              </button>
            </form>
          )}
        </div>
      </section>
    </div>
  );
}
