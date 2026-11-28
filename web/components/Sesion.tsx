"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { sesiones } from "@/lib/api";

// Quién está usando Apuntá en este dispositivo, y cómo salir.
export function Sesion() {
  const router = useRouter();
  const ruta = usePathname();
  const [alias, setAlias] = useState<string | null>(null);
  const [docente, setDocente] = useState(false);

  useEffect(() => {
    setAlias(sesiones.alumno()?.alias ?? null);
    setDocente(Boolean(sesiones.docente()));
  }, [ruta]);

  function salir() {
    if (ruta.startsWith("/docente")) sesiones.salirDocente();
    else sesiones.salirAlumno();
    router.push("/");
    router.refresh();
  }

  const enDocente = ruta.startsWith("/docente");
  if (enDocente && docente)
    return (
      <nav className="flex items-center gap-4 text-sm text-green-100/80">
        <Link href="/docente/" className="hover:text-white">
          Mis cursos
        </Link>
        <button onClick={salir} className="hover:text-white">
          Salir
        </button>
      </nav>
    );
  if (!enDocente && alias)
    return (
      <nav className="flex items-center gap-4 text-sm text-green-100/80">
        <span>{alias}</span>
        <button onClick={salir} className="hover:text-white">
          Salir
        </button>
      </nav>
    );
  return null;
}
