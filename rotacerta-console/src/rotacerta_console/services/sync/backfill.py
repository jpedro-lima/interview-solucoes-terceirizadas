from ...config import BRT
from ...database import engine
from ...logger import log
from ...models import sync_state
from ..rotacerta.client import RotaCertaClient
from .common import PAGE_SIZE, UpsertCounts, api_datetime, save_deliveries


class Backfill:
    """Carga inicial: das entregas mais antigas até T0, uma página por passo (plano 1.3)."""

    def __init__(self, client: RotaCertaClient) -> None:
        self._client = client
        self._page = 1

    async def step(self) -> bool:
        """Lê e grava uma página. Devolve True quando a carga inicial termina."""
        async with engine.begin() as conn:
            state = await sync_state.get_or_create_state(conn)
        if state["carga_inicial_concluida"]:
            return True

        cursor = state["carga_inicial_cursor"]
        params: dict[str, str | int] = {
            "ordenar": "atualizado_em",
            "por_pagina": PAGE_SIZE,
            "pagina": self._page,
        }
        if cursor is not None:
            params["atualizado_desde"] = api_datetime(cursor)
        page = await self._client.list_deliveries("carga_inicial", params)

        new_cursor = page.itens[-1].atualizado_em if page.itens else (cursor or state["t0"])
        last_page = not page.itens or page.pagina >= page.total_paginas
        done = last_page or new_cursor >= state["t0"]
        counts = UpsertCounts()
        await save_deliveries(page.itens, counts)
        async with engine.begin() as conn:
            await sync_state.save_backfill_cursor(conn, new_cursor, done=done)

        stuck = cursor is not None and new_cursor <= cursor
        self._page = self._page + 1 if stuck else 1
        remaining = max(page.total - len(page.itens), 0)
        log.info(
            f"Carga inicial: {counts} · até {new_cursor.astimezone(BRT):%d/%m %H:%M:%S}"
            f" · restam {remaining}"
        )
        if done:
            log.info("Carga inicial concluída")
        return done
