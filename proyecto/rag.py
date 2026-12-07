"""RAG: chunking de los manuales, colección ChromaDB y recuperación trazada (span rag.retrieval)."""

import os
import re
import time

import chromadb
from agent_framework.openai import OpenAIEmbeddingClient
from pypdf import PdfReader

from . import config
from .telemetry import atributos_base, credential, registrar_error, tracer

cliente_embeddings = OpenAIEmbeddingClient(model=config.MODELO_EMBEDDING, base_url=config.ENDPOINT_LLM,
                                           credential=credential)
chroma = chromadb.PersistentClient(path=str(config.DIR_CHROMA))
NOMBRE_COLECCION = config.NOMBRE_COLECCION

# --- Chunking por secciones ---
documentos_fuente = [
    {"id": "doc_001", "archivo": str(config.DIR_DOCS / "Manual_Reclamos_Tarjetas_de_Credito.pdf"),
     "titulo": "Manual de Reclamos de Tarjetas de Crédito", "categoria": "manual_peru", "pais": "Perú", "tipo_documento": "manual"},
    {"id": "doc_002", "archivo": str(config.DIR_DOCS / "Manual_reclamos_tarjetas_credito_Argentina.pdf"),
     "titulo": "Manual práctico de reclamos de tarjetas de crédito", "categoria": "manual_argentina", "pais": "Argentina", "tipo_documento": "manual"},
]
RUIDO = [r"^Manual de Reclamos de Tarjetas de Crédito\s*\|.*$", r"^Manual práctico de reclamos de tarjetas de crédito\s*\|.*$",
         r"^Página \d+$", r"^Versión 1\.0 - Noviembre 2026$"]
TITULO_PE = re.compile(r"^(\d{1,2}\. [A-ZÁÉÍÓÚ].{3,}|RC-\d{2} \| .+|Modelo [A-Z] - .+)$")
TAMANO_MAX, SOLAPAMIENTO = 1500, 200
PAGINAS_OMITIDAS = {"doc_001": {1, 2}, "doc_002": {1, 2}}


def limpiar_pagina(texto):
    lineas = []
    for linea in texto.split("\n"):
        linea = linea.replace("\x7f", "").strip()
        if linea and not any(re.match(p, linea) for p in RUIDO):
            lineas.append(linea)
    return lineas


def secciones_del_documento(doc):
    secciones = []
    for i, pagina in enumerate(PdfReader(doc["archivo"]).pages):
        numero, lineas = i + 1, limpiar_pagina(pagina.extract_text() or "")
        if numero in PAGINAS_OMITIDAS[doc["id"]] or not lineas:
            continue
        if doc["id"] == "doc_001":
            titulo = next((l for l in lineas[:3] if TITULO_PE.match(l)), None)
        else:
            titulo = lineas[0]
        if titulo or not secciones:
            secciones.append({"seccion": titulo or "Sin título", "pagina": numero, "lineas": list(lineas)})
        else:
            secciones[-1]["lineas"].extend(lineas)
    return secciones


def dividir_con_solapamiento(lineas):
    fragmentos, actual = [], []
    for linea in lineas:
        if actual and len("\n".join(actual + [linea])) > TAMANO_MAX:
            fragmentos.append("\n".join(actual))
            arrastre, acumulado = [], 0
            for previa in reversed(actual):
                if acumulado + len(previa) > SOLAPAMIENTO:
                    break
                arrastre.insert(0, previa)
                acumulado += len(previa) + 1
            actual = arrastre
        actual.append(linea)
    if actual:
        fragmentos.append("\n".join(actual))
    return fragmentos


async def construir_coleccion():
    chunks = []
    for doc in documentos_fuente:
        numero_chunk = 0
        for sec in secciones_del_documento(doc):
            for texto in dividir_con_solapamiento(sec["lineas"]):
                numero_chunk += 1
                chunks.append({
                    "id": f"{doc['id']}_chunk_{numero_chunk}",
                    "text": f"Documento: {doc['titulo']} ({doc['pais']}) | Sección: {sec['seccion']}\n{texto}",
                    "metadata": {"fuente": os.path.basename(doc["archivo"]), "titulo": doc["titulo"],
                                 "categoria": doc["categoria"], "pais": doc["pais"], "tipo_documento": doc["tipo_documento"],
                                 "seccion": sec["seccion"], "pagina": sec["pagina"], "numero_chunk": numero_chunk},
                })
    vectores = []
    for inicio in range(0, len(chunks), 64):
        lote = await cliente_embeddings.get_embeddings([c["text"] for c in chunks[inicio:inicio + 64]])
        vectores.extend(item.vector for item in lote)
    col = chroma.get_or_create_collection(name=NOMBRE_COLECCION, embedding_function=None,
                                          configuration={"hnsw": {"space": "cosine"}})
    col.upsert(ids=[c["id"] for c in chunks], documents=[c["text"] for c in chunks],
               metadatas=[c["metadata"] for c in chunks], embeddings=vectores)
    return col


def obtener_coleccion():
    """Devuelve la colección si existe y tiene datos; si no, None (se construye con construir_indice)."""
    if NOMBRE_COLECCION in [c.name for c in chroma.list_collections()]:
        col = chroma.get_collection(NOMBRE_COLECCION)
        if col.count() > 0:
            return col
    return None


CATEGORIA_POR_PAIS = {"peru": "manual_peru", "perú": "manual_peru", "argentina": "manual_argentina"}


async def recuperar_fragmentos(pregunta: str, categoria: str | None = None, top_k: int = 3):
    inicio = time.perf_counter()
    coleccion = obtener_coleccion()

    with tracer.start_as_current_span("rag.retrieval") as span:
        atributos_base(span)
        span.set_attribute("rag.vector_db", "ChromaDB")
        span.set_attribute("rag.collection", NOMBRE_COLECCION)
        span.set_attribute("rag.embedding_model", config.MODELO_EMBEDDING)
        span.set_attribute("rag.distance_metric", "cosine")
        span.set_attribute("rag.query.text", pregunta)
        span.set_attribute("rag.top_k", top_k)
        if categoria is not None:
            span.set_attribute("rag.filter.category", categoria)

        try:
            if coleccion is None:
                raise RuntimeError("La colección de ChromaDB está vacía: ejecute python -m proyecto.construir_indice")
            embedding = await cliente_embeddings.get_embeddings([pregunta])
            parametros = {
                "query_embeddings": [embedding[0].vector],
                "n_results": min(top_k, coleccion.count()),
                "include": ["documents", "metadatas", "distances"],
            }
            if categoria is not None:
                parametros["where"] = {"categoria": categoria}

            resultados = coleccion.query(**parametros)
            fragmentos = [
                {"id": id_chunk, "text": texto, "metadata": metadatos or {}, "distancia": distancia}
                for id_chunk, texto, metadatos, distancia in zip(
                    resultados["ids"][0], resultados["documents"][0],
                    resultados["metadatas"][0], resultados["distances"][0],
                )
            ]

            similitudes = [1 - f["distancia"] for f in fragmentos]
            span.set_attribute("rag.retrieval.results_count", len(fragmentos))
            span.set_attribute("rag.chunks.ids", [f["id"] for f in fragmentos])
            span.set_attribute("rag.chunks.distances", [round(f["distancia"], 4) for f in fragmentos])
            span.set_attribute("rag.chunks.similarities", [round(s, 4) for s in similitudes])
            span.set_attribute("rag.chunks.sources", [str(f["metadata"].get("fuente", "sin_fuente")) for f in fragmentos])
            span.set_attribute("rag.chunks.sections", [str(f["metadata"].get("seccion", "")) for f in fragmentos])
            span.set_attribute("rag.chunks.content", [f["text"][:600] for f in fragmentos])
            if similitudes:
                span.set_attribute("rag.retrieval.similarity.average", round(sum(similitudes) / len(similitudes), 4))
                span.set_attribute("rag.retrieval.similarity.max", round(max(similitudes), 4))
            span.set_attribute("rag.retrieval.status", "success")
            for f, s in zip(fragmentos, similitudes):
                f["similitud"] = round(s, 4)
            return fragmentos

        except Exception as exc:
            registrar_error(span, exc, "rag.retrieval.status")
            raise

        finally:
            span.set_attribute("rag.retrieval.duration_ms", round((time.perf_counter() - inicio) * 1000, 2))
