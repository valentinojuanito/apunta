"use client";

import { useEffect, useState } from "react";
import { api, ErrorApi, sesiones } from "@/lib/api";

// El panel docente pide el PIN. Un estudiante que llega a /docente no pasa de acá, y la API tampoco lo deja.
export function AccesoDocente({ children }: { children: React.ReactNode }) {
  const [estado, setEstado] = useState<"cargando" | "pedir" | "ok" | "sin_api">("cargando");
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const salud = await api.salud();
        if (!salud.pide_pin) return setEstado("ok");
        if (!sesiones.docente()) return setEstado("pedir");
        await api.accesoDocente();
        setEstado("ok");
      } catch (e) {
        if (e instanceof ErrorApi && e.estado === 401) {
          sesiones.salirDocente();
          setEstado("pedir");
        } else {
          setEstado("sin_api");
        }
      }
    })();
  }, []);

  async function entrar(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const r = await api.entrarDocente(pin);
      sesiones.guardarDocente(r.token);
      setEstado("ok");
    } catch (err) {
      setError(err instanceof ErrorApi ? err.message : "No se pudo entrar.");
    }
  }

  if (estado === "ok") return <>{children}</>;
  if (estado === "cargando") return <p className="text-stone-500">Cargando…</p>;
  if (estado === "sin_api")
    return <p className="rounded-lg bg-red-50 p-4 text-red-700">No se pudo conectar con Apuntá. Probá de nuevo en un minuto.</p>;
  return (
    <form onSubmit={entrar} className="mx-auto mt-12 max-w-sm space-y-4 rounded-xl border border-stone-200 bg-white p-6 shadow-sm">
      <h1 className="text-xl font-bold">Panel docente</h1>
      <p className="text-sm text-stone-600">Esta parte es solo para docentes. Si sos estudiante, entrá desde el inicio con el código de tu curso.</p>
      <input
        type="password"
        autoFocus
        value={pin}
        onChange={(e) => setPin(e.target.value)}
        placeholder="PIN del docente"
        className="w-full rounded-lg border border-stone-300 px-3 py-2 focus:border-marca focus:outline-none"
      />
      {error && <p className="text-sm text-red-600">{error}</p>}
      <button className="w-full rounded-lg bg-pizarra px-4 py-2 font-semibold text-white">Entrar</button>
    </form>
  );
}
