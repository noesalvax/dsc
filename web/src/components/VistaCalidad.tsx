"use client";

import { FlaskConical, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { obtenerEvaluacion } from "@/lib/api";
import type { ModoRag, ResumenEval } from "@/lib/types";
import { fmtMs, fmtNum, fmtUsd } from "@/lib/tools";

const NOMBRES: Record<ModoRag, string> = { previo: "RAG previo (Labs 3–6)", tool: "RAG como Tool (v1.0)" };
const METRICAS: Record<string, string> = {
  score_global: "Score global",
  correctness: "Exactitud (correctness)",
  groundedness: "Fundamentación (groundedness)",
  tool_selection: "Selección de Tools",
  instruction_following: "Cumplimiento de reglas",
};
const ESCALA = 4;

export function VistaCalidad() {
  const [datos, setDatos] = useState<Partial<Record<ModoRag, ResumenEval>> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    obtenerEvaluacion().then(setDatos).catch((e) => setError(e.message));
  }, []);

  if (error)
    return (
      <Centro>
        <FlaskConical className="mx-auto mb-3 text-muted" size={28} />
        <p className="font-medium text-ink-900">Sin resultados de evaluación</p>
        <p className="mt-1 text-[13px] text-muted">
          Ejecuta <code className="rounded bg-white px-1.5 py-0.5 font-mono">python -m proyecto.evals.run_judge --modo tool</code> y{" "}
          <code className="rounded bg-white px-1.5 py-0.5 font-mono">--modo previo</code>.
        </p>
      </Centro>
    );
  if (!datos) return <Centro><Loader2 className="mx-auto animate-spin text-muted" /></Centro>;

  const modos = (["previo", "tool"] as ModoRag[]).filter((m) => datos[m]);
  const metricas = Object.keys(METRICAS).filter((k) => modos.some((m) => datos[m]!.metricas[k] != null));
  const ref = datos.tool ?? datos.previo!;

  return (
    <div className="scroll-fino h-full overflow-y-auto">
      <div className="mx-auto max-w-5xl px-8 py-8">
        <div className="mb-6 flex items-end justify-between">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand">LLM-as-a-Judge</div>
            <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink-900">Calidad del agente</h2>
            <p className="mt-1 text-[13.5px] text-muted">
              Golden dataset de {ref.casos} casos evaluado por un juez LLM sobre el agente real. Escala 0–4.
            </p>
          </div>
          <div className="flex gap-3 text-[12px]">
            {modos.map((m) => (
              <span key={m} className="flex items-center gap-1.5 text-muted">
                <span className={`h-2.5 w-2.5 rounded-sm ${m === "tool" ? "bg-brand" : "bg-slate-300"}`} /> {NOMBRES[m]}
              </span>
            ))}
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-4">
          {[
            { k: "Latencia promedio", f: (r: ResumenEval) => fmtMs(r.latencia_ms_promedio), menor: true, v: (r: ResumenEval) => r.latencia_ms_promedio },
            { k: "Tokens por turno", f: (r: ResumenEval) => fmtNum(Math.round(r.tokens_promedio)), menor: true, v: (r: ResumenEval) => r.tokens_promedio },
            { k: "Costo por turno", f: (r: ResumenEval) => fmtUsd(r.costo_usd_promedio), menor: true, v: (r: ResumenEval) => r.costo_usd_promedio },
            { k: "Turnos que usan RAG", f: (r: ResumenEval) => `${Math.round(r.rag_invocado_pct)}%`, menor: true, v: (r: ResumenEval) => r.rag_invocado_pct },
          ].map((c) => {
            const a = datos.previo, b = datos.tool;
            const delta = a && b && c.v(a) ? ((c.v(b) - c.v(a)) / c.v(a)) * 100 : null;
            return (
              <div key={c.k} className="rounded-xl border border-line bg-white p-4">
                <div className="text-[12px] text-muted">{c.k}</div>
                <div className="mt-1.5 font-mono text-2xl font-medium tabular-nums text-ink-900">{c.f(ref)}</div>
                {delta != null && (
                  <div className={`mt-1 text-[12px] font-medium ${(delta < 0) === c.menor ? "text-ok" : "text-warn"}`}>
                    {delta > 0 ? "+" : ""}{delta.toFixed(0)}% vs RAG previo
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <div className="mt-6 rounded-xl border border-line bg-white p-6">
          <h3 className="mb-5 text-[14px] font-semibold text-ink-900">Puntaje del juez por criterio</h3>
          <div className="space-y-5">
            {metricas.map((k) => (
              <div key={k} className="grid grid-cols-[200px_1fr] items-center gap-4">
                <div className="text-[13px] font-medium text-ink-800">{METRICAS[k]}</div>
                <div className="space-y-1.5">
                  {modos.map((m) => {
                    const v = datos[m]!.metricas[k];
                    return (
                      <div key={m} className="flex items-center gap-3">
                        <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-canvas">
                          <div className={`h-full rounded-full ${m === "tool" ? "bg-brand" : "bg-slate-300"}`}
                            style={{ width: `${((v ?? 0) / ESCALA) * 100}%` }} />
                        </div>
                        <span className="w-10 text-right font-mono text-[12.5px] tabular-nums text-ink-900">{v?.toFixed(2) ?? "—"}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>

        {Object.keys(ref.por_categoria ?? {}).length > 0 && (
          <div className="mt-6 overflow-hidden rounded-xl border border-line bg-white">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-canvas text-[11px] uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-5 py-3 font-medium">Categoría</th>
                  <th className="px-5 py-3 font-medium">Casos</th>
                  {modos.map((m) => <th key={m} className="px-5 py-3 text-right font-medium">{NOMBRES[m]}</th>)}
                </tr>
              </thead>
              <tbody>
                {Object.entries(ref.por_categoria).map(([cat, v]) => (
                  <tr key={cat} className="border-t border-line">
                    <td className="px-5 py-2.5 font-medium text-ink-900">{cat}</td>
                    <td className="px-5 py-2.5 tabular-nums text-muted">{v.casos}</td>
                    {modos.map((m) => (
                      <td key={m} className="px-5 py-2.5 text-right font-mono tabular-nums">
                        {datos[m]!.por_categoria?.[cat]?.score_global?.toFixed(2) ?? "—"}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-4 text-[12px] text-muted">Última ejecución: {ref.fecha}</p>
      </div>
    </div>
  );
}

function Centro({ children }: { children: React.ReactNode }) {
  return <div className="grid h-full place-items-center p-8 text-center">{<div>{children}</div>}</div>;
}
