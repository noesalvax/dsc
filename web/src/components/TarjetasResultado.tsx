"use client";

import { AlertTriangle, CalendarClock, CreditCard, Headset, ReceiptText, ScanSearch, Ticket } from "lucide-react";
import type { ReactNode } from "react";
import type { PasoAgente } from "@/lib/types";

/* eslint-disable @typescript-eslint/no-explicit-any */

function Marco({ icono, titulo, etiqueta, children, tono = "neutro" }: {
  icono: ReactNode; titulo: string; etiqueta?: string; children: ReactNode; tono?: "neutro" | "ok" | "alerta";
}) {
  const barra = tono === "ok" ? "bg-ok" : tono === "alerta" ? "bg-warn" : "bg-brand";
  return (
    <div className="relative overflow-hidden rounded-xl border border-line bg-white shadow-[0_1px_2px_rgba(11,27,51,0.04)]">
      <span className={`absolute inset-y-0 left-0 w-[3px] ${barra}`} />
      <div className="flex items-center justify-between gap-3 border-b border-line/70 px-4 py-2.5">
        <div className="flex items-center gap-2 text-[13px] font-medium text-ink-900">
          <span className="text-muted">{icono}</span>
          {titulo}
        </div>
        {etiqueta && (
          <span className="rounded-full bg-canvas px-2 py-0.5 text-[11px] font-medium text-muted">{etiqueta}</span>
        )}
      </div>
      <div className="px-4 py-3 text-[13px] text-ink-800">{children}</div>
    </div>
  );
}

function Dato({ k, v, mono }: { k: string; v: ReactNode; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] uppercase tracking-wide text-muted">{k}</div>
      <div className={`truncate font-medium text-ink-900 ${mono ? "font-mono text-[12.5px]" : ""}`}>{v ?? "—"}</div>
    </div>
  );
}

const soles = (m: number, moneda = "PEN") =>
  `${moneda === "PEN" ? "S/" : moneda} ${Number(m).toLocaleString("es-PE", { minimumFractionDigits: 2 })}`;

export function TarjetaResultado({ paso }: { paso: PasoAgente }) {
  const s = (paso.salida ?? {}) as any;
  if (paso.estado !== "success" || !paso.salida) return null;

  switch (paso.nombre) {
    case "identificar_cliente":
      return (
        <Marco icono={<CreditCard size={15} />} titulo={s.nombre} etiqueta="Cliente identificado" tono="ok">
          <div className="flex flex-wrap gap-2">
            {(s.tarjetas ?? []).map((t: any) => (
              <div key={t.ultimos_4}
                className="flex min-w-[220px] flex-1 items-center gap-3 rounded-lg bg-gradient-to-br from-ink-900 to-ink-700 px-3.5 py-3 text-white">
                <div className="h-7 w-10 rounded-md bg-gradient-to-br from-amber-200 to-amber-400 opacity-90" />
                <div className="min-w-0">
                  <div className="font-mono text-[13px] tracking-widest">•••• {t.ultimos_4}</div>
                  <div className="truncate text-[11px] text-white/70">{t.producto} · {t.tipo}</div>
                </div>
                <span className={`ml-auto rounded-full px-2 py-0.5 text-[10.5px] font-medium ${
                  t.estado === "activa" ? "bg-emerald-400/15 text-emerald-200" : "bg-orange-400/20 text-orange-200"}`}>
                  {t.estado}
                </span>
              </div>
            ))}
          </div>
        </Marco>
      );

    case "buscar_transacciones":
      return (
        <Marco icono={<ReceiptText size={15} />} titulo={`Movimientos de la tarjeta •••• ${s.tarjeta}`}
          etiqueta={`${s.periodo_buscado?.desde} → ${s.periodo_buscado?.hasta}`}>
          {(s.movimientos ?? []).length === 0 ? (
            <p className="text-muted">Sin movimientos en el periodo.</p>
          ) : (
            <table className="w-full text-left text-[12.5px]">
              <thead className="text-[11px] uppercase tracking-wide text-muted">
                <tr><th className="pb-1.5 font-medium">ID</th><th className="font-medium">Fecha</th>
                  <th className="font-medium">Comercio</th><th className="text-right font-medium">Monto</th></tr>
              </thead>
              <tbody>
                {s.movimientos.map((m: any) => (
                  <tr key={m.id_transaccion} className="border-t border-line/70">
                    <td className="py-1.5 font-mono">{m.id_transaccion}</td>
                    <td>{m.fecha}</td>
                    <td className="max-w-[180px] truncate">{m.comercio}</td>
                    <td className="text-right tabular-nums">{soles(m.monto, m.moneda)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Marco>
      );

    case "analizar_consumo_reclamado": {
      const tx = s.transaccion ?? {};
      return (
        <Marco icono={<ScanSearch size={15} />} titulo={`Análisis de ${tx.id_transaccion}`}
          etiqueta={String(s.tipo_caso_sugerido ?? "").replaceAll("_", " ")} tono="alerta">
          <div className="grid grid-cols-3 gap-3">
            <Dato k="Comercio" v={tx.comercio} />
            <Dato k="Fecha" v={tx.fecha} />
            <Dato k="Monto" v={soles(tx.monto, tx.moneda)} />
          </div>
          {(s.alertas ?? []).length > 0 && (
            <ul className="mt-3 space-y-1.5">
              {s.alertas.map((a: string) => (
                <li key={a} className="flex gap-2 rounded-md bg-orange-50 px-2.5 py-1.5 text-[12.5px] text-orange-900">
                  <AlertTriangle size={14} className="mt-0.5 shrink-0" /> {a}
                </li>
              ))}
            </ul>
          )}
          {s.siguiente_paso && <p className="mt-2.5 text-[12.5px] text-muted">Siguiente paso: {s.siguiente_paso}</p>}
        </Marco>
      );
    }

    case "registrar_reclamo":
      return (
        <Marco icono={<Ticket size={15} />} titulo={s.duplicado ? "Reclamo ya existente" : "Reclamo registrado"}
          etiqueta={s.duplicado ? "Sin duplicar" : s.plazo} tono={s.duplicado ? "alerta" : "ok"}>
          <div className="flex items-center justify-between gap-4">
            <div>
              <div className="text-[11px] uppercase tracking-wide text-muted">N.º de reclamo</div>
              <div className="font-mono text-lg font-semibold tracking-tight text-ink-900">{s.numero_reclamo}</div>
              {s.transaccion && <div className="mt-0.5 text-[12px] text-muted">{s.transaccion}</div>}
            </div>
            <div className="text-right">
              <div className="flex items-center justify-end gap-1 text-[11px] uppercase tracking-wide text-muted">
                <CalendarClock size={12} /> Respuesta hasta
              </div>
              <div className="font-medium tabular-nums">{s.fecha_limite_respuesta}</div>
            </div>
          </div>
        </Marco>
      );

    case "consultar_estado_reclamo":
      return (
        <Marco icono={<ListIcon />} titulo={`Reclamo ${s.numero_reclamo}`} etiqueta={s.estado}
          tono={s.puede_escalar ? "alerta" : "neutro"}>
          <div className="grid grid-cols-3 gap-3">
            <Dato k="Tipo" v={String(s.tipo_reclamo ?? "").replaceAll("_", " ")} />
            <Dato k="Fecha límite" v={s.fecha_limite_respuesta} />
            <Dato k="Días hábiles" v={s.dias_habiles_restantes ?? "cerrado"} />
          </div>
          {s.respuesta_del_banco && <p className="mt-2.5 text-[12.5px] text-muted">{s.respuesta_del_banco}</p>}
          {s.nota && <p className="mt-2.5 rounded-md bg-orange-50 px-2.5 py-1.5 text-[12.5px] text-orange-900">{s.nota}</p>}
        </Marco>
      );

    case "derivar_a_asesor":
      return (
        <Marco icono={<Headset size={15} />} titulo="Derivado a asesor" etiqueta={`Prioridad ${s.prioridad}`} tono="alerta">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Dato k="Ticket" v={s.ticket} mono />
            <Dato k="Asesor" v={String(s.asesor ?? "").split(" (")[0]} />
            <Dato k="Teléfono" v={s.telefono_ficticio} mono />
            <Dato k="Anexo" v={s.anexo} mono />
          </div>
        </Marco>
      );

    default:
      return null;
  }
}

function ListIcon() {
  return <ReceiptText size={15} />;
}
