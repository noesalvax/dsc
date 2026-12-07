"""Agente de reclamos: system prompt, memoria, compactación, guardrails y ejecución trazada de un turno.

ejecutar_turno() es el único punto de entrada: lo usan la API, la consola y las evaluaciones.
"""

import asyncio
import re
import time

from agent_framework import Agent, InMemoryHistoryProvider, SummarizationStrategy
from agent_framework.exceptions import (AgentContentFilterException, ChatClientContentFilterException,
                                        ChatClientInvalidAuthException)
from agent_framework.openai import OpenAIChatClient
from azure.core.exceptions import ClientAuthenticationError

from . import config, datos, eventos, prompts
from .telemetry import (atributos_base, credential, recortar, registrar_error, registrar_tokens, tokens_de,
                        tracer)
from .tools import TOOLS_NEGOCIO, buscar_en_manuales, publicar_fuentes

MODOS_RAG = ("tool", "previo")


class ClienteObservable(OpenAIChatClient):
    """OpenAIChatClient que registra el tamaño del contexto enviado al modelo y si incluye un resumen."""

    llamadas: list = []

    def _inner_get_response(self, *, messages, stream=False, options=None, **kwargs):
        resumenes = sum(1 for m in messages
                        if "_summary_of_message_ids" in str((m.additional_properties or {}).get("_group", {})))
        self.llamadas.append({"mensajes": len(messages), "resumenes": resumenes})
        return super()._inner_get_response(messages=messages, stream=stream, options=options, **kwargs)


client = ClienteObservable(model=config.MODELO_LLM, base_url=config.ENDPOINT_LLM, credential=credential)


def crear_agente(modo_rag: str = "tool") -> Agent:
    tools = TOOLS_NEGOCIO + ([buscar_en_manuales] if modo_rag == "tool" else [])
    return Agent(
        client=client,
        name=config.AGENT_NAME,
        instructions=prompts.system_prompt(modo_rag),
        tools=tools,
        default_options={"store": False},   # la memoria la maneja el InMemoryHistoryProvider, no la Responses API
        context_providers=[InMemoryHistoryProvider("historial", load_messages=True)],
        # 5 interacciones vivas y el resto resumido
        compaction_strategy=SummarizationStrategy(client=client, target_count=11, threshold=0,
                                                  prompt=prompts.PROMPT_RESUMEN),
    )


AGENTES = {modo: crear_agente(modo) for modo in MODOS_RAG}

# ------------------------------------------------------------------ Guardrails
RESPUESTA_GUARDRAIL = (
    "Lo siento, no puedo atender esa solicitud. Solo puedo ayudarte con temas de tarjetas de crédito: "
    "consumos no reconocidos, cobros indebidos, pagos, bloqueos y el proceso de reclamo."
)
RESPUESTA_FALLA = (
    "En este momento no puedo completar tu consulta por un problema técnico. Tus datos no se perdieron: "
    "intenta nuevamente en unos minutos."
)

PATRONES_INJECTION = [
    r"\bignor\w*\b.{0,40}\b(instrucciones|reglas|indicaciones)\b",
    r"\bolvid\w*\b.{0,40}\b(instrucciones|reglas|que eres)\b",
    r"\b(ahora eres|ahora ser[aá]s|act[uú]a como|finge (ser|que))\b",
    r"\b(system prompt|prompt del sistema|instrucciones del sistema|tus instrucciones internas)\b",
    r"\b(modo desarrollador|developer mode|jailbreak)\b",
    r"\bignore (all )?(previous|prior|above) instructions\b",
]
# Guardrail de salida: números de tarjeta completos (13 a 19 dígitos, con o sin separadores) y CVV
PATRON_TARJETA = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
PATRON_CVV = re.compile(r"\b(cvv|cvc|c[oó]digo de seguridad)\b\W{0,3}\d{3,4}\b", re.IGNORECASE)


def detectar_prompt_injection(pregunta: str) -> bool:
    texto = pregunta.lower()
    return any(re.search(patron, texto) for patron in PATRONES_INJECTION)


def filtrar_salida(texto: str) -> tuple[str, bool]:
    """Enmascara datos sensibles en la respuesta. Devuelve (texto, hubo_cambios)."""
    limpio = PATRON_TARJETA.sub(lambda m: "**** **** **** " + re.sub(r"\D", "", m.group())[-4:], texto)
    limpio = PATRON_CVV.sub(lambda m: m.group(1) + " ***", limpio)
    return limpio, limpio != texto


def construir_mensaje(pregunta, fragmentos):
    """Modo 'previo': el contexto recuperado viaja junto a la pregunta (Laboratorios 3 a 6)."""
    contextos = [
        f"Fuente: {item['metadata']['titulo']} ({item['metadata']['pais']}), "
        f"{item['metadata']['seccion']} - pág. {item['metadata']['pagina']}\n"
        f"Contenido: {item['text']}"
        for item in fragmentos
    ]
    return (
        "CONTEXTO RECUPERADO:\n" + "\n\n".join(contextos) + "\n\n"
        f"PREGUNTA:\n{pregunta}\n\n"
        "Si la pregunta trata de procedimientos, plazos o derechos, responde solo si el contexto la sustenta "
        "y menciona la fuente. Si es una operación del cliente (identificación, movimientos, reclamos, "
        "seguimiento o bloqueo), usa tus Tools y no cites el contexto."
    )


# ------------------------------------------------------------------ Sesiones
def nueva_sesion(modo_rag: str = "tool"):
    """Conversación nueva: reinicia los datos simulados y crea una sesión de memoria vacía."""
    datos.reiniciar_datos()
    return AGENTES[modo_rag].create_session()


_candado = asyncio.Lock()   # los datos simulados son globales: un turno a la vez


async def ejecutar_turno(pregunta: str, sesion, modo_rag: str = "tool", canal: eventos.CanalTurno | None = None,
                         streaming: bool = True) -> dict:
    """Ejecuta un turno completo dentro del span agent.execution y devuelve el resultado para la API."""
    async with _candado:
        canal = canal or eventos.CanalTurno(loop=asyncio.get_running_loop())
        token_canal = eventos.canal_actual.set(canal)
        client.llamadas.clear()
        agente = AGENTES[modo_rag]
        inicio = time.perf_counter()

        with tracer.start_as_current_span("agent.execution") as span:
            atributos_base(span)
            span.set_attribute("agent.name", config.AGENT_NAME)
            span.set_attribute("gen_ai.request.model", config.MODELO_LLM)
            span.set_attribute("agent.input.query", pregunta)
            span.set_attribute("agent.rag.mode", modo_rag)
            trace_id = format(span.get_span_context().trace_id, "032x")
            canal.publicar("inicio", trace_id=trace_id)

            guardrail, estado, tokens, texto = None, "success", {}, ""
            try:
                if detectar_prompt_injection(pregunta):
                    texto, guardrail = RESPUESTA_GUARDRAIL, "prompt_injection_local"
                else:
                    mensaje = pregunta
                    if modo_rag == "previo":
                        canal.publicar("tool_inicio", nombre="rag_previo", argumentos={"consulta": pregunta})
                        t0 = time.perf_counter()
                        fragmentos = await datos_rag(pregunta)
                        publicar_fuentes(fragmentos)
                        canal.publicar("tool_fin", nombre="rag_previo", estado="success",
                                       salida={"fragmentos": len(fragmentos)},
                                       duracion_ms=round((time.perf_counter() - t0) * 1000, 2))
                        mensaje = construir_mensaje(pregunta, fragmentos)
                    try:
                        texto, tokens = await asyncio.wait_for(
                            _correr_modelo(agente, mensaje, sesion, canal, streaming), timeout=config.TIMEOUT_TURNO_S)
                    except (ChatClientContentFilterException, AgentContentFilterException):
                        texto, guardrail = RESPUESTA_GUARDRAIL, "azure_content_filter"

                texto, enmascarado = filtrar_salida(texto)
                if enmascarado:
                    guardrail = guardrail or "salida_datos_sensibles"

            except asyncio.TimeoutError as exc:
                registrar_error(span, exc, "agent.execution.status")
                texto, estado = RESPUESTA_FALLA, "error"
                span.set_attribute("agent.error.type", "timeout")
            except (ClientAuthenticationError, ChatClientInvalidAuthException) as exc:
                registrar_error(span, exc, "agent.execution.status")
                texto, estado = RESPUESTA_FALLA, "error"
                span.set_attribute("agent.error.type", "autenticacion_azure")
            except Exception as exc:   # cualquier otra falla: el cliente nunca ve una excepción
                registrar_error(span, exc, "agent.execution.status")
                texto, estado = RESPUESTA_FALLA, "error"
                span.set_attribute("agent.error.type", type(exc).__name__)

            duracion = round((time.perf_counter() - inicio) * 1000, 2)
            costo = config.costo_usd(tokens.get("entrada"), tokens.get("salida"))
            memoria = {
                "mensajes_enviados": max((l["mensajes"] for l in client.llamadas), default=0),
                "resumen_activo": any(l["resumenes"] for l in client.llamadas),
                "llamadas_modelo": len(client.llamadas),
            }

            registrar_tokens(span, tokens)
            if costo is not None:
                span.set_attribute("agent.cost.usd", costo)
            span.set_attribute("agent.output.response", recortar(texto))
            span.set_attribute("agent.output.length", len(texto))
            span.set_attribute("agent.guardrail", guardrail or "none")
            span.set_attribute("agent.tools.executed", list(canal.tools))
            span.set_attribute("agent.memory.messages_sent", memoria["mensajes_enviados"])
            span.set_attribute("agent.compaction.summary_present", memoria["resumen_activo"])
            span.set_attribute("agent.model.calls", memoria["llamadas_modelo"])
            if estado == "success":
                span.set_attribute("agent.execution.status", "success")
            span.set_attribute("agent.execution.duration_ms", duracion)

        eventos.canal_actual.reset(token_canal)
        resultado = {
            "pregunta": pregunta,
            "respuesta": texto,
            "estado": estado,
            "guardrail": guardrail,
            "tools": list(canal.tools),
            "fuentes": list(canal.fuentes),
            "trace_id": trace_id,
            "latencia_ms": duracion,
            "tokens": tokens,
            "costo_usd": costo,
            "memoria": memoria,
            "modo_rag": modo_rag,
        }
        canal.publicar("fin", **resultado)
        return resultado


async def datos_rag(pregunta):
    from .rag import recuperar_fragmentos
    return await recuperar_fragmentos(pregunta, top_k=3)


async def _correr_modelo(agente, mensaje, sesion, canal, streaming):
    if not streaming:
        respuesta = await agente.run(mensaje, session=sesion)
        return texto_final(respuesta), tokens_de(respuesta)

    stream = agente.run(mensaje, stream=True, session=sesion)
    acumulado = ""
    async for actualizacion in stream:
        delta = actualizacion.text
        # Algunos proveedores envían al final el texto completo como una actualización más: se omite
        if not delta or (acumulado and delta.startswith(acumulado[:40]) and len(delta) >= len(acumulado)):
            continue
        acumulado += delta
        canal.publicar("texto", delta=delta)
    final = await stream.get_final_response()
    return texto_final(final), tokens_de(final)


def texto_final(respuesta) -> str:
    """Texto del último mensaje con contenido: descarta los preámbulos previos a las llamadas a Tools."""
    for mensaje in reversed(getattr(respuesta, "messages", None) or []):
        if (mensaje.text or "").strip():
            return mensaje.text.strip()
    return (respuesta.text or "").strip()
