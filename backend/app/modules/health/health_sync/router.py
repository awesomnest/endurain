"""FastAPI router for direct Wear OS batch health synchronization."""

from fastapi import APIRouter, Request, Security

import core.dependencies as core_dependencies
import core.rate_limit as core_rate_limit
import modules.auth.dependencies as auth_dependencies
import modules.health.health_sync.schema as health_sync_schema
import modules.health.health_sync.service as health_sync_service

router = APIRouter()


@router.post(
    "/batch",
    response_model=health_sync_schema.HealthSyncBatchResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["health:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def sync_health_batch(
    request: Request,
    payload: health_sync_schema.HealthSyncBatchRequest,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> health_sync_schema.HealthSyncBatchResponse:
    """Upsert a batch of daily health records synced from the Wear OS watch or phone companion."""
    return health_sync_service.sync_health_batch(token_user_id, payload, db)
