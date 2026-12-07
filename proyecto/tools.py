"""Tools del agente: seis Tools de negocio simuladas + buscar_en_manuales (RAG como Tool).

Cada Tool abre un span tool.<nombre> y publica eventos para que la interfaz muestre el paso en vivo.
"""

import json
import time
from typing import Annotated

from agent_framework import tool
from pydantic import Field

from . import datos, eventos
from .rag import CATEGORIA_POR_PAIS, recuperar_fragmentos
from .telemetry import atributos_base, recortar, registrar_error, tracer


def _abrir_span_tool(span, nombre, argumentos):
    atributos_base(span)
    span.set_attribute("tool.name", nombre)
    for clave, valor in argumentos.items():
        span.set_attribute(f"tool.input.{clave}", valor if isinstance(valor, (str, int, float, bool)) else str(valor))


def _cerrar_span_tool(span, nombre, salida, inicio):
    """Registra la salida en el span y publica el evento de fin. Devuelve el estado."""
    try:
        cuerpo = json.loads(salida)
    except (TypeError, ValueError):
        cuerpo = {"texto": salida}
    span.set_attribute("tool.output.text", recortar(salida))
    span.set_attribute("tool.output.length", len(salida))
    estado = "error" if isinstance(cuerpo, dict) and "error" in cuerpo else "success"
    span.set_attribute("tool.status", estado)
    if estado == "error":
        span.set_attribute("tool.error.message", cuerpo["error"])
    eventos.publicar("tool_fin", nombre=nombre, estado=estado, salida=cuerpo,
                     duracion_ms=round((time.perf_counter() - inicio) * 1000, 2))
    return estado


def ejecutar_tool_trazada(nombre, logica, **argumentos):
    inicio = time.perf_counter()
    canal = eventos.canal_actual.get()
    if canal is not None:
        canal.tools.append(nombre)
    eventos.publicar("tool_inicio", nombre=nombre, argumentos=argumentos)

    with tracer.start_as_current_span(f"tool.{nombre}") as span:
        _abrir_span_tool(span, nombre, argumentos)
        try:
            salida = logica(**argumentos)
            _cerrar_span_tool(span, nombre, salida, inicio)
            return salida
        except Exception as exc:
            registrar_error(span, exc, "tool.status")
            eventos.publicar("tool_fin", nombre=nombre, estado="error", salida={"error": str(exc)},
                             duracion_ms=round((time.perf_counter() - inicio) * 1000, 2))
            raise
        finally:
            span.set_attribute("tool.duration_ms", round((time.perf_counter() - inicio) * 1000, 2))


# ------------------------------------------------------------------ Tools de negocio (lógica en datos.py)
@tool(name="identificar_cliente",
      description="Identifica al cliente por su DNI (8 dígitos) y devuelve sus tarjetas (solo últimos 4 dígitos, tipo y estado). "
                  "Úsala antes de consultar movimientos o registrar reclamos. Datos simulados.")
def identificar_cliente(dni: Annotated[str, Field(description="DNI del cliente, exactamente 8 dígitos.")]) -> str:
    return ejecutar_tool_trazada("identificar_cliente", datos.logica_identificar_cliente, dni=dni)


@tool(name="buscar_transacciones",
      description="Lista los movimientos de una tarjeta del cliente alrededor de la fecha del cargo reclamado y la fecha de corte "
                  "del estado de cuenta. Requiere el DNI ya identificado. Datos simulados.")
def buscar_transacciones(
    dni: Annotated[str, Field(description="DNI del cliente identificado.")],
    ultimos_4: Annotated[str, Field(description="Últimos 4 dígitos de la tarjeta.")],
    fecha_reclamo: Annotated[str, Field(description="Fecha del cargo reclamado en formato AAAA-MM-DD.")],
    dias_ventana: Annotated[int, Field(description="Días antes y después de la fecha a revisar (0 a 30).")] = 3,
) -> str:
    return ejecutar_tool_trazada("buscar_transacciones", datos.logica_buscar_transacciones, dni=dni, ultimos_4=ultimos_4,
                                 fecha_reclamo=fecha_reclamo, dias_ventana=dias_ventana)


@tool(name="analizar_consumo_reclamado",
      description="Analiza una transacción reclamada con reglas del manual (compra duplicada, preautorización, uso posterior al "
                  "bloqueo, moneda extranjera, tarjeta adicional) y sugiere el tipo de caso, la evidencia y el siguiente paso.")
def analizar_consumo_reclamado(
    dni: Annotated[str, Field(description="DNI del cliente identificado.")],
    id_transaccion: Annotated[str, Field(description="Identificador de la transacción, por ejemplo TX-1002.")],
) -> str:
    return ejecutar_tool_trazada("analizar_consumo_reclamado", datos.logica_analizar_consumo_reclamado,
                                 dni=dni, id_transaccion=id_transaccion)


@tool(name="registrar_reclamo",
      description="Registra un reclamo SOLO después de que el cliente confirme los datos. Valida duplicidad: si la transacción ya "
                  "tiene un reclamo abierto, devuelve el existente. Devuelve número de reclamo ficticio y fecha límite.")
def registrar_reclamo(
    dni: Annotated[str, Field(description="DNI del cliente identificado.")],
    ultimos_4: Annotated[str, Field(description="Últimos 4 dígitos de la tarjeta.")],
    id_transaccion: Annotated[str, Field(description="Transacción reclamada, por ejemplo TX-1002.")],
    tipo_reclamo: Annotated[str, Field(description="Uno de: " + ", ".join(sorted(datos.TIPOS_RECLAMO)) + ".")],
    descripcion: Annotated[str, Field(description="Descripción breve del reclamo con las palabras del cliente.")],
) -> str:
    return ejecutar_tool_trazada("registrar_reclamo", datos.logica_registrar_reclamo, dni=dni, ultimos_4=ultimos_4,
                                 id_transaccion=id_transaccion, tipo_reclamo=tipo_reclamo, descripcion=descripcion)


@tool(name="consultar_estado_reclamo",
      description="Consulta el estado, la fecha límite, la respuesta y si se puede escalar un reclamo existente (formato RC-AAAA-NNNNNN).")
def consultar_estado_reclamo(
    numero_reclamo: Annotated[str, Field(description="Número de reclamo, por ejemplo RC-2026-000087.")],
) -> str:
    return ejecutar_tool_trazada("consultar_estado_reclamo", datos.logica_consultar_estado_reclamo,
                                 numero_reclamo=numero_reclamo)


@tool(name="derivar_a_asesor",
      description="Deriva el caso a un asesor humano ficticio y devuelve ticket, asesor, teléfono y anexo ficticios. Úsala SIEMPRE "
                  "que el cliente pida bloquear su tarjeta (motivo bloqueo_tarjeta) y cuando se cumpla un criterio de derivación. "
                  "Motivos: " + ", ".join(datos.MOTIVOS_DERIVACION) + ".")
def derivar_a_asesor(
    motivo: Annotated[str, Field(description="Motivo de derivación del catálogo.")],
    resumen_caso: Annotated[str, Field(description="Resumen: tipo de caso, monto, fecha, comercio y acciones realizadas.")],
    ultimos_4: Annotated[str, Field(description="Últimos 4 dígitos de la tarjeta, si se conocen.")] = "",
) -> str:
    return ejecutar_tool_trazada("derivar_a_asesor", datos.logica_derivar_a_asesor,
                                 motivo=motivo, resumen_caso=resumen_caso, ultimos_4=ultimos_4)


# ------------------------------------------------------------------ RAG como Tool
def fuente_citable(fragmento: dict) -> dict:
    meta = fragmento["metadata"]
    return {
        "id": fragmento["id"],
        "titulo": meta.get("titulo", ""),
        "pais": meta.get("pais", ""),
        "seccion": meta.get("seccion", ""),
        "pagina": meta.get("pagina"),
        "similitud": fragmento.get("similitud"),
        "extracto": fragmento["text"],
    }


def publicar_fuentes(fragmentos: list) -> None:
    canal = eventos.canal_actual.get()
    citables = [fuente_citable(f) for f in fragmentos]
    if canal is not None:
        conocidos = {f["id"] for f in canal.fuentes}
        canal.fuentes.extend(f for f in citables if f["id"] not in conocidos)
    eventos.publicar("fuentes", fuentes=citables)


@tool(name="buscar_en_manuales",
      description="Busca en los manuales de reclamos de tarjetas de crédito (Perú y Argentina) los fragmentos que responden una "
                  "pregunta sobre procedimientos, plazos, derechos, requisitos o documentos. Devuelve fragmentos con título, "
                  "sección y página para citar. NO sirve para datos del cliente, movimientos ni reclamos registrados.")
async def buscar_en_manuales(
    consulta: Annotated[str, Field(description="Pregunta concreta y autocontenida, por ejemplo 'plazo de respuesta de un reclamo'.")],
    pais: Annotated[str, Field(description="'Perú' (por defecto), 'Argentina' o 'todos'.")] = "Perú",
) -> str:
    nombre, inicio = "buscar_en_manuales", time.perf_counter()
    canal = eventos.canal_actual.get()
    if canal is not None:
        canal.tools.append(nombre)
    argumentos = {"consulta": consulta, "pais": pais}
    eventos.publicar("tool_inicio", nombre=nombre, argumentos=argumentos)

    with tracer.start_as_current_span(f"tool.{nombre}") as span:
        _abrir_span_tool(span, nombre, argumentos)
        try:
            categoria = CATEGORIA_POR_PAIS.get(str(pais or "").strip().lower())
            fragmentos = await recuperar_fragmentos(consulta, categoria=categoria, top_k=3)   # span hijo rag.retrieval
            span.set_attribute("tool.rag.results_count", len(fragmentos))
            publicar_fuentes(fragmentos)
            salida = json.dumps({
                "fragmentos": [
                    {"titulo": f["metadata"].get("titulo"), "pais": f["metadata"].get("pais"),
                     "seccion": f["metadata"].get("seccion"), "pagina": f["metadata"].get("pagina"),
                     "similitud": f.get("similitud"), "contenido": f["text"]}
                    for f in fragmentos
                ],
                "instruccion": "Responde solo con lo que sustentan estos fragmentos y cita 'Fuente: <titulo>, <seccion>'.",
            }, ensure_ascii=False)
            span.set_attribute("tool.output.text", recortar(salida))
            span.set_attribute("tool.output.length", len(salida))
            span.set_attribute("tool.status", "success")
            eventos.publicar("tool_fin", nombre=nombre, estado="success",
                             salida={"fragmentos": [fuente_citable(f) for f in fragmentos]},
                             duracion_ms=round((time.perf_counter() - inicio) * 1000, 2))
            return salida
        except Exception as exc:
            registrar_error(span, exc, "tool.status")
            eventos.publicar("tool_fin", nombre=nombre, estado="error", salida={"error": str(exc)},
                             duracion_ms=round((time.perf_counter() - inicio) * 1000, 2))
            # El agente recibe un error controlado en lugar de una excepción
            return json.dumps({"error": "La base de conocimiento no está disponible en este momento."}, ensure_ascii=False)
        finally:
            span.set_attribute("tool.duration_ms", round((time.perf_counter() - inicio) * 1000, 2))


TOOLS_NEGOCIO = [identificar_cliente, buscar_transacciones, analizar_consumo_reclamado, registrar_reclamo,
                 consultar_estado_reclamo, derivar_a_asesor]
