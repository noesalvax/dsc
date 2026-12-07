import type { ModoRag, ResumenEval, Salud } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ErrorApi extends Error {
  constructor(
    public codigo: string,
    mensaje: string,
  ) {
    super(mensaje);
  }
}

async function leerError(res: Response): Promise<ErrorApi> {
  try {
    const cuerpo = await res.json();
    return new ErrorApi(cuerpo?.error?.codigo ?? "error", cuerpo?.error?.mensaje ?? res.statusText);
  } catch {
    return new ErrorApi("error", res.statusText);
  }
}

export async function obtenerSalud(): Promise<Salud> {
  const res = await fetch(`${API_URL}/api/health`, { cache: "no-store" });
  if (!res.ok) throw await leerError(res);
  return res.json();
}

export async function crearSesion(modo: ModoRag): Promise<string> {
  const res = await fetch(`${API_URL}/api/sesiones`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ modo_rag: modo }),
  });
  if (!res.ok) throw await leerError(res);
  return (await res.json()).session_id;
}

export async function obtenerEvaluacion(): Promise<Partial<Record<ModoRag, ResumenEval>>> {
  const res = await fetch(`${API_URL}/api/evaluacion`, { cache: "no-store" });
  if (!res.ok) throw await leerError(res);
  return res.json();
}

export type EventoTurno =
  | { tipo: "inicio"; trace_id: string }
  | { tipo: "tool_inicio"; nombre: string; argumentos: Record<string, unknown> }
  | { tipo: "tool_fin"; nombre: string; estado: "success" | "error"; salida: Record<string, unknown>; duracion_ms: number }
  | { tipo: "fuentes"; fuentes: import("./types").Fuente[] }
  | { tipo: "texto"; delta: string }
  | ({ tipo: "fin" } & import("./types").ResultadoTurno);

/** POST con respuesta Server-Sent Events: se lee el cuerpo como stream y se separan los eventos. */
export async function enviarMensaje(
  sessionId: string,
  mensaje: string,
  alEvento: (e: EventoTurno) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_URL}/api/chat/stream`, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "text/event-stream" },
    body: JSON.stringify({ session_id: sessionId, mensaje }),
    signal,
  });
  if (!res.ok || !res.body) throw await leerError(res);

  const lector = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await lector.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let corte: number;
    while ((corte = buffer.indexOf("\n\n")) >= 0) {
      const bloque = buffer.slice(0, corte);
      buffer = buffer.slice(corte + 2);
      const data = bloque
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trimStart())
        .join("\n");
      if (data) alEvento(JSON.parse(data) as EventoTurno);
    }
  }
}
