"""OpenTelemetry: exporta a Application Insights (si está disponible) y guarda una copia local de los spans."""

import logging

from azure.identity import DefaultAzureCredential
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from . import config

log = logging.getLogger("proyecto.telemetry")
logging.getLogger("opentelemetry.resource.detector.azure.vm").setLevel(logging.CRITICAL)

credential = DefaultAzureCredential()
spans_locales = InMemorySpanExporter()
estado = {"app_insights": False, "detalle": "sin configurar"}
_iniciado = False


def iniciar() -> dict:
    """Configura OpenTelemetry una sola vez por proceso. Si App Insights falla, el agente sigue con trazas locales."""
    global _iniciado
    if _iniciado:
        return estado
    _iniciado = True

    import os
    os.environ["AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING"] = "true"
    os.environ["OTEL_SEMCONV_STABILITY_OPT_IN"] = "gen_ai_latest_experimental"
    os.environ["OTEL_TRACES_SAMPLER"] = "always_on"

    from microsoft.opentelemetry import use_microsoft_opentelemetry

    connection_string = None
    if config.INSIGHTS_SUBSCRIPTION_ID and config.INSIGHTS_RESOURCE_GROUP and config.INSIGHTS_APP_NAME:
        try:
            from azure.mgmt.applicationinsights import ApplicationInsightsManagementClient

            cliente = ApplicationInsightsManagementClient(credential=credential,
                                                          subscription_id=config.INSIGHTS_SUBSCRIPTION_ID)
            componente = cliente.components.get(resource_group_name=config.INSIGHTS_RESOURCE_GROUP,
                                                resource_name=config.INSIGHTS_APP_NAME)
            connection_string = componente.connection_string
        except Exception as exc:  # sin permisos o sin red: seguimos con trazas locales
            log.warning("Application Insights no disponible: %s", exc)
            estado["detalle"] = f"no disponible: {type(exc).__name__}"

    use_microsoft_opentelemetry(
        enable_azure_monitor=connection_string is not None,
        azure_monitor_connection_string=connection_string,
        azure_monitor_exporter_credential=credential if connection_string else None,
        enable_console=False,
        instrumentation_options={"agent_framework": {"enabled": True}},
    )
    trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(spans_locales))

    if connection_string:
        estado.update(app_insights=True, detalle=config.INSIGHTS_APP_NAME)
    return estado


tracer = trace.get_tracer("agent-monitoring")


def atributos_base(span) -> None:
    span.set_attribute("gen_ai.agent.name", config.AGENT_NAME)
    span.set_attribute("course.team", config.TEAM_ID)


def registrar_error(span, exc: Exception, atributo_estado: str) -> None:
    span.record_exception(exc)
    span.set_status(trace.Status(trace.StatusCode.ERROR, str(exc)))
    span.set_attribute(atributo_estado, "error")


def recortar(texto, limite=1200) -> str:
    texto = "" if texto is None else str(texto)
    return texto if len(texto) <= limite else texto[:limite] + "…"


def tokens_de(response) -> dict:
    uso = getattr(response, "usage_details", None) or {}
    if not isinstance(uso, dict):
        return {}
    return {
        "entrada": uso.get("input_token_count") if isinstance(uso.get("input_token_count"), int) else None,
        "salida": uso.get("output_token_count") if isinstance(uso.get("output_token_count"), int) else None,
        "total": uso.get("total_token_count") if isinstance(uso.get("total_token_count"), int) else None,
    }


def registrar_tokens(span, tokens: dict) -> None:
    for clave, atributo in (("entrada", "gen_ai.usage.input_tokens"), ("salida", "gen_ai.usage.output_tokens"),
                            ("total", "agent.tokens.total")):
        if tokens.get(clave) is not None:
            span.set_attribute(atributo, tokens[clave])


def forzar_envio() -> None:
    try:
        trace.get_tracer_provider().force_flush()
    except Exception:
        pass
