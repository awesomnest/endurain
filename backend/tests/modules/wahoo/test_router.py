"""Route and HTTP contract tests for the Wahoo Cloud API endpoints."""

import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from tests._helpers.auth import MOCK_USER_ID

import core.cryptography as core_cryptography
import core.database as core_database
import core.dependencies as core_dependencies
import core.exceptions as core_exceptions
import core.job_status as core_job_status
import modules.activities.activity_ingestion.schema as activity_ingestion_schema
import modules.auth.dependencies as auth_dependencies
import modules.wahoo.client_service as wahoo_client_service
import modules.wahoo.contracts as wahoo_contracts
import modules.wahoo.crud as wahoo_crud
import modules.wahoo.router as wahoo_router
import modules.wahoo.service as wahoo_service

_JOB_ID = uuid.UUID("a7000000-0000-4000-8000-000000000099")


def _build_test_client(sqlite_session_factory: sessionmaker[Session]) -> TestClient:
    app = FastAPI()
    core_exceptions.register_exception_handlers(app)
    app.include_router(wahoo_router.router, prefix="/api/v1/wahoo")

    # Register a stub job route so core_location.set_job_location can resolve url_for("read_job", ...).
    @app.get("/api/v1/jobs/{job_id}", name=core_job_status.JOB_ROUTE)
    def _stub_read_job(job_id: str) -> dict[str, str]:
        return {"id": job_id}

    def _override_db():
        with sqlite_session_factory() as db:
            yield db

    app.dependency_overrides[core_database.get_db] = _override_db
    app.dependency_overrides[auth_dependencies.get_current_user_id] = lambda: MOCK_USER_ID
    app.dependency_overrides[auth_dependencies.check_scopes] = lambda: None
    app.dependency_overrides[core_dependencies.get_storage] = lambda: MagicMock()
    return TestClient(app)


def _routes():
    return {(route.path, tuple(sorted(route.methods))): route for route in wahoo_router.router.routes}


def _scopes(route) -> set[str]:
    return {
        scope
        for dependency in route.dependant.dependencies
        if dependency.call is wahoo_router.auth_dependencies.check_scopes
        for scope in dependency.own_oauth_scopes or []
    }


class TestRouteMetadata:
    @pytest.mark.parametrize(
        ("path", "method", "scope"),
        [
            ("/status", "GET", "account:integrations"),
            ("/client", "PUT", "account:integrations"),
            ("/state", "POST", "account:integrations"),
            ("/link", "POST", "account:integrations"),
            ("/activities", "POST", "activities:write"),
            ("/unlink", "POST", "account:integrations"),
        ],
    )
    def test_every_route_declares_expected_scope(self, path: str, method: str, scope: str):
        route = _routes()[(path, (method,))]
        assert scope in _scopes(route)


class TestWahooRouterFlow:
    def test_status_and_client_credentials_with_etag_concurrency(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ):
        client = _build_test_client(sqlite_session_factory)

        # Initial status: unconfigured, version 0.
        resp = client.get("/api/v1/wahoo/status")
        assert resp.status_code == 200
        assert resp.headers["ETag"] == '"0"'
        assert resp.json() == {
            "client_configured": False,
            "linked": False,
            "wahoo_user_id": None,
            "last_synced_at": None,
            "version": 0,
        }

        # Missing If-Match is refused with 428.
        missing_if_match = client.put(
            "/api/v1/wahoo/client",
            json={"client_id": "cid-1", "client_secret": "csec-1"},
        )
        assert missing_if_match.status_code == 428

        # Stale If-Match is refused with 412.
        stale = client.put(
            "/api/v1/wahoo/client",
            headers={"If-Match": '"99"'},
            json={"client_id": "cid-1", "client_secret": "csec-1"},
        )
        assert stale.status_code == 412

        # Initial PUT with If-Match: "0" stores encrypted credentials and sets version 1.
        created = client.put(
            "/api/v1/wahoo/client",
            headers={"If-Match": '"0"'},
            json={"client_id": "cid-1", "client_secret": "csec-1"},
        )
        assert created.status_code == 200
        assert created.headers["ETag"] == '"1"'
        assert created.json()["client_configured"] is True
        assert created.json()["linked"] is False
        assert created.json()["version"] == 1

        # Stored secrets are encrypted at rest.
        with sqlite_session_factory() as db:
            stored = wahoo_crud.get_connection_by_user_id(MOCK_USER_ID, db)
            assert stored is not None
            assert stored.client_id != "cid-1"
            assert stored.client_secret != "csec-1"
            assert core_cryptography.decrypt_token_fernet(stored.client_id) == "cid-1"
            assert core_cryptography.decrypt_token_fernet(stored.client_secret) == "csec-1"

        # Update with matching ETag bumps version to 2.
        updated = client.put(
            "/api/v1/wahoo/client",
            headers={"If-Match": '"1"'},
            json={"client_id": "cid-2", "client_secret": "csec-2"},
        )
        assert updated.status_code == 200
        assert updated.headers["ETag"] == '"2"'
        assert updated.json()["version"] == 2

    def test_state_link_and_unlink_end_to_end(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ):
        client = _build_test_client(sqlite_session_factory)
        redirect_uri = "https://endurain.example.com/wahoo/callback"

        # State before client setup returns 424 DependencyFailedError.
        before_client = client.post("/api/v1/wahoo/state", json={"redirect_uri": redirect_uri})
        assert before_client.status_code == 424

        # Unsafe redirect_uri is rejected with 422.
        bad_redirect = client.post("/api/v1/wahoo/state", json={"redirect_uri": "javascript:alert(1)"})
        assert bad_redirect.status_code == 422

        # Configure client credentials.
        put_resp = client.put(
            "/api/v1/wahoo/client",
            headers={"If-Match": '"0"'},
            json={"client_id": "wahoo-cid", "client_secret": "wahoo-csec"},
        )
        assert put_resp.status_code == 200

        # Issue OAuth state.
        state_resp = client.post("/api/v1/wahoo/state", json={"redirect_uri": redirect_uri})
        assert state_resp.status_code == 201
        state_body = state_resp.json()
        state = state_body["state"]
        assert len(state) >= 32
        assert "https://api.wahooligan.com/oauth/authorize?" in state_body["authorize_url"]
        assert "user_read+workouts_read+offline_data" in state_body["authorize_url"]

        # Link account with valid state.
        token_payload = wahoo_contracts.WahooTokenPayload(
            access_token="wahoo-acc-1",
            refresh_token="wahoo-ref-1",
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
        user_profile = wahoo_contracts.WahooUserProfile(wahoo_user_id="777123")
        with (
            patch.object(wahoo_client_service, "exchange_code", return_value=token_payload) as exchange_mock,
            patch.object(wahoo_client_service, "get_authenticated_user", return_value=user_profile),
        ):
            link_resp = client.post(
                "/api/v1/wahoo/link",
                json={"code": "auth-code-xyz", "state": state, "redirect_uri": redirect_uri},
            )

        assert link_resp.status_code == 200
        assert "ETag" in link_resp.headers
        assert link_resp.json()["linked"] is True
        assert link_resp.json()["wahoo_user_id"] == "777123"
        exchange_mock.assert_called_once_with("wahoo-cid", "wahoo-csec", "auth-code-xyz", redirect_uri)

        # Replaying the consumed state is refused with 400.
        replay_resp = client.post(
            "/api/v1/wahoo/link",
            json={"code": "auth-code-xyz", "state": state, "redirect_uri": redirect_uri},
        )
        assert replay_resp.status_code == 400

        # Unlink revokes permissions best-effort (even if upstream errors) and clears tokens.
        with patch.object(
            wahoo_client_service,
            "revoke_permissions",
            side_effect=core_exceptions.UpstreamError("wahoo down"),
        ) as revoke_mock:
            unlink_resp = client.post("/api/v1/wahoo/unlink")

        assert unlink_resp.status_code == 204
        revoke_mock.assert_called_once_with("wahoo-acc-1")

        # Status shows client still configured, tokens cleared.
        status_after = client.get("/api/v1/wahoo/status")
        assert status_after.status_code == 200
        assert status_after.json()["client_configured"] is True
        assert status_after.json()["linked"] is False
        assert status_after.json()["wahoo_user_id"] is None

    def test_activities_sync_queues_job_and_rejects_reversed_range(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ):
        client = _build_test_client(sqlite_session_factory)

        # Reversed range -> 422.
        reversed_resp = client.post(
            "/api/v1/wahoo/activities",
            params={"start_date": "2026-06-10", "end_date": "2026-06-01"},
        )
        assert reversed_resp.status_code == 422

        now = datetime.now(UTC)
        fake_job = activity_ingestion_schema.ActivityIngestionJobRead(
            id=_JOB_ID,
            kind="activity_refresh",
            status=core_job_status.JobState.QUEUED,
            error_code=None,
            created_at=now,
            updated_at=now,
            finished_at=None,
        )
        with patch.object(
            wahoo_service.activity_ingestion_integration,
            "request_range_sync",
            return_value=fake_job,
        ) as range_mock:
            resp = client.post(
                "/api/v1/wahoo/activities",
                params={"start_date": "2026-06-01", "end_date": "2026-06-05"},
            )

        assert resp.status_code == 202
        assert resp.json()["id"] == str(_JOB_ID)
        assert resp.headers["Content-Location"] == f"/api/v1/jobs/{_JOB_ID}"
        assert int(resp.headers["Retry-After"]) >= 1
        assert range_mock.call_args.args[:4] == ("wahoo", MOCK_USER_ID, date(2026, 6, 1), date(2026, 6, 5))

    def test_state_mobile_handoff_prefixes_state_and_links(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ):
        client = _build_test_client(sqlite_session_factory)
        redirect_uri = "https://endurain.example.com/wahoo/callback"

        put_resp = client.put(
            "/api/v1/wahoo/client",
            headers={"If-Match": '"0"'},
            json={"client_id": "wahoo-cid", "client_secret": "wahoo-csec"},
        )
        assert put_resp.status_code == 200

        # Default (web) state has no mob. prefix
        web_state_resp = client.post("/api/v1/wahoo/state", json={"redirect_uri": redirect_uri})
        assert web_state_resp.status_code == 201
        assert not web_state_resp.json()["state"].startswith("mob.")

        # mobile_handoff=True prefixes state with mob. and embeds it in authorize_url
        mob_state_resp = client.post(
            "/api/v1/wahoo/state",
            json={"redirect_uri": redirect_uri, "mobile_handoff": True},
        )
        assert mob_state_resp.status_code == 201
        mob_body = mob_state_resp.json()
        mob_state = mob_body["state"]
        assert mob_state.startswith("mob.")
        assert 32 <= len(mob_state) <= 128
        assert f"state={mob_state}" in mob_body["authorize_url"]

        # Link succeeds with the mob.-prefixed state
        token_payload = wahoo_contracts.WahooTokenPayload(
            access_token="wahoo-acc-mob",
            refresh_token="wahoo-ref-mob",
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
        user_profile = wahoo_contracts.WahooUserProfile(wahoo_user_id="888456")
        with (
            patch.object(wahoo_client_service, "exchange_code", return_value=token_payload),
            patch.object(wahoo_client_service, "get_authenticated_user", return_value=user_profile),
        ):
            link_resp = client.post(
                "/api/v1/wahoo/link",
                json={"code": "auth-code-mob", "state": mob_state, "redirect_uri": redirect_uri},
            )
        assert link_resp.status_code == 200
        assert link_resp.json()["linked"] is True
        assert link_resp.json()["wahoo_user_id"] == "888456"
