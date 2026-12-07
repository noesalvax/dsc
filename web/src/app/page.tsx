"use client";

import { ArrowUp, BookOpenText, CircleAlert, Database, Gauge, MessagesSquare, RotateCcw, Sparkles } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { BurbujaAgente, BurbujaCliente } from "@/components/Mensajes";
import { ModalFuente, PanelActividad } from "@/components/PanelActividad";
import { VistaCalidad } from "@/components/VistaCalidad";
import { crearSesion, enviarMensaje, obtenerSalud, type EventoTurno } from "@/lib/api";
import { GUION_DEMO } from "@/lib/tools";
import type { Fuente, Mensaje, ModoRag, Salud } from "@/lib/types";

/** Muestra como citas solo las fuentes mencionadas en la línea "Fuente:" de la respuesta. */
function fuentesCitadas(respuesta: string, fuentes: Fuente[]): Fuente[] {
  const linea = respuesta.match(/Fuentes?:([\s\S]*)$/)?.[1]?.toLowerCase();
  if (!linea) return [];
  const clave = (s: string) => s.toLowerCase().replace(/^\d+\.\s*/, "").slice(0, 25);
  const citadas = fuentes.filter((f) => linea.includes(clave(f.seccion)));
  const unicas = citadas.filter((f, i) => citadas.findIndex((g) => g.seccion === f.seccion) === i);
  return unicas.length ? unicas : fuentes.slice(0, 1);
}

const id = () => Math.random().toString(36).slice(2, 10);

export default function Inicio() {
  const [salud, setSalud] = useState<Salud | null>(null);
  const [sinConexion, setSinConexion] = useState(false);
  const [modo, setModo] = useState<ModoRag>("tool");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [mensajes, setMensajes] = useState<Mensaje[]>([]);
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [vista, setVista] = useState<"chat" | "calidad">("chat");
  const [fuente, setFuente] = useState<Fuente | null>(null);
  const finRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const conectar = useCallback(async (m: ModoRag) => {
    try {
      const [s, sid] = await Promise.all([obtenerSalud(), crearSesion(m)]);
      setSalud(s);
      setSessionId(sid);
      setSinConexion(false);
    } catch {
      setSinConexion(true);
    }
  }, []);

  useEffect(() => {
    Promise.all([obtenerSalud(), crearSesion("tool")])
      .then(([s, sid]) => {
        setSalud(s);
        setSessionId(sid);
      })
      .catch(() => setSinConexion(true));
  }, []);

  useEffect(() => {
    finRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [mensajes]);

  const nuevaConversacion = async (m: ModoRag = modo) => {
    setModo(m);
    setMensajes([]);
    setSessionId(null);
    await conectar(m);
    inputRef.current?.focus();
  };

  const actualizar = (agenteId: string, fn: (m: Mensaje) => Mensaje) =>
    setMensajes((prev) => prev.map((m) => (m.id === agenteId ? fn(m) : m)));

  const enviar = async (contenido: string) => {
    const pregunta = contenido.trim();
    if (!pregunta || enviando || !sessionId) return;
    setTexto("");
    setEnviando(true);
    const agenteId = id();
    setMensajes((prev) => [
      ...prev,
      { id: id(), rol: "cliente", texto: pregunta, pasos: [], fuentes: [] },
      { id: agenteId, rol: "agente", texto: "", pasos: [], fuentes: [], enCurso: true, inicio: Date.now() },
    ]);

    const alEvento = (e: EventoTurno) => {
      switch (e.tipo) {
        case "inicio":
          actualizar(agenteId, (m) => ({ ...m, traceId: e.trace_id }));
          break;
        case "tool_inicio":
          actualizar(agenteId, (m) => ({
            ...m,
            pasos: [...m.pasos, { id: id(), nombre: e.nombre, argumentos: e.argumentos, estado: "running" }],
          }));
          break;
        case "tool_fin":
          actualizar(agenteId, (m) => {
            const pasos = [...m.pasos];
            const i = pasos.findLastIndex((p) => p.nombre === e.nombre && p.estado === "running");
            if (i >= 0) pasos[i] = { ...pasos[i], estado: e.estado, salida: e.salida, duracion_ms: e.duracion_ms };
            return { ...m, pasos };
          });
          break;
        case "texto":
          actualizar(agenteId, (m) => ({ ...m, texto: m.texto + e.delta }));
          break;
        case "fin": {
          const { tipo: _t, ...resultado } = e;
          void _t;
          actualizar(agenteId, (m) => ({
            ...m,
            texto: resultado.respuesta,
            // Solo se muestran como citas las fuentes de turnos que respondieron con base en los manuales
            fuentes: fuentesCitadas(resultado.respuesta, resultado.fuentes),
            resultado,
            enCurso: false,
          }));
          break;
        }
      }
    };

    try {
      await enviarMensaje(sessionId, pregunta, alEvento);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Error de conexión";
      actualizar(agenteId, (m) => ({
        ...m,
        enCurso: false,
        texto: `No pude conectar con el servicio del agente (${msg}). Verifica que la API esté en ejecución e inténtalo nuevamente.`,
      }));
      if (msg.includes("conversación")) await conectar(modo);
    } finally {
      setEnviando(false);
      inputRef.current?.focus();
    }
  };

  const usados = new Set(mensajes.filter((m) => m.rol === "cliente").map((m) => m.texto));
  const ultimoUsado = Math.max(-1, ...GUION_DEMO.map((g, i) => (usados.has(g) ? i : -1)));
  const sugerencias = GUION_DEMO.filter((g, i) => i > ultimoUsado && !usados.has(g)).slice(0, 3);

  return (
    <div className="flex h-screen flex-col">
      {/* Barra superior */}
      <header className="flex h-[60px] shrink-0 items-center justify-between border-b border-line bg-white px-5">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-ink-900 text-[13px] font-bold tracking-tight text-white">BD</div>
          <div className="leading-tight">
            <div className="text-[14.5px] font-semibold tracking-tight text-ink-900">Asistente de Reclamos</div>
            <div className="text-[12px] text-muted">Banco Demo · Tarjetas de crédito</div>
          </div>
          <nav className="ml-6 flex rounded-lg bg-canvas p-0.5">
            {([["chat", "Conversación", MessagesSquare], ["calidad", "Calidad", Gauge]] as const).map(([v, etiqueta, Ic]) => (
              <button key={v} onClick={() => setVista(v)}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium transition ${
                  vista === v ? "bg-white text-ink-900 shadow-sm" : "text-muted hover:text-ink-900"}`}>
                <Ic size={14} /> {etiqueta}
              </button>
            ))}
          </nav>
        </div>

        <div className="flex items-center gap-2">
          <EstadoServicio salud={salud} sinConexion={sinConexion} />
          <div className="ml-2 flex items-center rounded-lg border border-line p-0.5 text-[12px]" title="Modo de recuperación (RAG)">
            {(["tool", "previo"] as ModoRag[]).map((m) => (
              <button key={m} onClick={() => m !== modo && nuevaConversacion(m)}
                className={`rounded-md px-2.5 py-1 font-medium transition ${modo === m ? "bg-ink-900 text-white" : "text-muted hover:text-ink-900"}`}>
                {m === "tool" ? "RAG Tool" : "RAG previo"}
              </button>
            ))}
          </div>
          <button onClick={() => nuevaConversacion()}
            className="flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-[13px] font-medium text-ink-800 transition hover:bg-canvas">
            <RotateCcw size={14} /> Nueva
          </button>
        </div>
      </header>

      {vista === "calidad" ? (
        <main className="min-h-0 flex-1"><VistaCalidad /></main>
      ) : (
        <main className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_400px]">
          {/* Conversación */}
          <section className="flex min-h-0 flex-col">
            <div className="scroll-fino min-h-0 flex-1 overflow-y-auto">
              <div className="mx-auto max-w-3xl space-y-5 px-6 py-8">
                {mensajes.length === 0 ? (
                  <Bienvenida alElegir={enviar} deshabilitado={!sessionId} />
                ) : (
                  mensajes.map((m) =>
                    m.rol === "cliente" ? <BurbujaCliente key={m.id} mensaje={m} />
                      : <BurbujaAgente key={m.id} mensaje={m} alAbrirFuente={setFuente} />,
                  )
                )}
                <div ref={finRef} />
              </div>
            </div>

            {/* Compositor */}
            <div className="shrink-0 px-6 pb-5">
              <div className="mx-auto max-w-3xl">
                {mensajes.length > 0 && sugerencias.length > 0 && (
                  <div className="mb-2.5 flex gap-2 overflow-x-auto pb-0.5">
                    {sugerencias.map((s) => (
                      <button key={s} disabled={enviando} onClick={() => enviar(s)}
                        className="shrink-0 rounded-full border border-line bg-white px-3 py-1.5 text-[12.5px] text-ink-800 transition hover:border-brand/40 hover:bg-brand-soft disabled:opacity-50">
                        {s.length > 58 ? s.slice(0, 56) + "…" : s}
                      </button>
                    ))}
                  </div>
                )}
                <form onSubmit={(e) => { e.preventDefault(); enviar(texto); }}
                  className="flex items-end gap-2 rounded-2xl border border-line bg-white p-2 shadow-[0_2px_12px_rgba(11,27,51,0.06)] focus-within:border-brand/50">
                  <textarea ref={inputRef} value={texto} onChange={(e) => setTexto(e.target.value)} rows={1} maxLength={1000}
                    onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); enviar(texto); } }}
                    placeholder={sessionId ? "Escribe tu consulta sobre tu tarjeta de crédito…" : "Conectando con el agente…"}
                    className="max-h-32 min-h-[40px] flex-1 resize-none bg-transparent px-3 py-2 text-[14px] text-ink-900 outline-none placeholder:text-muted" />
                  <button type="submit" disabled={!texto.trim() || enviando || !sessionId}
                    className="grid h-10 w-10 place-items-center rounded-xl bg-ink-900 text-white transition hover:bg-ink-800 disabled:bg-line disabled:text-muted">
                    <ArrowUp size={18} />
                  </button>
                </form>
                <p className="mt-2 text-center text-[11px] text-muted">
                  Datos 100% simulados con fines de capacitación · Nunca compartas el número completo de tu tarjeta ni tu clave.
                </p>
              </div>
            </div>
          </section>

          <PanelActividad mensajes={mensajes} />
        </main>
      )}

      <ModalFuente fuente={fuente} alCerrar={() => setFuente(null)} />
    </div>
  );
}

function EstadoServicio({ salud, sinConexion }: { salud: Salud | null; sinConexion: boolean }) {
  if (sinConexion)
    return (
      <span className="flex items-center gap-1.5 rounded-full bg-red-50 px-2.5 py-1 text-[12px] font-medium text-red-700">
        <CircleAlert size={13} /> API sin conexión
      </span>
    );
  if (!salud) return <span className="text-[12px] text-muted">Conectando…</span>;
  const pill = "flex items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-[12px] text-ink-800";
  return (
    <div className="hidden items-center gap-1.5 lg:flex">
      <span className={pill}><Sparkles size={12} className="text-brand" />{salud.modelo}</span>
      <span className={pill}><Database size={12} className="text-brand" />{salud.chroma_chunks} chunks</span>
      <span className={pill}>
        <span className={`h-1.5 w-1.5 rounded-full ${salud.app_insights.app_insights ? "bg-ok" : "bg-amber-500"}`} />
        App Insights
      </span>
    </div>
  );
}

function Bienvenida({ alElegir, deshabilitado }: { alElegir: (t: string) => void; deshabilitado: boolean }) {
  const tarjetas = [
    { t: "Consultar el proceso", d: GUION_DEMO[0], ic: BookOpenText },
    { t: "Reclamar un cargo", d: GUION_DEMO[1], ic: MessagesSquare },
    { t: "Seguir un reclamo", d: "Quiero saber en qué estado está mi reclamo RC-2026-000101.", ic: Gauge },
    { t: "Reportar pérdida", d: GUION_DEMO[7], ic: CircleAlert },
  ];
  return (
    <div className="pt-[8vh]">
      <div className="mb-8">
        <div className="mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-gradient-to-br from-brand to-ink-700 text-white shadow-lg shadow-brand/20">
          <Sparkles size={22} />
        </div>
        <h1 className="text-[28px] font-semibold tracking-tight text-ink-900">Hola, ¿en qué te ayudo con tu tarjeta?</h1>
        <p className="mt-2 max-w-xl text-[14.5px] leading-relaxed text-muted">
          Reviso tus movimientos, analizo cargos que no reconoces, registro tu reclamo y te explico plazos y derechos
          citando el manual oficial.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {tarjetas.map(({ t, d, ic: Ic }) => (
          <button key={t} disabled={deshabilitado} onClick={() => alElegir(d)}
            className="group rounded-xl border border-line bg-white p-4 text-left transition hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-[0_6px_20px_rgba(11,27,51,0.07)] disabled:opacity-50">
            <div className="flex items-center gap-2 text-[13.5px] font-semibold text-ink-900">
              <Ic size={15} className="text-brand" /> {t}
            </div>
            <div className="mt-1.5 text-[13px] leading-snug text-muted">{d}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
