from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from ..config import BRT


def assume_brt(value: datetime) -> datetime:
    return value.replace(tzinfo=BRT) if value.tzinfo is None else value


BrtDatetimeInput = Annotated[datetime, AfterValidator(assume_brt)]


def to_brt(value: datetime) -> datetime:
    return value.astimezone(BRT)


# Saída: o asyncpg devolve em UTC; a nossa API responde em -03:00, como a API externa
BrtDatetime = Annotated[datetime, AfterValidator(to_brt)]


class PageParams(BaseModel):
    pagina: int = Field(1, ge=1, description="Página, a partir de 1")
    por_pagina: int = Field(20, ge=1, le=100, description="Itens por página (máximo 100)")

    @property
    def offset(self) -> int:
        return (self.pagina - 1) * self.por_pagina
