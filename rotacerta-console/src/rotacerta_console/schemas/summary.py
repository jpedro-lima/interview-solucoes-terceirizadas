from datetime import date
from typing import get_args

from pydantic import BaseModel, Field

from .common import BrtDatetime
from .deliveries import DeliveryStatus


class DayCount(BaseModel):
    dia: date
    criadas: int
    entregues: int


class Indicators(BaseModel):
    pontualidade: float = Field(0, description="Fração de 0 a 1")
    em_transito: int = 0
    atrasadas: int = 0
    tempo_medio_dias: float = 0


def _zeroed_statuses() -> dict[str, int]:
    return dict.fromkeys(get_args(DeliveryStatus), 0)


class SummaryOut(BaseModel):
    """Cópia do /v2/painel/resumo externo. Sem cópia ainda, tudo zerado."""

    por_status: dict[str, int] = Field(default_factory=_zeroed_statuses)
    entregues_hoje: int = 0
    por_dia: list[DayCount] = Field(default_factory=list, description="Últimos 14 dias")
    indicadores: Indicators = Field(default_factory=Indicators)
    por_uf: dict[str, int] = Field(
        default_factory=dict, description="Só as entregas em trânsito, por UF de destino"
    )
    sincronizado_em: BrtDatetime | None = None
