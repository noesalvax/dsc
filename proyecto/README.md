# Asistente de Reclamos de Tarjetas de Crédito · v1.0

Agente de IA que atiende reclamos de tarjetas de crédito de un banco peruano. Conversa con el cliente, consulta los
manuales de reclamos con RAG y citas, opera sobre sistemas simulados (identificar cliente, analizar cargos, registrar
y seguir reclamos, derivar a un asesor) y deja trazas completas en Application Insights.

> Todos los datos (clientes, tarjetas, movimientos, reclamos, asesores) son **100 % ficticios**.

## Arquitectura

```mermaid
flowchart LR
    U[Cliente] --> UI["Interfaz web<br/>Next.js · web/"]
    UI -- "POST /api/chat/stream (SSE)" --> API["API FastAPI<br/>proyecto/api.py"]
    API --> G1{"Guardrail de entrada<br/>prompt injection"}
    G1 --> AG["Agente · Microsoft Agent Framework<br/>gpt-5.6-luna + system prompt"]
    AG <--> MEM["Memoria por sesión<br/>InMemoryHistoryProvider<br/>+ compactación (resumen)"]
    AG -- "Tool RAG" --> RAG["buscar_en_manuales"]
    RAG --> EMB["Embeddings<br/>text-embedding-3-small"]
    RAG --> CH[("ChromaDB local<br/>91 chunks · manuales PE/AR")]
    AG -- "6 Tools de negocio" --> T["identificar_cliente · buscar_transacciones<br/>analizar_consumo_reclamado · registrar_reclamo<br/>consultar_estado_reclamo · derivar_a_asesor"]
    T --> D[("datos_demo/*.json<br/>sistemas simulados")]
    AG --> G2{"Guardrail de salida<br/>enmascara tarjeta/CVV<br/>+ filtro de contenido Azure"}
    G2 --> API
    API -. "spans OpenTelemetry" .-> AI[("Application Insights<br/>insightscourse")]
    J["LLM-as-a-Judge<br/>proyecto/evals/run_judge.py"] -- "Golden dataset (44 casos)" --> AG
    J --> R[("resultados/*.json<br/>pestaña Calidad")]
```

**Traza de un turno** (`agent.execution` es la raíz; se ve igual en la interfaz y en Application Insights):

```text
agent.execution                 pregunta, respuesta, modelo, tokens, costo USD, duración, guardrail, memoria
└── invoke_agent …              span automático de Agent Framework
    ├── chat gpt-5.6-luna       llamada al modelo (tokens)
    └── execute_tool …
        └── tool.buscar_en_manuales
            └── rag.retrieval   consulta, top_k, IDs, fuentes, similitudes, duración
```

### Decisiones de diseño

| Decisión | Por qué |
|---|---|
| **RAG como Tool** (`buscar_en_manuales`) en lugar de recuperar en cada turno | En el Lab 6 las trazas mostraron que el RAG previo corría en todos los turnos (incluido "Mi DNI es…", con similitud 0.26), agregaba 0.3–1 s y fallaba en consultas mezcladas. Ahora el agente busca solo cuando la pregunta es documental y redacta una consulta autocontenida. El modo `previo` se conserva para comparar. |
| Chunking por sección con solapamiento (1 500 / 200 caracteres) | Los manuales están organizados por secciones; cada chunk lleva título, sección y página para citar. |
| Compactación por resumen (5 interacciones vivas) | Mantiene el contexto en ~12 mensajes sin perder DNI, tarjeta, transacción ni número de reclamo. |
| Fecha del sistema fija (`FECHA_DEMO`) | Los plazos en días hábiles dan el mismo resultado cualquier día que se ejecute la demo. |
| Errores controlados | Timeout, credenciales de Azure, filtro de contenido o ChromaDB vacío devuelven un mensaje amable; el span queda en `error` con el tipo de falla. |
| Guardrails en tres capas | Regex de prompt injection (entrada), filtro de contenido de Azure (modelo) y enmascarado de tarjeta/CVV (salida). |

## Cómo ejecutar

Requisitos: Python 3.12, Node 20+, Azure CLI con acceso al recurso del curso.

```bash
# 0. Autenticación (sin API keys)
az login --tenant <tenant-del-curso>

# 1. Backend
python -m venv .venv && source .venv/bin/activate
pip install -r proyecto/requirements.txt
cp .env.example .env                       # completar endpoint y deployments
python -m proyecto.construir_indice        # crea ChromaDB desde docs/ (solo la primera vez)

# 2. API  → http://localhost:8000/docs
uvicorn proyecto.api:app --port 8000

# 3. Interfaz → http://localhost:3000
cd web && npm install && npm run dev
```

`./iniciar_demo.sh` hace los pasos 1 a 3 de una vez. Plan B sin interfaz: `python -m proyecto.consola`.

### Contrato de la API

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/health` | Estado del servicio, modelo, chunks en ChromaDB y conexión a Application Insights |
| POST | `/api/sesiones` | `{"modo_rag": "tool" \| "previo"}` → `{"session_id"}` (reinicia los datos simulados) |
| POST | `/api/chat` | `{"session_id", "mensaje"}` → respuesta, tools, fuentes, trace_id, latencia, tokens, costo, memoria |
| POST | `/api/chat/stream` | Igual, pero con eventos SSE: `inicio`, `tool_inicio`, `tool_fin`, `fuentes`, `texto`, `fin` |
| GET | `/api/evaluacion` | Resumen del LLM-as-a-Judge por modo de RAG |

Errores: siempre `{"error": {"codigo", "mensaje"}}` — 404 `sesion_no_encontrada`, 422 `solicitud_invalida`,
500 `error_interno`.

## Calidad

```bash
python -m unittest discover -s proyecto/tests -t .        # lógica de Tools y guardrails (sin modelo)
python -m proyecto.evals.run_judge --modo tool            # LLM-as-a-Judge, agente v1.0
python -m proyecto.evals.run_judge --modo previo          # LLM-as-a-Judge, RAG previo (línea base)
```

El juez es el del Laboratorio 5 (4 dimensiones, escala 0–4) sobre el mismo Golden Dataset de 44 casos. Los
resultados quedan en `proyecto/evals/resultados/` y se ven en la pestaña **Calidad** de la interfaz.

## Estructura

```text
proyecto/
  config.py            variables de entorno, rutas, fecha de la demo y precios
  telemetry.py         OpenTelemetry + Application Insights (degrada a trazas locales si no hay acceso)
  datos.py             datos ficticios y lógica de las 6 Tools
  rag.py               chunking, ChromaDB y recuperar_fragmentos (span rag.retrieval)
  tools.py             Tools del agente (spans tool.<nombre>) + buscar_en_manuales
  prompts.py           system prompt (variantes por modo de RAG) y prompt de compactación
  agente.py            agente, guardrails y ejecutar_turno (span agent.execution)
  api.py               API FastAPI
  consola.py           chat por terminal
  construir_indice.py  construye la colección ChromaDB
  evals/run_judge.py   LLM-as-a-Judge
  tests/               pruebas unitarias
web/                   interfaz Next.js (Tailwind, motion, lucide)
```
