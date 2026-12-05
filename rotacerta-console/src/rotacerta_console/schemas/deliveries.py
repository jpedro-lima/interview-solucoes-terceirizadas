from typing import Literal

from pydantic import Field, field_validator

from .common import BrtDatetimeInput, PageParams

DeliveryStatus = Literal[
    "aguardando_coleta",
    "coletada",
    "em_transferencia",
    "em_rota_entrega",
    "entregue",
    "ocorrencia",
    "devolvida",
    "cancelada",
]

DeliveryOrder = Literal["-criado_em", "criado_em", "-atualizado_em", "atualizado_em"]


class DeliveryFilters(PageParams):
    busca: str | None = Field(
        None,
        description="Código, nota fiscal, pedido, destinatário ou cidade (destino e origem)",
    )
    status: DeliveryStatus | None = Field(None, description="Sem status, traz todos")
    uf_destino: str | None = Field(None, pattern=r"^[A-Za-z]{2}$")
    atualizado_desde: BrtDatetimeInput | None = Field(
        None, description="ISO 8601; sem fuso, vale o horário de Brasília"
    )
    ordenar: DeliveryOrder = "-criado_em"

    @field_validator("busca")
    @classmethod
    def blank_search_is_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None
