from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .common import BrtDatetime, BrtDatetimeInput, PageParams
from .occurrences import LatestOccurrenceOut, OccurrenceOut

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


def _upper(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


def _text(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


# Os tamanhos são os das colunas (plano 2.2); o CRUD valida com rigor, a sincronização não
TrackingCodeIn = Annotated[
    str,
    BeforeValidator(_upper),
    StringConstraints(min_length=4, max_length=20, pattern=r"^[A-Z0-9]+$"),
]
Uf = Annotated[
    Literal[
        "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA",
        "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
    ],
    BeforeValidator(_upper),
]  # fmt: skip


class RecipientIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Annotated[str, _text(120)]
    cidade: Annotated[str, _text(80)]
    uf: Uf


class OriginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cidade: Annotated[str, _text(80)]
    uf: Uf


class DeliveryUpdate(BaseModel):
    """Entrada do PUT (CRUD): substitui todos os campos; o código vem na rota."""

    model_config = ConfigDict(extra="forbid")

    nota_fiscal: Annotated[str, _text(20)]
    pedido_cliente: Annotated[str, _text(30)]
    destinatario: RecipientIn
    origem: OriginIn
    peso_kg: float = Field(gt=0, lt=100_000_000)
    volumes: int = Field(ge=1, le=10_000)
    valor_mercadoria: float = Field(gt=0, lt=10_000_000_000)
    valor_frete: float = Field(ge=0, lt=10_000_000_000)
    status: DeliveryStatus
    previsao_entrega: date
    entregue_em: BrtDatetimeInput | None = Field(
        None, description="Obrigatório com status entregue; vazio nos demais (como na API externa)"
    )

    @model_validator(mode="after")
    def delivered_at_matches_status(self) -> Self:
        if self.status == "entregue" and self.entregue_em is None:
            raise ValueError("entregue_em é obrigatório quando o status é entregue")
        if self.status != "entregue" and self.entregue_em is not None:
            raise ValueError("entregue_em só pode ser preenchido quando o status é entregue")
        return self


class TrackingCodeField(BaseModel):
    codigo_rastreio: TrackingCodeIn


class DeliveryCreate(DeliveryUpdate, TrackingCodeField):
    """Entrada do POST (CRUD). criado_em e atualizado_em são gravados pelo servidor."""

    # A herança dupla põe o codigo_rastreio primeiro no Swagger (o Pydantic segue o MRO invertido)
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "codigo_rastreio": "RCTESTE00001",
                    "nota_fiscal": "123456",
                    "pedido_cliente": "PED-123456",
                    "destinatario": {"nome": "Mercado Bom Preço", "cidade": "Jundiaí", "uf": "SP"},
                    "origem": {"cidade": "Campinas", "uf": "SP"},
                    "peso_kg": 12.5,
                    "volumes": 2,
                    "valor_mercadoria": 1500.0,
                    "valor_frete": 85.9,
                    "status": "aguardando_coleta",
                    "previsao_entrega": "2026-12-10",
                    "entregue_em": None,
                }
            ]
        },
    )


class RecipientOut(BaseModel):
    nome: str | None
    cidade: str
    uf: str


class OriginOut(BaseModel):
    cidade: str
    uf: str


class DeliveryOut(BaseModel):
    codigo_rastreio: str
    nota_fiscal: str | None
    pedido_cliente: str | None
    destinatario: RecipientOut
    origem: OriginOut
    peso_kg: float | None
    volumes: int | None
    valor_mercadoria: float | None
    valor_frete: float | None
    # Texto livre, como chega da API externa: um status novo lá fora não quebra a resposta
    status: str
    previsao_entrega: date | None
    entregue_em: BrtDatetime | None
    criado_em: BrtDatetime
    atualizado_em: BrtDatetime
    historico_em: BrtDatetime | None = Field(
        description="Quando o histórico completo foi buscado; nulo se ainda não foi"
    )
    ultima_ocorrencia: LatestOccurrenceOut | None


class DeliveryDetailOut(DeliveryOut):
    historico_pendente: bool = Field(
        description="true se o histórico ainda não foi buscado ou ficou desatualizado; "
        "as ocorrências podem estar incompletas"
    )
    ocorrencias: list[OccurrenceOut]


class DeliveryPage(BaseModel):
    itens: list[DeliveryOut]
    pagina: int
    por_pagina: int
    total: int
    total_paginas: int
    sincronizado_em: BrtDatetime | None = Field(
        description="Horário do último ciclo do monitoramento bem-sucedido"
    )
