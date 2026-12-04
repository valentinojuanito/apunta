"use client";

import { useState } from "react";
import { api, type Curso, type MaterialInfo, type Modulo } from "@/lib/api";

const ETIQUETA: Record<MaterialInfo["tipo"], string> = {
  pdf: "PDF",
  pptx: "PowerPoint",
  docx: "Word",
  txt: "Texto",
  texto: "Texto pegado",
};

// Material de una unidad: el docente sube PDF, PowerPoint, Word o texto. El tutor lo usa y sirve para armar actividades.
export function MaterialUnidad({ curso, modulo, onCambio }: { curso: Curso; modulo: Modulo; onCambio: () => void }) {
  const [subiendo, setSubiendo] = useState(false);
  const [pegar, setPegar] = useState(false);
  const [texto, setTexto] = useState("");
  const [generando, setGenerando] = useState(false);
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);
  const materiales = modulo.materiales ?? [];

  async function subir(archivos: FileList | null) {
    if (!archivos?.length) return;
    setSubiendo(true);
    setMensaje(null);
    const errores: string[] = [];
    for (const archivo of Array.from(archivos)) {
      const datos = new FormData();
      datos.append("modulo_id", modulo.id);
      datos.append("archivo", archivo);
      try {
        await api.subirMaterial(curso.id, datos);
      } catch (e) {
        errores.push(e instanceof Error ? e.message : `No se pudo subir ${archivo.name}.`);
      }
    }
    setSubiendo(false);
    if (errores.length) setMensaje({ tipo: "error", texto: errores.join(" ") });
    onCambio();
  }

  async function guardarTexto() {
    const datos = new FormData();
    datos.append("modulo_id", modulo.id);
    datos.append("texto", texto);
    datos.append("titulo", `Apunte de ${modulo.titulo}`.slice(0, 200));
    try {
      await api.subirMaterial(curso.id, datos);
      setTexto("");
      setPegar(false);
      onCambio();
    } catch (e) {
      setMensaje({ tipo: "error", texto: e instanceof Error ? e.message : "No se pudo guardar el texto." });
    }
  }

  async function generarActividades() {
    setGenerando(true);
    setMensaje(null);
    try {
      const r = await api.crearActividades(modulo.id);
      setMensaje({
        tipo: "ok",
        texto:
          r.origen_actividades === "ia"
            ? "Listo: las actividades quedaron en borrador al final de la unidad. Revisalas y aprobalas."
            : (r.motivo_actividades ? `La IA no respondió (${r.motivo_actividades}). ` : "") +
              "Quedó un borrador sin IA con oraciones del material. Revisalo y editalo antes de aprobarlo.",
      });
      onCambio();
    } catch (e) {
      setMensaje({ tipo: "error", texto: e instanceof Error ? e.message : "No se pudieron generar las actividades." });
    } finally {
      setGenerando(false);
    }
  }

  return (
    <div className="mt-3 rounded-xl border border-dashed border-stone-300 bg-stone-50/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold">Material de la unidad</h3>
          <p className="text-xs text-stone-500">
            PDF, PowerPoint, Word o texto. El tutor lo usa para responder y sirve para armar actividades.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="cursor-pointer rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-sm font-semibold hover:bg-stone-50">
            {subiendo ? "Subiendo…" : "Subir archivos"}
            <input
              type="file"
              multiple
              accept=".pdf,.pptx,.docx,.txt,application/pdf"
              className="sr-only"
              disabled={subiendo}
              onChange={(e) => {
                subir(e.target.files);
                e.target.value = "";
              }}
            />
          </label>
          <button
            onClick={() => setPegar(!pegar)}
            className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-sm font-semibold hover:bg-stone-50"
          >
            Pegar texto
          </button>
        </div>
      </div>

      {pegar && (
        <div className="mt-3 space-y-2">
          <textarea
            rows={5}
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            placeholder="Pegá acá un apunte, una guía o la transcripción de una clase."
            className="w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm focus:border-marca focus:outline-none"
          />
          <button
            onClick={guardarTexto}
            disabled={texto.trim().length < 20}
            className="rounded-lg bg-marca px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-50"
          >
            Guardar texto
          </button>
        </div>
      )}

      {materiales.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {materiales.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-3 rounded-lg bg-white px-3 py-2 text-sm">
              <span className="min-w-0 truncate">
                <span className="mr-2 rounded bg-stone-100 px-1.5 py-0.5 text-xs font-semibold text-stone-600">
                  {ETIQUETA[m.tipo]}
                </span>
                {m.nombre}
                <span className="ml-2 text-xs text-stone-400">{Math.round(m.caracteres / 1000)} mil caracteres</span>
              </span>
              <button
                onClick={async () => {
                  await api.borrarMaterial(m.id);
                  onCambio();
                }}
                className="shrink-0 text-xs text-stone-500 hover:text-red-700"
              >
                Quitar
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          onClick={generarActividades}
          disabled={generando}
          className="rounded-lg bg-pizarra px-3 py-1.5 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
        >
          {generando ? "Armando actividades…" : "Generar actividades de la unidad"}
        </button>
        <span className="text-xs text-stone-500">
          {materiales.length ? "Con el material subido" : "Con las lecciones de la unidad"}
          {curso.costo_actividades_usd !== undefined &&
            `. Con IA, hasta USD ${curso.costo_actividades_usd.toFixed(2).replace(".", ",")} por unidad`}
          . Quedan en borrador y se desbloquean de a una.
        </span>
      </div>
      {mensaje && (
        <p
          className={`mt-3 rounded-lg px-3 py-2 text-sm ${
            mensaje.tipo === "ok" ? "bg-marca-claro text-marca" : "bg-red-50 text-red-700"
          }`}
        >
          {mensaje.texto}
        </p>
      )}
    </div>
  );
}
