from fastapi import APIRouter

from ..database import Connection
from ..models import summaries
from ..schemas.summary import SummaryOut

router = APIRouter(tags=["painel"])


@router.get("/painel/resumo")
async def get_summary(conn: Connection) -> SummaryOut:
    row = await summaries.get_summary(conn)
    if row is None:
        return SummaryOut()
    return SummaryOut.model_validate({**row["dados"], "sincronizado_em": row["sincronizado_em"]})
