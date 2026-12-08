from fastapi import APIRouter

from ..database import Connection
from ..models import deliveries, sync_state
from ..schemas.sync import SyncOut, SyncTriggerOut
from ..services.sync.orchestrator import SyncStatus
from .dependencies import Orchestrator
from .errors import ApiError, error_responses

router = APIRouter(tags=["sincronização"])


@router.get("/sincronizacao")
async def get_sync(conn: Connection, orchestrator: Orchestrator) -> SyncOut:
    state = await sync_state.get_state(conn)
    pending, total = await deliveries.count_history(conn)
    gate = orchestrator.gate
    counts = orchestrator.last_cycle.counts if orchestrator.last_cycle else None
    last_cycle_at = state["monitoramento_ultimo_ciclo_em"] if state else None
    return SyncOut.model_validate(
        {
            "estado": gate.status.value,
            "erro": gate.error
            and {"erro": gate.error.code, "mensagem": str(gate.error), "desde": gate.since},
            "carga_inicial": {
                "cursor": state["carga_inicial_cursor"] if state else None,
                "concluida": bool(state and state["carga_inicial_concluida"]),
            },
            "monitoramento": {
                "cursor": state["monitoramento_cursor"] if state else None,
                "ultimo_ciclo_em": last_cycle_at,
                "novas": counts and counts.inserted,
                "atualizadas": counts and counts.updated,
                "sem_mudanca": counts and counts.unchanged,
            },
            "historico": {"pendentes": pending, "total": total},
            "formato": orchestrator.format_reports,
            "sincronizado_em": last_cycle_at,
            "erros_recentes": [
                {"tarefa": error.task, "mensagem": error.message, "em": error.at}
                for error in orchestrator.recent_errors
            ],
        }
    )


@router.post("/sincronizacao", status_code=202, responses=error_responses(503))
async def trigger_sync(orchestrator: Orchestrator) -> SyncTriggerOut:
    gate = orchestrator.gate
    if gate.status is SyncStatus.LOCKED:
        raise ApiError(
            503,
            "sincronizacao_travada",
            f"A sincronização está travada por erro de configuração ({gate.error}). "
            "Corrija o .env e suba a API de novo.",
        )
    return SyncTriggerOut(iniciado=orchestrator.trigger_cycle())
