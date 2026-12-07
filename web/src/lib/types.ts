export type ModoRag = "tool" | "previo";

export interface Fuente {
  id: string;
  titulo: string;
  pais: string;
  seccion: string;
  pagina: number | null;
  similitud: number | null;
  extracto: string;
}

export interface PasoAgente {
  id: string;
  nombre: string;
  argumentos: Record<string, unknown>;
  estado: "running" | "success" | "error";
  salida?: Record<string, unknown>;
  duracion_ms?: number;
}

export interface Tokens {
  entrada?: number | null;
  salida?: number | null;
  total?: number | null;
}

export interface ResultadoTurno {
  respuesta: string;
  estado: "success" | "error";
  guardrail: string | null;
  tools: string[];
  fuentes: Fuente[];
  trace_id: string;
  latencia_ms: number;
  tokens: Tokens;
  costo_usd: number | null;
  memoria: { mensajes_enviados: number; resumen_activo: boolean; llamadas_modelo: number };
  modo_rag: ModoRag;
}

export interface Mensaje {
  id: string;
  rol: "cliente" | "agente";
  texto: string;
  pasos: PasoAgente[];
  fuentes: Fuente[];
  resultado?: ResultadoTurno;
  traceId?: string;
  enCurso?: boolean;
  inicio?: number;
}

export interface Salud {
  estado: "ok" | "degradado";
  modelo: string;
  embeddings: string;
  chroma_chunks: number;
  app_insights: { app_insights: boolean; detalle: string };
  fecha_demo: string;
  agente: string;
  equipo: string;
}

export interface ResumenEval {
  modo_rag: ModoRag;
  casos: number;
  fecha: string;
  metricas: Record<string, number | null>;
  escala?: string;
  latencia_ms_promedio: number;
  tokens_promedio: number;
  costo_usd_promedio: number;
  costo_usd_total: number;
  rag_invocado_pct: number;
  por_categoria: Record<string, Record<string, number | null>>;
}
