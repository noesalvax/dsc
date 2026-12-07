"use client";

import { motion } from "motion/react";
import { BookOpenText, Check, Copy, ShieldAlert, Sparkles, TriangleAlert } from "lucide-react";
import { useState } from "react";
import type { Fuente, Mensaje } from "@/lib/types";
import { GUARDRAILS, fmtMs, fmtNum, fmtUsd, infoTool } from "@/lib/tools";
import { TarjetaResultado } from "./TarjetasResultado";

export function BurbujaCliente({ mensaje }: { mensaje: Mensaje }) {
  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex justify-end">
      <div className="max-w-[78%] rounded-2xl rounded-br-md bg-ink-900 px-4 py-2.5 text-[14px] leading-relaxed text-white">
        {mensaje.texto}
      </div>
    </motion.div>
  );
}

/** Separa la línea "Fuente: ..." del cuerpo para mostrarla como chips. */
function separarFuente(texto: string) {
  const i = texto.search(/\n*\s*Fuentes?:/);
  return i >= 0 ? texto.slice(0, i).trim() : texto;
}

export function BurbujaAgente({ mensaje, alAbrirFuente }: { mensaje: Mensaje; alAbrirFuente: (f: Fuente) => void }) {
  const r = mensaje.resultado;
  const cuerpo = separarFuente(mensaje.texto);
  const pasosNegocio = mensaje.pasos.filter((p) => infoTool(p.nombre).grupo === "negocio");
  const escribiendo = mensaje.enCurso && !!mensaje.texto;
  const pensando = mensaje.enCurso && !mensaje.texto;

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex gap-3">
      <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-gradient-to-br from-brand to-ink-700 text-white shadow-sm">
        <Sparkles size={15} />
      </div>
      <div className="min-w-0 flex-1 space-y-2.5">
        {r?.guardrail && <InsigniaGuardrail tipo={r.guardrail} />}

        {pasosNegocio.map((p) => (
          <TarjetaResultado key={p.id} paso={p} />
        ))}

        {(cuerpo || pensando) && (
          <div className={`rounded-2xl rounded-tl-md border bg-white px-4 py-3 text-[14px] leading-relaxed text-ink-900 shadow-[0_1px_2px_rgba(11,27,51,0.04)] ${
            r?.estado === "error" ? "border-orange-200" : "border-line"}`}>
            {pensando ? (
              <IndicadorPensando pasos={mensaje.pasos.length} />
            ) : (
              <p className={`whitespace-pre-wrap ${escribiendo ? "cursor-escritura" : ""}`}>
                {r?.estado === "error" && <TriangleAlert size={15} className="mr-1.5 inline text-warn" />}
                {cuerpo}
              </p>
            )}
          </div>
        )}

        {mensaje.fuentes.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {mensaje.fuentes.map((f) => (
              <button key={f.id} onClick={() => alAbrirFuente(f)}
                className="group flex items-center gap-1.5 rounded-full border border-line bg-white px-2.5 py-1 text-[12px] text-ink-800 transition hover:border-brand/40 hover:bg-brand-soft">
                <BookOpenText size={12} className="text-brand" />
                <span className="font-medium">{f.pais === "Perú" ? "Manual Perú" : "Manual Argentina"}</span>
                <span className="max-w-[220px] truncate text-muted">{f.seccion}</span>
                {f.pagina != null && <span className="text-muted">· p. {f.pagina}</span>}
              </button>
            ))}
          </div>
        )}

        {r && <MetricasTurno mensaje={mensaje} />}
      </div>
    </motion.div>
  );
}

function IndicadorPensando({ pasos }: { pasos: number }) {
  return (
    <div className="flex items-center gap-2 text-[13px] text-muted">
      <span className="flex gap-1">
        {[0, 1, 2].map((i) => (
          <motion.span key={i} className="h-1.5 w-1.5 rounded-full bg-brand"
            animate={{ opacity: [0.25, 1, 0.25] }} transition={{ duration: 1.1, repeat: Infinity, delay: i * 0.18 }} />
        ))}
      </span>
      {pasos > 0 ? "Consultando sistemas…" : "Analizando tu consulta…"}
    </div>
  );
}

function InsigniaGuardrail({ tipo }: { tipo: string }) {
  return (
    <div className="inline-flex items-center gap-1.5 rounded-full border border-red-200 bg-red-50 px-2.5 py-1 text-[12px] font-medium text-red-700">
      <ShieldAlert size={13} /> {GUARDRAILS[tipo] ?? tipo}
    </div>
  );
}

function MetricasTurno({ mensaje }: { mensaje: Mensaje }) {
  const r = mensaje.resultado!;
  const [copiado, setCopiado] = useState(false);
  const copiar = () => {
    navigator.clipboard.writeText(r.trace_id);
    setCopiado(true);
    setTimeout(() => setCopiado(false), 1400);
  };
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 pl-1 text-[11.5px] text-muted tabular-nums">
      <span>{fmtMs(r.latencia_ms)}</span>
      <span className="text-line">•</span>
      {r.tokens?.total == null ? (
        <span>sin llamada al modelo</span>
      ) : (
        <>
          <span>{fmtNum(r.tokens.total)} tokens</span>
          <span className="text-line">•</span>
          <span>{fmtUsd(r.costo_usd)}</span>
        </>
      )}
      <span className="text-line">•</span>
      <button onClick={copiar} className="flex items-center gap-1 font-mono transition hover:text-ink-900" title="Copiar Trace ID">
        {copiado ? <Check size={11} /> : <Copy size={11} />} trace {r.trace_id.slice(0, 8)}
      </button>
    </div>
  );
}
