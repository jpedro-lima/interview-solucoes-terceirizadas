from datetime import timedelta, timezone
from typing import Annotated

from pydantic import BeforeValidator, Field, SecretStr
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

BRT = timezone(timedelta(hours=-3))
FIELD_ENV_PREFIX = "RC_CAMPO_"


def _split_names(value: object) -> object:
    if isinstance(value, str):
        return tuple(name.strip() for name in value.split(",") if name.strip())
    return value


# No .env: nomes separados por vírgula; se a resposta trouxer mais de um, vale o primeiro
AcceptedNames = Annotated[
    tuple[str, ...], NoDecode, BeforeValidator(_split_names), Field(min_length=1)
]


class Settings(BaseSettings):
    """Variáveis de ambiente; no Docker, o compose as carrega do .env da raiz."""

    rc_base_url: str
    rc_login: str
    rc_password: SecretStr
    rc_client: str
    rc_timeout_seconds: float = 15
    rc_requests_per_minute: int = 38
    rc_max_attempts: int = 3

    sync_interval_seconds: float = 30
    sync_margin_seconds: int = 120
    sync_on_demand_wait_seconds: float = 5

    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_host: str = "db"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=5432,
            database=self.postgres_db,
        )


class FieldNames(BaseSettings):
    """Nomes aceitos para cada item obrigatório da API externa (RC_CAMPO_<ITEM> no .env).

    Se a API renomear um item, basta acrescentar o nome novo na variável e recriar o container.
    """

    model_config = SettingsConfigDict(env_prefix=FIELD_ENV_PREFIX)

    codigo_rastreio: AcceptedNames = ("codigo_rastreio",)
    nota_fiscal: AcceptedNames = ("nota_fiscal",)
    pedido_cliente: AcceptedNames = ("pedido_cliente",)
    destinatario: AcceptedNames = ("destinatario",)
    destinatario_nome: AcceptedNames = ("razao_social", "nome")
    destinatario_cidade: AcceptedNames = ("cidade",)
    destinatario_uf: AcceptedNames = ("uf",)
    origem: AcceptedNames = ("origem",)
    origem_cidade: AcceptedNames = ("cidade",)
    origem_uf: AcceptedNames = ("uf",)
    peso_kg: AcceptedNames = ("peso_kg",)
    volumes: AcceptedNames = ("volumes",)
    valor_mercadoria: AcceptedNames = ("valor_mercadoria",)
    valor_frete: AcceptedNames = ("valor_frete",)
    status: AcceptedNames = ("status",)
    previsao_entrega: AcceptedNames = ("previsao", "previsao_entrega")
    entregue_em: AcceptedNames = ("entregue_em",)
    criado_em: AcceptedNames = ("criado_em",)
    atualizado_em: AcceptedNames = ("atualizado_em",)
    ocorrencias: AcceptedNames = ("ocorrencias",)
    ocorrencia_tipo: AcceptedNames = ("tipo",)
    ocorrencia_descricao: AcceptedNames = ("descricao",)
    ocorrencia_local: AcceptedNames = ("local",)
    ocorrencia_ocorrido_em: AcceptedNames = ("ocorrido_em",)


settings = Settings()
field_names = FieldNames()
