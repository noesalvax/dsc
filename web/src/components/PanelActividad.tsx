"use client";

import { AnimatePresence, motion } from "motion/react";
import { Activity, BrainCircuit, Check, ChevronRight, Copy, Cpu, Layers, Loader2, ShieldCheck, ShieldAlert, X } from "lucide-react";
import { useState } from "react";
import type { Mensaje, PasoAgente } from "@/lib/types";
import { GUARDRAILS, fmtMs, fmtNum, fmtUsd, infoTool } from "@/lib/tools";

export function PanelActividad({ mensajes }: { mensajes: Mensaje[] }) {
  const respuestas = mensajes.filter((m) => m.rol === "agente");
  const actual = respuestas.at(-1);
  const terminados = respuestas.filter((m) => m.resultado);
  const totalTokens = terminados.reduce((a, m) => a + (m.resultado?.tokens?.total ?? 0), 0);
  const totalCosto = terminados.reduce((a, m) => a + (m.resultado?.costo_usd ?? 0), 0);
  const latProm = terminados.length ? terminados.reduce((a, m) => a + m.resultado!.latencia_ms, 0) / terminados.length : null;

  return (
    <aside className="flex h-full min-h-0 flex-col bg-ink-950 text-white">
      <div className="flex items-center justify-between border-b border-white/8 px-5 py-4">
        <div className="flex items-center gap-2 text-[13px] font-medium">
          <Activity size={15} className="text-sky-300" /> Actividad del agente
        </div>
        {actual?.enCurso ? (
          <span className="flex items-center gap-1.5 text-[11.5px] text-sky-300">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-sky-400 opacity-60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-sky-400" />
            </span>
            En ejecución
          </span>
        ) : (
          <span className="text-[11.5px] text-white/40">{terminados.length} {terminados.length === 1 ? "turno" : "turnos"}</span>
        )}
      </div>

      <div className="scroll-oscuro min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5">
        {!actual ? (
          <EstadoVacio />
        ) : (
          <>
            <LineaDeTiempo mensaje={actual} />
            {actual.resultado && <Memoria mensaje={actual} />}
            {actual.traceId && <Traza traceId={actual.traceId} />}
          </>
        )}
      </div>

      <div className="grid grid-cols-3 border-t border-white/8 text-center">
        <Kpi etiqueta="Tokens sesión" valor={fmtNum(totalTokens || null)} />
        <Kpi etiqueta="Costo sesión" valor={fmtUsd(terminados.length ? totalCosto : null)} />
        <Kpi etiqueta="Latencia prom." valor={fmtMs(latProm)} />
      </div>
    </aside>
  );
}

function Kpi({ etiqueta, valor }: { etiqueta: string; valor: string }) {
  return (
    <div className="border-r border-white/8 px-2 py-3.5 last:border-r-0">
      <div className="font-mono text-[15px] font-medium tabular-nums">{valor}</div>
      <div className="mt-0.5 text-[10.5px] uppercase tracking-wider text-white/40">{etiqueta}</div>
    </div>
  );
}

function EstadoVacio() {
  return (
    <div className="mt-10 text-center text-[13px] leading-relaxed text-white/45">
      <Layers className="mx-auto mb-3 text-white/25" size={28} />
      Cada paso del agente aparecerá aquí en tiempo real:
      <br />
      guardrails, RAG, Tools, memoria y trazas.
    </div>
  );
}

function LineaDeTiempo({ mensaje }: { mensaje: Mensaje }) {
  const r = mensaje.resultado;
  const total = r?.latencia_ms ?? Math.max(1, mensaje.pasos.reduce((a, p) => a + (p.duracion_ms ?? 0), 0));
  const bloqueado = r?.guardrail === "prompt_injection_local";

  return (
    <section>
      <Titulo>Flujo del turno</Titulo>
      <ol className="relative space-y-1.5 before:absolute before:bottom-3 before:left-[15px] before:top-3 before:w-px before:bg-white/10">
        <Nodo icono={bloqueado ? <ShieldAlert size={14} /> : <ShieldCheck size={14} />}
          titulo="Guardrail de entrada" detalle={bloqueado ? "Prompt injection detectado" : "Sin patrones de ataque"}
          estado={bloqueado ? "error" : "success"} />
        {mensaje.pasos.map((p) => (
          <NodoTool key={p.id} paso={p} total={total} />
        ))}
        {!bloqueado && (
          <Nodo icono={<Cpu size={14} />} titulo="Modelo de lenguaje"
            detalle={r ? `${r.memoria.llamadas_modelo} llamadas · ${fmtNum(r.tokens?.total)} tokens` : "Generando respuesta…"}
            estado={r ? (r.estado === "error" ? "error" : "success") : "running"} />
        )}
        {r?.guardrail && r.guardrail !== "prompt_injection_local" && (
          <Nodo icono={<ShieldAlert size={14} />} titulo="Guardrail de salida" detalle={GUARDRAILS[r.guardrail] ?? r.guardrail} estado="error" />
        )}
      </ol>
      {r && (
        <div className="mt-3 flex items-center justify-between rounded-lg bg-white/[0.04] px-3 py-2 text-[12px] text-white/60">
          <span>Total del turno</span>
          <span className="font-mono text-white tabular-nums">{fmtMs(r.latencia_ms)} · {fmtUsd(r.costo_usd)}</span>
        </div>
      )}
    </section>
  );
}

function Icono({ estado, children }: { estado: PasoAgente["estado"]; children: React.ReactNode }) {
  const color = estado === "error" ? "bg-red-500/15 text-red-300 ring-red-400/30"
    : estado === "running" ? "bg-sky-500/15 text-sky-300 ring-sky-400/30"
    : "bg-emerald-500/12 text-emerald-300 ring-emerald-400/25";
  return (
    <span className={`relative z-10 grid h-[31px] w-[31px] shrink-0 place-items-center rounded-lg ring-1 ${color}`}>
      {estado === "running" ? <Loader2 size={14} className="animate-spin" /> : children}
    </span>
  );
}

function Nodo({ icono, titulo, detalle, estado }: { icono: React.ReactNode; titulo: string; detalle: string; estado: PasoAgente["estado"] }) {
  return (
    <li className="flex items-center gap-3 py-1">
      <Icono estado={estado}>{icono}</Icono>
      <div className="min-w-0">
        <div className="text-[13px] font-medium">{titulo}</div>
        <div className="truncate text-[11.5px] text-white/45">{detalle}</div>
      </div>
    </li>
  );
}

function NodoTool({ paso, total }: { paso: PasoAgente; total: number }) {
  const [abierto, setAbierto] = useState(false);
  const info = infoTool(paso.nombre);
  const Ic = info.icono;
  const pct = paso.duracion_ms != null ? Math.max(2, Math.min(100, (paso.duracion_ms / total) * 100)) : 0;
  const error = paso.estado === "error" ? String((paso.salida as { error?: string })?.error ?? "") : "";

  return (
    <li>
      <button onClick={() => setAbierto(!abierto)} className="group flex w-full items-center gap-3 rounded-lg py-1 text-left">
        <Icono estado={paso.estado}><Ic size={14} /></Icono>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[13px] font-medium">
              {info.etiqueta}
              {info.grupo === "rag" && <span className="rounded bg-sky-400/15 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wider text-sky-300">RAG</span>}
            </span>
            <span className="font-mono text-[11.5px] text-white/55 tabular-nums">{fmtMs(paso.duracion_ms)}</span>
          </div>
          <div className="mt-1 h-1 overflow-hidden rounded-full bg-white/8">
            {paso.estado === "running" ? (
              <div className="shimmer h-full w-full" />
            ) : (
              <motion.div initial={{ width: 0 }} animate={{ width: `${pct}%` }} transition={{ duration: 0.5 }}
                className={`h-full rounded-full ${paso.estado === "error" ? "bg-red-400" : info.grupo === "rag" ? "bg-sky-400" : "bg-emerald-400"}`} />
            )}
          </div>
          {error && <div className="mt-1 truncate text-[11.5px] text-red-300">{error}</div>}
        </div>
        <ChevronRight size={14} className={`shrink-0 text-white/30 transition ${abierto ? "rotate-90" : ""}`} />
      </button>
      <AnimatePresence>
        {abierto && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden pl-[43px]">
            <Json titulo="Entrada" valor={paso.argumentos} />
            {paso.salida && <Json titulo="Salida" valor={paso.salida} />}
          </motion.div>
        )}
      </AnimatePresence>
    </li>
  );
}

function Json({ titulo, valor }: { titulo: string; valor: unknown }) {
  return (
    <div className="mt-2">
      <div className="mb-1 text-[10.5px] uppercase tracking-wider text-white/40">{titulo}</div>
      <pre className="scroll-oscuro max-h-48 overflow-auto rounded-md bg-black/30 p-2.5 font-mono text-[11px] leading-relaxed text-white/75">
        {JSON.stringify(valor, null, 2)}
      </pre>
    </div>
  );
}

function Memoria({ mensaje }: { mensaje: Mensaje }) {
  const m = mensaje.resultado!.memoria;
  return (
    <section>
      <Titulo>Memoria</Titulo>
      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-lg bg-white/[0.04] px-3 py-2.5">
          <div className="font-mono text-[18px] tabular-nums">{m.mensajes_enviados}</div>
          <div className="text-[11px] text-white/45">mensajes en contexto</div>
        </div>
        <div className="rounded-lg bg-white/[0.04] px-3 py-2.5">
          <div className={`flex items-center gap-1.5 text-[13px] font-medium ${m.resumen_activo ? "text-violet-300" : "text-white/60"}`}>
            <BrainCircuit size={15} /> {m.resumen_activo ? "Resumen activo" : "Sin compactar"}
          </div>
          <div className="mt-1 text-[11px] text-white/45">compactación de turnos antiguos</div>
        </div>
      </div>
    </section>
  );
}

function Traza({ traceId }: { traceId: string }) {
  const [copiado, setCopiado] = useState<string | null>(null);
  const kql = `dependencies | where operation_Id == '${traceId}' | project timestamp, name, duration, customDimensions`;
  const copiar = (texto: string, clave: string) => {
    navigator.clipboard.writeText(texto);
    setCopiado(clave);
    setTimeout(() => setCopiado(null), 1400);
  };
  return (
    <section>
      <Titulo>Trazabilidad · Application Insights</Titulo>
      <div className="space-y-2 rounded-lg border border-white/8 p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate font-mono text-[12px] text-white/80">{traceId}</span>
          <BotonCopiar activo={copiado === "id"} onClick={() => copiar(traceId, "id")} />
        </div>
        <div className="flex items-start justify-between gap-2 border-t border-white/8 pt-2">
          <code className="line-clamp-2 font-mono text-[11px] text-white/45">{kql}</code>
          <BotonCopiar activo={copiado === "kql"} onClick={() => copiar(kql, "kql")} etiqueta="KQL" />
        </div>
      </div>
    </section>
  );
}

function BotonCopiar({ activo, onClick, etiqueta }: { activo: boolean; onClick: () => void; etiqueta?: string }) {
  return (
    <button onClick={onClick}
      className="flex shrink-0 items-center gap-1 rounded-md bg-white/[0.06] px-2 py-1 text-[11px] text-white/70 transition hover:bg-white/[0.12]">
      {activo ? <Check size={11} /> : <Copy size={11} />} {etiqueta ?? "Copiar"}
    </button>
  );
}

function Titulo({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-2.5 text-[10.5px] font-semibold uppercase tracking-[0.12em] text-white/40">{children}</h3>;
}

export function ModalFuente({ fuente, alCerrar }: { fuente: import("@/lib/types").Fuente | null; alCerrar: () => void }) {
  return (
    <AnimatePresence>
      {fuente && (
        <motion.div className="fixed inset-0 z-50 grid place-items-center bg-ink-950/40 p-4 backdrop-blur-[2px]"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={alCerrar}>
          <motion.div initial={{ y: 12, scale: 0.98 }} animate={{ y: 0, scale: 1 }} exit={{ y: 8, opacity: 0 }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-xl overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-brand">Fragmento recuperado · {fuente.pais}</div>
                <div className="mt-1 text-[15px] font-semibold text-ink-900">{fuente.titulo}</div>
                <div className="text-[13px] text-muted">{fuente.seccion}{fuente.pagina != null && ` · página ${fuente.pagina}`}</div>
              </div>
              <button onClick={alCerrar} className="rounded-md p-1 text-muted hover:bg-canvas"><X size={18} /></button>
            </div>
            <div className="scroll-fino max-h-[50vh] overflow-y-auto whitespace-pre-wrap px-5 py-4 text-[13px] leading-relaxed text-ink-800">
              {fuente.extracto}
            </div>
            <div className="flex items-center justify-between border-t border-line bg-canvas px-5 py-3 text-[12px] text-muted">
              <span className="font-mono">{fuente.id}</span>
              {fuente.similitud != null && (
                <span className="flex items-center gap-2">
                  Similitud coseno
                  <span className="h-1.5 w-20 overflow-hidden rounded-full bg-line">
                    <span className="block h-full rounded-full bg-brand" style={{ width: `${Math.max(0, fuente.similitud) * 100}%` }} />
                  </span>
                  <span className="font-mono text-ink-900">{fuente.similitud.toFixed(2)}</span>
                </span>
              )}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
