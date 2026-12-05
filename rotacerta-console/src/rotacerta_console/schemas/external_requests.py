from pydantic import Field

from ..models.external_requests import SyncTask
from .common import BrtDatetimeInput, PageParams


class ExternalRequestFilters(PageParams):
    sucesso: bool | None = None
    tarefa: SyncTask | None = None
    rota: str | None = Field(None, description="Ex.: /v2/entregas/{codigo}")
    status: int | None = Field(None, description="0 = timeout ou erro de rede")
    desde: BrtDatetimeInput | None = None
