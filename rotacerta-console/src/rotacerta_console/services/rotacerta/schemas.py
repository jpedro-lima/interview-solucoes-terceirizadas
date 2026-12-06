from datetime import date, datetime
from typing import Any, get_args, get_origin

from pydantic import AliasChoices, BaseModel, Field
from pydantic.fields import FieldInfo

from ...config import FIELD_ENV_PREFIX, field_names


def _accepts(item: str) -> Any:
    # Item obrigatório: a chave tem que vir com um dos nomes de RC_CAMPO_<ITEM>; o valor pode ser
    # nulo onde o tipo permite. O model_dump devolve sempre o nome do atributo, então o resto do
    # sistema não percebe a troca de nome
    names = getattr(field_names, item)
    return Field(
        validation_alias=AliasChoices(*names),
        json_schema_extra={"env": f"{FIELD_ENV_PREFIX}{item.upper()}"},
    )


class AuthSession(BaseModel):
    # Resposta de POST /auth/sessao e /auth/renovar; o refresh vem no cookie rc_rt
    access_token: str
    expira_em: datetime | None = None


class Recipient(BaseModel):
    nome: str = _accepts("destinatario_nome")
    cidade: str = _accepts("destinatario_cidade")
    uf: str = _accepts("destinatario_uf")


class Origin(BaseModel):
    cidade: str = _accepts("origem_cidade")
    uf: str = _accepts("origem_uf")


class Occurrence(BaseModel):
    tipo: str = _accepts("ocorrencia_tipo")
    descricao: str | None = _accepts("ocorrencia_descricao")
    local: str | None = _accepts("ocorrencia_local")
    ocorrido_em: datetime = _accepts("ocorrencia_ocorrido_em")


class Delivery(BaseModel):
    codigo_rastreio: str = _accepts("codigo_rastreio")
    nota_fiscal: str | None = _accepts("nota_fiscal")
    pedido_cliente: str | None = _accepts("pedido_cliente")
    destinatario: Recipient = _accepts("destinatario")
    origem: Origin = _accepts("origem")
    peso_kg: float | None = _accepts("peso_kg")
    volumes: int | None = _accepts("volumes")
    valor_mercadoria: float | None = _accepts("valor_mercadoria")
    valor_frete: float | None = _accepts("valor_frete")
    status: str = _accepts("status")
    previsao_entrega: date | None = _accepts("previsao_entrega")
    entregue_em: datetime | None = _accepts("entregue_em")
    criado_em: datetime = _accepts("criado_em")
    atualizado_em: datetime = _accepts("atualizado_em")
    # Fora da lista de obrigatórios: se não vier, fica nulo
    ultima_ocorrencia: Occurrence | None = None


class DeliveryDetail(Delivery):
    ocorrencias: list[Occurrence] = _accepts("ocorrencias")


class DeliveryPage(BaseModel):
    itens: list[Delivery]
    pagina: int
    por_pagina: int
    total: int
    total_paginas: int


def format_report(schema: type[BaseModel], data: Any) -> dict[str, Any] | None:
    """Compara a resposta com o schema; None quando o formato é o esperado.

    - faltando: itens que não vieram com nenhum dos nomes aceitos;
    - novos: chaves que vieram e o schema não conhece (são ignoradas);
    - variaveis: para cada obrigatório faltando, a variável do .env e o valor atual dela.
    """
    missing: dict[str, FieldInfo] = {}
    new: set[str] = set()
    _compare(schema, data, "", missing, new)
    if not missing and not new:
        return None
    report: dict[str, Any] = {"faltando": sorted(missing), "novos": sorted(new)}
    variables = {
        env: ",".join(_accepted_names(path, info))
        for path, info in missing.items()
        if (env := _env_variable(info))
    }
    if variables:
        report["variaveis"] = dict(sorted(variables.items()))
    return report


def describe_report(report: dict[str, Any]) -> str:
    parts = [f"{key}: {', '.join(report[key])}" for key in ("faltando", "novos") if report[key]]
    parts += [
        f"edite {env} no .env (hoje: {names})" for env, names in report.get("variaveis", {}).items()
    ]
    return " · ".join(parts)


def _compare(
    schema: type[BaseModel],
    data: Any,
    prefix: str,
    missing: dict[str, FieldInfo],
    new: set[str],
) -> None:
    if not isinstance(data, dict):
        return
    known: set[str] = set()
    for name, info in schema.model_fields.items():
        names = _accepted_names(name, info)
        known.update(names)
        key = next((candidate for candidate in names if candidate in data), None)
        if key is None:
            missing[f"{prefix}{name}"] = info
            continue
        nested, many = _nested_schema(info.annotation)
        if nested is None:
            continue
        if many and isinstance(data[key], list):
            for element in data[key]:
                _compare(nested, element, f"{prefix}{name}[].", missing, new)
        else:
            _compare(nested, data[key], f"{prefix}{name}.", missing, new)
    new.update(f"{prefix}{key}" for key in data if key not in known)


def _accepted_names(name: str, info: FieldInfo) -> list[str]:
    alias = info.validation_alias
    if isinstance(alias, AliasChoices):
        return [choice for choice in alias.choices if isinstance(choice, str)]
    return [alias] if isinstance(alias, str) else [name]


def _env_variable(info: FieldInfo) -> str | None:
    extra = info.json_schema_extra
    env = extra.get("env") if isinstance(extra, dict) else None
    return env if isinstance(env, str) else None


def _nested_schema(annotation: Any) -> tuple[type[BaseModel] | None, bool]:
    # Recipient, Occurrence | None e list[Occurrence] viram (modelo, é_lista)
    many = get_origin(annotation) is list
    for candidate in (annotation, *get_args(annotation)):
        is_class = isinstance(candidate, type) and get_origin(candidate) is None
        if is_class and issubclass(candidate, BaseModel):
            return candidate, many
    return None, False
