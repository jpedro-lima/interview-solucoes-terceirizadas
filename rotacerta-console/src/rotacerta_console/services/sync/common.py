from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from ...config import BRT
from ...database import engine
from ...models import deliveries
from ...models.deliveries import UpsertOutcome
from ..rotacerta.schemas import Delivery

PAGE_SIZE = 50


def api_datetime(value: datetime) -> str:
    return value.astimezone(BRT).isoformat(timespec="seconds")


@dataclass
class UpsertCounts:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0

    def add(self, outcome: UpsertOutcome) -> None:
        if outcome is UpsertOutcome.INSERTED:
            self.inserted += 1
        elif outcome is UpsertOutcome.UPDATED:
            self.updated += 1
        else:
            self.unchanged += 1

    def __str__(self) -> str:
        return f"+{self.inserted} novas · {self.updated} atualizadas · {self.unchanged} sem mudança"


async def save_deliveries(items: Sequence[Delivery], counts: UpsertCounts) -> None:
    # Uma transação curta por entrega. Com uma transação por página, a carga inicial e o
    # monitoramento gravando juntos travavam os mesmos endereços em ordens diferentes
    # (deadlock). O upsert é idempotente: se cair no meio, a página é relida sem perda
    for item in items:
        async with engine.begin() as conn:
            counts.add(await deliveries.upsert_delivery(conn, item.model_dump()))
