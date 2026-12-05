# Importa os submódulos para registrar todas as tabelas no `metadata` (create_all).
# Não reexporta as Tables: `models.deliveries` precisa continuar sendo o módulo, não a Table.
from . import addresses, deliveries, external_requests, occurrences, summaries, sync_state
from .metadata import metadata

__all__ = [
    "addresses",
    "deliveries",
    "external_requests",
    "metadata",
    "occurrences",
    "summaries",
    "sync_state",
]
