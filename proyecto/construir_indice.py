"""Construye (o reconstruye) la colección ChromaDB a partir de los manuales en docs/.

Uso:  python -m proyecto.construir_indice [--forzar]
"""

import asyncio
import sys

from .rag import NOMBRE_COLECCION, chroma, construir_coleccion, obtener_coleccion


async def main(forzar: bool) -> None:
    existente = obtener_coleccion()
    if existente is not None and not forzar:
        print(f"La colección '{NOMBRE_COLECCION}' ya existe con {existente.count()} chunks. Use --forzar para rehacerla.")
        return
    if existente is not None:
        chroma.delete_collection(NOMBRE_COLECCION)
    col = await construir_coleccion()
    for categoria in ("manual_peru", "manual_argentina"):
        print(f"- {categoria}: {len(col.get(where={'categoria': categoria})['ids'])} chunks")
    print(f"Colección '{NOMBRE_COLECCION}' lista con {col.count()} chunks.")


if __name__ == "__main__":
    asyncio.run(main("--forzar" in sys.argv))
