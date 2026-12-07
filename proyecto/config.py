"""Configuración central del agente: variables de entorno, rutas y constantes de la demo."""

import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

# Modelos (Azure AI Foundry)
ENDPOINT_LLM = os.environ.get("FOUNDRY_MODEL_ENDPOINT", "")
MODELO_LLM = os.environ.get("FOUNDRY_MODEL_DEPLOYMENT", "")
MODELO_EMBEDDING = os.getenv("FOUNDRY_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")

# Application Insights compartido del curso (opcional: sin estas variables solo hay trazas locales)
INSIGHTS_SUBSCRIPTION_ID = os.getenv("INSIGHTS_SUBSCRIPTION_ID")
INSIGHTS_RESOURCE_GROUP = os.getenv("INSIGHTS_RESOURCE_GROUP")
INSIGHTS_APP_NAME = os.getenv("INSIGHTS_APP_NAME")

TEAM_ID = os.getenv("TEAM_ID", "DSC_33NS")
AGENT_NAME = os.getenv("AGENT_NAME", "AsistenteReclamosTarjetas_33NS")

# Rutas
DIR_DATOS = RAIZ / "datos_demo"
DIR_DOCS = RAIZ / "docs"
DIR_CHROMA = RAIZ / "chroma_proyecto"
NOMBRE_COLECCION = "conocimiento_proyecto"

# Fecha fija del sistema simulado: la demo da los mismos plazos cualquier día que se ejecute.
FECHA_DEMO = date.fromisoformat(os.getenv("FECHA_DEMO", "2026-12-03"))

# Precios del modelo en USD por millón de tokens, para estimar el costo por turno.
# Actualizar con la tarifa vigente del deployment en Azure.
PRECIO_INPUT_USD_1M = float(os.getenv("PRECIO_INPUT_USD_1M", "1.25"))
PRECIO_OUTPUT_USD_1M = float(os.getenv("PRECIO_OUTPUT_USD_1M", "10.0"))

# Límites de la API
MAX_LONGITUD_MENSAJE = 1000
TIMEOUT_TURNO_S = float(os.getenv("TIMEOUT_TURNO_S", "90"))


def costo_usd(tokens_entrada: int | None, tokens_salida: int | None) -> float | None:
    if tokens_entrada is None and tokens_salida is None:
        return None
    return round(((tokens_entrada or 0) * PRECIO_INPUT_USD_1M + (tokens_salida or 0) * PRECIO_OUTPUT_USD_1M) / 1e6, 6)
