from typing import Annotated, cast

from fastapi import Depends, Request

from ..services.sync.orchestrator import SyncOrchestrator


def get_orchestrator(request: Request) -> SyncOrchestrator:
    # Criado no lifespan do main.py; um só por processo (uvicorn com 1 worker)
    return cast(SyncOrchestrator, request.app.state.orchestrator)


Orchestrator = Annotated[SyncOrchestrator, Depends(get_orchestrator)]
