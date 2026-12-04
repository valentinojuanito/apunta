// Cliente de la API de Apuntá. La URL se configura con NEXT_PUBLIC_API_URL.
export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";
// Código del curso de ejemplo, para mostrarlo en la portada de la demo. Vacío en el piloto real.
export const CODIGO_DEMO = process.env.NEXT_PUBLIC_CODIGO_DEMO ?? "";

export type Ejercicio = {
  id: string;
  tipo: "opcion" | "abierta";
  enunciado: string;
  opciones: string[];
  correcta?: number | null;
  criterio?: string;
  // Vista del estudiante con desbloqueo progresivo
  bloqueado?: boolean;
  aprobado?: boolean;
};

export type Leccion = {
  id: string;
  orden: number;
  titulo: string;
  contenido: string;
  minutos: number;
  aprobada: boolean;
  ejercicios: Ejercicio[];
  // Vista del estudiante con desbloqueo progresivo
  bloqueada?: boolean;
  aprobada_por_mi?: boolean;
};

export type MaterialInfo = {
  id: string;
  modulo_id: string | null;
  nombre: string;
  tipo: "pdf" | "pptx" | "docx" | "txt" | "texto";
  caracteres: number;
  vista_previa: string;
  creado: string;
};

export type Modulo = {
  id: string;
  orden: number;
  titulo: string;
  objetivo: string;
  lecciones: Leccion[];
  materiales?: MaterialInfo[];
};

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
  codigo?: string;
  aviso?: string | null;
  desbloqueo_progresivo?: boolean;
  limite_diario?: number;
  costo_actividades_usd?: number;
  materiales_generales?: MaterialInfo[];
  // Última falla de la IA de hoy (tutor, corrección o resumen). Vive en memoria de la API.
  falla_ia?: { hora: string; motivo: string; donde: string } | null;
};

export type Duda = { tema: string; que_preguntan: string; como_reforzar: string; ejemplos: string[]; preguntas: number };

export type CursoResumen = Omit<Curso, "modulos" | "programa">;

export type Fuente = { leccion_id: string; titulo: string };

export type PreguntaTutor = {
  id: string;
  texto: string;
  respuesta: string;
  fuentes: Fuente[];
  en_tema: boolean;
  fecha: string;
  modo?: "pista" | "explicacion";
  // Si la pregunta era sobre un ejercicio o una evaluación: ahí el tutor guía y no da el resultado.
  ejercicio?: boolean;
  restantes?: number;
};

export type Entrega = { respuesta: string; puntaje: number; devolucion: string };

export type Alumno = {
  id: string;
  alias: string;
  curso_id: string;
  preguntas_hoy: number;
  limite_diario: number;
  completadas: string[];
  entregas: Record<string, Entrega>;
  preguntas: PreguntaTutor[];
};

export type Tablero = {
  curso: { id: string; nombre: string; institucion: string; lecciones_aprobadas: number; codigo: string };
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

export type Salud = { ok: boolean; modo: "demo" | "real"; pide_pin: boolean };

// ---------- Sesiones (docente y estudiante, separadas) ----------

export type SesionAlumno = { token: string; alias: string; curso: string; curso_id: string };

const CLAVE_DOCENTE = "apunta_docente";
const CLAVE_ALUMNO = "apunta_alumno";

function leer(clave: string): string | null {
  try {
    return localStorage.getItem(clave);
  } catch {
    return null;
  }
}

function escribir(clave: string, valor: string | null) {
  try {
    if (valor === null) localStorage.removeItem(clave);
    else localStorage.setItem(clave, valor);
  } catch {
    // sin almacenamiento: se vuelve a pedir el acceso
  }
}

export const sesiones = {
  docente: () => leer(CLAVE_DOCENTE),
  alumno: (): SesionAlumno | null => {
    try {
      return JSON.parse(leer(CLAVE_ALUMNO) ?? "null");
    } catch {
      return null;
    }
  },
  guardarDocente: (token: string) => escribir(CLAVE_DOCENTE, token),
  guardarAlumno: (s: SesionAlumno) => escribir(CLAVE_ALUMNO, JSON.stringify(s)),
  salirDocente: () => escribir(CLAVE_DOCENTE, null),
  salirAlumno: () => escribir(CLAVE_ALUMNO, null),
};

// ---------- Pedidos ----------

export class ErrorApi extends Error {
  constructor(
    public estado: number,
    mensaje: string,
  ) {
    super(mensaje);
  }
}

type Rol = "docente" | "alumno" | null;

async function pedir<T>(ruta: string, rol: Rol, opciones?: RequestInit): Promise<T> {
  const token = rol === "docente" ? sesiones.docente() : rol === "alumno" ? sesiones.alumno()?.token : null;
  const esFormulario = opciones?.body instanceof FormData;
  const r = await fetch(`${API}${ruta}`, {
    ...opciones,
    headers: {
      ...(esFormulario ? {} : { "content-type": "application/json" }),
      ...(token ? { authorization: `Bearer ${token}` } : {}),
      ...(opciones?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!r.ok) {
    let detalle = `Error ${r.status}`;
    try {
      const cuerpo = await r.json();
      detalle =
        typeof cuerpo.detail === "string"
          ? cuerpo.detail
          : Array.isArray(cuerpo.detail)
            ? "Revisá los datos: falta algo o tiene un formato que no va."
            : detalle;
    } catch {
      // sin cuerpo JSON
    }
    throw new ErrorApi(r.status, detalle);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}

const post = (cuerpo?: unknown): RequestInit => ({ method: "POST", body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });

export const api = {
  salud: () => pedir<Salud>("/api/salud", null),

  // Docente
  entrarDocente: (pin: string) => pedir<{ token: string }>("/api/docente/entrar", null, post({ pin })),
  accesoDocente: () => pedir<{ ok: boolean }>("/api/docente/acceso", "docente"),
  cursos: () => pedir<CursoResumen[]>("/api/cursos", "docente"),
  curso: (id: string) => pedir<Curso>(`/api/cursos/${id}`, "docente"),
  crearCurso: (datos: { nombre: string; institucion: string; docente: string; programa: string }) =>
    pedir<Curso>("/api/cursos", "docente", post(datos)),
  crearCursoDesdePdf: (formulario: FormData) =>
    pedir<Curso>("/api/cursos/pdf", "docente", { method: "POST", body: formulario }),
  aprobarTodo: (id: string) => pedir<Curso>(`/api/cursos/${id}/aprobar-todo`, "docente", post()),
  cambiarLeccion: (id: string, cambio: { titulo?: string; contenido?: string; aprobada?: boolean }) =>
    pedir<Leccion>(`/api/lecciones/${id}`, "docente", { method: "PATCH", body: JSON.stringify(cambio) }),
  tablero: (cursoId: string) => pedir<Tablero>(`/api/cursos/${cursoId}/tablero`, "docente"),
  configurarCurso: (id: string, cambio: { desbloqueo_progresivo?: boolean; limite_diario?: number }) =>
    pedir<Curso>(`/api/cursos/${id}`, "docente", { method: "PATCH", body: JSON.stringify(cambio) }),
  subirMaterial: (cursoId: string, formulario: FormData) =>
    pedir<MaterialInfo>(`/api/cursos/${cursoId}/materiales`, "docente", { method: "POST", body: formulario }),
  borrarMaterial: (id: string) => pedir<void>(`/api/materiales/${id}`, "docente", { method: "DELETE" }),
  crearActividades: (moduloId: string) =>
    pedir<Curso & { origen_actividades: "ia" | "demo"; motivo_actividades: string | null }>(
      `/api/modulos/${moduloId}/actividades`,
      "docente",
      post(),
    ),
  dudasSemana: (cursoId: string) =>
    pedir<{ dudas: Duda[]; origen: "ia" | "demo"; preguntas: number; costo_usd: number }>(
      `/api/cursos/${cursoId}/dudas-semana`,
      "docente",
      post(),
    ),

  // Estudiante
  entrarAlumno: (codigo: string, alias: string, pin: string) =>
    pedir<{ token: string; alumno_id: string; alias: string; curso_id: string; curso: string }>(
      "/api/entrar",
      null,
      post({ codigo, alias, pin }),
    ),
  yo: () => pedir<Alumno>("/api/alumno", "alumno"),
  cursoAlumno: () => pedir<Curso>("/api/alumno/curso", "alumno"),
  completar: (leccionId: string) => pedir<{ ok: boolean }>(`/api/alumno/lecciones/${leccionId}/completar`, "alumno", post()),
  responder: (ejercicioId: string, respuesta: string) =>
    pedir<Entrega>(`/api/alumno/ejercicios/${ejercicioId}/responder`, "alumno", post({ respuesta })),
  preguntar: (pregunta: string) => pedir<PreguntaTutor>("/api/alumno/tutor", "alumno", post({ pregunta })),
};

export function haceCuanto(iso: string | null): string {
  if (!iso) return "sin actividad";
  const horas = Math.round((Date.now() - new Date(iso).getTime()) / 36e5);
  if (horas < 1) return "hace un rato";
  if (horas < 24) return `hace ${horas} h`;
  const dias = Math.round(horas / 24);
  return dias === 1 ? "ayer" : `hace ${dias} días`;
}

/** Link para que los estudiantes entren con el código ya cargado. */
export function linkParaEstudiantes(codigo: string): string {
  const base = typeof window === "undefined" ? "" : window.location.origin;
  return `${base}/?codigo=${codigo}`;
}
