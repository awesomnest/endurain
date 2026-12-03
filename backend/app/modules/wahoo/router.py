"""Wahoo Cloud API routes: status, client credentials, OAuth linking, activity sync, and unlinking."""

from datetime import date

from fastapi import APIRouter, Request, Response, Security, status

import core.date_range as core_date_range
import core.dependencies as core_dependencies
import core.etag as core_etag
import core.location as core_location
import core.rate_limit as core_rate_limit
import modules.activities.activity_ingestion.constants as activity_ingestion_constants
import modules.activities.activity_ingestion.schema as activity_ingestion_schema
import modules.auth.dependencies as auth_dependencies
import modules.wahoo.dependencies as wahoo_dependencies
import modules.wahoo.schema as wahoo_schema
import modules.wahoo.service as wahoo_service

router = APIRouter()


@router.get(
    "/status",
    response_model=wahoo_schema.WahooStatusRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account:integrations"])],
)
def wahoo_get_status(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
) -> wahoo_schema.WahooStatusRead:
    """Return whether Wahoo client credentials and an OAuth link are configured for the signed-in user."""
    status_read = wahoo_service.get_status(token_user_id, db)
    core_etag.set_etag(response, status_read.version)
    return status_read


@router.put(
    "/client",
    response_model=wahoo_schema.WahooStatusRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account:integrations"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def wahoo_set_client(
    request: Request,
    client: wahoo_schema.WahooClientCredentials,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
    if_match: core_dependencies.IfMatch,
) -> wahoo_schema.WahooStatusRead:
    """Store or replace the signed-in user's Wahoo API client ID and secret.

    Send the ``ETag`` received from the status read in ``If-Match`` (``"0"`` before first setup).
    """
    updated = wahoo_service.set_client(token_user_id, client, db, if_match=if_match)
    core_etag.set_etag(response, updated.version)
    return updated


@router.post(
    "/state",
    status_code=status.HTTP_201_CREATED,
    response_model=wahoo_schema.WahooStateResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account:integrations"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def wahoo_begin_state(
    request: Request,
    body: wahoo_schema.WahooStateRequest,
    token_user_id: auth_dependencies.CurrentUserId,
    oauth_states: wahoo_dependencies.WahooOAuthStateStoreDep,
    db: core_dependencies.DbSession,
) -> wahoo_schema.WahooStateResponse:
    """Issue a one-time OAuth state token and return the Wahoo authorization URL to start linking."""
    return wahoo_service.begin_state(token_user_id, body, oauth_states, db)


@router.post(
    "/link",
    response_model=wahoo_schema.WahooStatusRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account:integrations"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def wahoo_link(
    request: Request,
    body: wahoo_schema.WahooLinkRequest,
    token_user_id: auth_dependencies.CurrentUserId,
    oauth_states: wahoo_dependencies.WahooOAuthStateStoreDep,
    db: core_dependencies.DbSession,
    response: Response,
) -> wahoo_schema.WahooStatusRead:
    """Validate the one-time OAuth state, exchange the Wahoo authorization code, and store encrypted tokens."""
    linked = wahoo_service.link_account(token_user_id, body, oauth_states, db)
    core_etag.set_etag(response, linked.version)
    return linked


@router.post(
    "/activities",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=activity_ingestion_schema.ActivityIngestionJobRead,
    responses=core_location.ACCEPTED_RESPONSE,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.PROVIDER_SYNC)
def wahoo_retrieve_activities(
    request: Request,
    response: Response,
    start_date: date,
    end_date: date,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    storage: core_dependencies.Storage,
) -> activity_ingestion_schema.ActivityIngestionJobRead:
    """Queue a Wahoo activity sync over an explicit inclusive date range.

    Returns ``202`` with a background job handle; poll ``GET /jobs/{job_id}`` for the outcome.
    """
    core_date_range.refuse_reversed_range(start_date, end_date)
    job = wahoo_service.request_activities_sync(token_user_id, start_date, end_date, storage, db)
    core_location.set_job_location(response, request, job.id, activity_ingestion_constants.job_poll_seconds(job.kind))
    return job


@router.post(
    "/unlink",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account:integrations"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def wahoo_unlink(
    request: Request,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> None:
    """Revoke Wahoo permissions best-effort and clear stored OAuth tokens for the signed-in user."""
    wahoo_service.unlink_account(token_user_id, db)
