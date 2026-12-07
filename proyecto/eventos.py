"""Canal de eventos del turno: las Tools y el RAG publican aquí lo que hacen para mostrarlo en vivo en la interfaz."""

import asyncio
import contextvars
from dataclasses import dataclass, field


@dataclass
class CanalTurno:
    loop: asyncio.AbstractEventLoop
    cola: asyncio.Queue = field(default_factory=asyncio.Queue)
    tools: list = field(default_factory=list)   # nombres de Tools ejecutadas en el turno
    fuentes: list = field(default_factory=list)  # fragmentos citables recuperados por el RAG

    def publicar(self, tipo: str, **datos) -> None:
        # Las Tools síncronas pueden ejecutarse en otro hilo: se encola de forma segura
        self.loop.call_soon_threadsafe(self.cola.put_nowait, {"tipo": tipo, **datos})


canal_actual: contextvars.ContextVar[CanalTurno | None] = contextvars.ContextVar("canal_actual", default=None)


def publicar(tipo: str, **datos) -> None:
    canal = canal_actual.get()
    if canal is not None:
        canal.publicar(tipo, **datos)
