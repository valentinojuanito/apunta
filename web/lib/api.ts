// Cliente de la API de Tiza. La URL se configura con NEXT_PUBLIC_API_URL.
export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

export type Ejercicio = {
  id: string;
  tipo: "opcion" | "abierta";
  enunciado: string;
  opciones: string[];
  correcta?: number | null;
  criterio?: string;
};

export type Leccion = {
  id: string;
  orden: number;
  titulo: string;
  contenido: string;
  minutos: number;
  aprobada: boolean;
  ejercicios: Ejercicio[];
};

export type Modulo = { id: string; orden: number; titulo: string; objetivo: string; lecciones: Leccion[] };

export type Curso = {
  id: string;
  nombre: string;
  institucion: string;
  docente: string;
  origen: "manual" | "ia" | "demo";
  programa: string | null;
  modulos: Modulo[];
  lecciones_total: number;
  lecciones_aprobadas: number;
  alumnos: number;
};

export type CursoResumen = Omit<Curso, "modulos" | "programa">;

export type Fuente = { leccion_id: string; titulo: string };

export type PreguntaTutor = {
  id: string;
  texto: string;
  respuesta: string;
  fuentes: Fuente[];
  en_tema: boolean;
  fecha: string;
};

export type Entrega = { respuesta: string; puntaje: number; devolucion: string };

export type Alumno = {
  id: string;
  alias: string;
  curso_id: string;
  completadas: string[];
  entregas: Record<string, Entrega>;
  preguntas: PreguntaTutor[];
};

export type Tablero = {
  curso: { id: string; nombre: string; institucion: string; lecciones_aprobadas: number };
  alumnos: {
    id: string;
    alias: string;
    avance: number;
    lecciones: number;
    promedio: number | null;
    preguntas: number;
    ultima_actividad: string | null;
  }[];
  mas_consultadas: { titulo: string; veces: number }[];
  fuera_de_tema: { alias: string; texto: string; fecha: string }[];
  recientes: { alias: string; texto: string; fecha: string }[];
};

async function pedir<T>(ruta: string, opciones?: RequestInit): Promise<T> {
  const r = await fetch(`${API}${ruta}`, {
    ...opciones,
    headers: { "content-type": "application/json", ...(opciones?.headers ?? {}) },
    cache: "no-store",
  });
  if (!r.ok) {
    let detalle = `${r.status}`;
    try {
      const cuerpo = await r.json();
      detalle = typeof cuerpo.detail === "string" ? cuerpo.detail : JSON.stringify(cuerpo.detail);
    } catch {
      // sin cuerpo JSON
    }
    throw new Error(detalle);
  }
  return r.json();
}

const post = (cuerpo: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(cuerpo) });

export const api = {
  salud: () => pedir<{ ok: boolean; modo: "demo" | "real" }>("/api/salud"),
  cursos: () => pedir<CursoResumen[]>("/api/cursos"),
  curso: (id: string, vista: "docente" | "alumno") => pedir<Curso>(`/api/cursos/${id}?vista=${vista}`),
  crearCurso: (datos: { nombre: string; institucion: string; docente: string; programa: string }) =>
    pedir<Curso>("/api/cursos", post(datos)),
  aprobarTodo: (id: string) => pedir<Curso>(`/api/cursos/${id}/aprobar-todo`, { method: "POST" }),
  cambiarLeccion: (id: string, cambio: { titulo?: string; contenido?: string; aprobada?: boolean }) =>
    pedir<Leccion>(`/api/lecciones/${id}`, { method: "PATCH", body: JSON.stringify(cambio) }),
  alumnos: (cursoId: string) => pedir<{ id: string; alias: string }[]>(`/api/cursos/${cursoId}/alumnos`),
  alumno: (id: string) => pedir<Alumno>(`/api/alumnos/${id}`),
  completar: (leccionId: string, alumnoId: string) =>
    pedir<{ ok: boolean }>(`/api/lecciones/${leccionId}/completar`, post({ alumno_id: alumnoId })),
  responder: (ejercicioId: string, alumnoId: string, respuesta: string) =>
    pedir<Entrega>(`/api/ejercicios/${ejercicioId}/responder`, post({ alumno_id: alumnoId, respuesta })),
  preguntar: (cursoId: string, alumnoId: string, pregunta: string) =>
    pedir<PreguntaTutor>(`/api/cursos/${cursoId}/tutor`, post({ alumno_id: alumnoId, pregunta })),
  tablero: (cursoId: string) => pedir<Tablero>(`/api/cursos/${cursoId}/tablero`),
};

export function haceCuanto(iso: string | null): string {
  if (!iso) return "sin actividad";
  const horas = Math.round((Date.now() - new Date(iso).getTime()) / 36e5);
  if (horas < 1) return "hace un rato";
  if (horas < 24) return `hace ${horas} h`;
  const dias = Math.round(horas / 24);
  return dias === 1 ? "ayer" : `hace ${dias} días`;
}
