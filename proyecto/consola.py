"""Chat por consola contra el mismo agente de la API (útil como plan B de la demo).

Uso:  python -m proyecto.consola [--modo previo]
"""

import asyncio
import sys

from . import telemetry


async def main(modo_rag: str) -> None:
    telemetry.iniciar()
    from .agente import ejecutar_turno, nueva_sesion

    sesion = nueva_sesion(modo_rag)
    print(f"Asistente de Reclamos (RAG: {modo_rag}). Escribe 'salir' para terminar, 'nueva' para reiniciar.\n")
    while True:
        try:
            pregunta = input("Cliente  > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not pregunta:
            continue
        if pregunta.lower() == "salir":
            break
        if pregunta.lower() == "nueva":
            sesion = nueva_sesion(modo_rag)
            print("— Conversación nueva —\n")
            continue
        r = await ejecutar_turno(pregunta, sesion, modo_rag=modo_rag, streaming=False)
        print(f"Asistente> {r['respuesta']}")
        print(f"           tools={r['tools'] or '-'} | {r['latencia_ms']:,.0f} ms | tokens={r['tokens'].get('total')} "
              f"| costo=${r['costo_usd']} | trace={r['trace_id']}\n")
    telemetry.forzar_envio()


if __name__ == "__main__":
    asyncio.run(main("previo" if "previo" in sys.argv else "tool"))
