from datetime import date, datetime

from pydantic import BaseModel, Field


class AuthSession(BaseModel):
    # Resposta de POST /auth/sessao e /auth/renovar; o refresh vem no cookie rc_rt
    access_token: str
    expira_em: datetime | None = None


class Recipient(BaseModel):
    nome: str
    cidade: str
    uf: str


class Origin(BaseModel):
    cidade: str
    uf: str


class Occurrence(BaseModel):
    tipo: str
    descricao: str | None = None
    local: str | None = None
    ocorrido_em: datetime


class Delivery(BaseModel):
    codigo_rastreio: str
    nota_fiscal: str | None = None
    pedido_cliente: str | None = None
    destinatario: Recipient
    origem: Origin
    peso_kg: float | None = None
    volumes: int | None = None
    valor_mercadoria: float | None = None
    valor_frete: float | None = None
    status: str
    previsao_entrega: date | None = None
    entregue_em: datetime | None = None
    criado_em: datetime
    atualizado_em: datetime
    ultima_ocorrencia: Occurrence | None = None


class DeliveryDetail(Delivery):
    ocorrencias: list[Occurrence] = Field(default_factory=list)


class DeliveryPage(BaseModel):
    itens: list[Delivery]
    pagina: int
    por_pagina: int
    total: int
    total_paginas: int
