"""API del agente (FastAPI).

Uso:  uvicorn proyecto.api:app --port 8000

Contrato:
  GET  /api/health              estado del servicio, Application Insights y ChromaDB
  POST /api/sesiones            crea una conversación nueva  -> {session_id, modo_rag}
  POST /api/chat                turno completo (JSON)
  POST /api/chat/stream         turno con eventos en vivo (Server-Sent Events)
  GET  /api/evaluacion          resultados del LLM-as-a-Judge (antes vs después)

Errores: siempre {"error": {"codigo": ..., "mensaje": ...}} con el código HTTP correspondiente.
"""

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sse_starlette.sse import EventSourceResponse

from . import config, telemetry

DIR_RESULTADOS = config.RAIZ / "proyecto" / "evals" / "resultados"


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    telemetry.iniciar()
    yield
    telemetry.forzar_envio()


app = FastAPI(title="Asistente de Reclamos de Tarjetas · API", version="1.0.0", lifespan=ciclo_de_vida)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])

# OpenTelemetry se configura antes de crear los clientes del modelo
telemetry.iniciar()
from .agente import MODOS_RAG, ejecutar_turno, nueva_sesion  # noqa: E402
from .eventos import CanalTurno  # noqa: E402
from .rag import obtener_coleccion  # noqa: E402

SESIONES: dict[str, dict] = {}
MAX_SESIONES = 50


# ------------------------------------------------------------------ Contrato
class SolicitudSesion(BaseModel):
    modo_rag: Literal["tool", "previo"] = "tool"


class SolicitudChat(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    mensaje: str = Field(min_length=1, max_length=config.MAX_LONGITUD_MENSAJE)

    @field_validator("mensaje")
    @classmethod
    def no_vacio(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("El mensaje no puede estar vacío.")
        return valor.strip()


class Fuente(BaseModel):
    id: str
    titulo: str
    pais: str
    seccion: str
    pagina: int | None = None
    similitud: float | None = None
    extracto: str


class RespuestaChat(BaseModel):
    session_id: str
    respuesta: str
    estado: Literal["success", "error"]
    guardrail: str | None
    tools: list[str]
    fuentes: list[Fuente]
    trace_id: str
    latencia_ms: float
    tokens: dict
    costo_usd: float | None
    memoria: dict
    modo_rag: str


def error_api(status: int, codigo: str, mensaje: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"codigo": codigo, "mensaje": mensaje}})


@app.exception_handler(RequestValidationError)
async def error_validacion(request: Request, exc: RequestValidationError):
    detalle = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
    return error_api(422, "solicitud_invalida", detalle)


@app.exception_handler(Exception)
async def error_interno(request: Request, exc: Exception):
    return error_api(500, "error_interno", "Ocurrió un error inesperado en el servicio.")


def obtener_sesion(session_id: str):
    return SESIONES.get(session_id)


# ------------------------------------------------------------------ Endpoints
@app.get("/api/health")
async def health():
    coleccion = obtener_coleccion()
    return {
        "estado": "ok" if coleccion is not None else "degradado",
        "modelo": config.MODELO_LLM,
        "embeddings": config.MODELO_EMBEDDING,
        "chroma_chunks": coleccion.count() if coleccion is not None else 0,
        "app_insights": telemetry.estado,
        "fecha_demo": config.FECHA_DEMO.isoformat(),
        "agente": config.AGENT_NAME,
        "equipo": config.TEAM_ID,
        "modos_rag": list(MODOS_RAG),
    }


@app.post("/api/sesiones")
async def crear_sesion(solicitud: SolicitudSesion | None = None):
    modo = (solicitud or SolicitudSesion()).modo_rag
    if len(SESIONES) >= MAX_SESIONES:
        SESIONES.pop(next(iter(SESIONES)))
    session_id = uuid.uuid4().hex[:12]
    SESIONES[session_id] = {"sesion": nueva_sesion(modo), "modo_rag": modo}
    return {"session_id": session_id, "modo_rag": modo}


@app.post("/api/chat", response_model=RespuestaChat)
async def chat(solicitud: SolicitudChat):
    registro = obtener_sesion(solicitud.session_id)
    if registro is None:
        return error_api(404, "sesion_no_encontrada", "La conversación no existe o expiró. Crea una nueva.")
    resultado = await ejecutar_turno(solicitud.mensaje, registro["sesion"], modo_rag=registro["modo_rag"],
                                     streaming=False)
    return {"session_id": solicitud.session_id, **{k: v for k, v in resultado.items() if k != "pregunta"}}


@app.post("/api/chat/stream")
async def chat_stream(solicitud: SolicitudChat, request: Request):
    registro = obtener_sesion(solicitud.session_id)
    if registro is None:
        return error_api(404, "sesion_no_encontrada", "La conversación no existe o expiró. Crea una nueva.")

    canal = CanalTurno(loop=asyncio.get_running_loop())
    tarea = asyncio.create_task(
        ejecutar_turno(solicitud.mensaje, registro["sesion"], modo_rag=registro["modo_rag"], canal=canal))

    async def eventos():
        try:
            while True:
                evento = await canal.cola.get()
                yield {"event": evento["tipo"], "data": json.dumps(evento, ensure_ascii=False, default=str)}
                if evento["tipo"] == "fin":
                    break
        finally:
            if not tarea.done() and await request.is_disconnected():
                tarea.cancel()

    return EventSourceResponse(eventos(), ping=10)


@app.get("/api/evaluacion")
async def evaluacion():
    resultados = {}
    for modo in MODOS_RAG:
        archivo = DIR_RESULTADOS / f"resumen_{modo}.json"
        if archivo.exists():
            resultados[modo] = json.loads(archivo.read_text(encoding="utf-8"))
    if not resultados:
        return error_api(404, "sin_resultados", "Aún no se ejecutó python -m proyecto.evals.run_judge.")
    return resultados
