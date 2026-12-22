"""Organization-aware API key authentication middleware."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from ultron.orgs.models import ApiKeyScope, verify_api_key
from ultron.orgs.store import OrganizationStore
from ultron.orgs.routes import get_store

logger = logging.getLogger(__name__)


class OrgAuthMiddleware(BaseHTTPMiddleware):
    """API key authentication with organization context.

    Extends the base AuthMiddleware to support organization-scoped API keys.
    """

    def __init__(self, app, api_key: str = "") -> None:
        super().__init__(app)
        self._api_key = api_key
        self._store = get_store()

    async def dispatch(self, request: Request, call_next):
        # Skip for health checks and static files
        if request.url.path in ("/health", "/metrics", "/openapi.json", "/docs", "/redoc"):
            return await call_next(request)

        # Skip CORS preflights
        if self._is_cors_preflight(request):
            return await call_next(request)

        # Check for API key auth
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            api_key = auth[7:]
            org_id, key_info = self._validate_api_key(api_key)
            if org_id and key_info:
                request.state.org_id = org_id
                request.state.api_key_id = key_info["id"]
                request.state.api_key_scopes = key_info["scopes"]
                request.state.api_key_user_id = key_info["created_by"]
                return await call_next(request)

        # Check for org context header (for frontend)
        org_header = request.headers.get("X-Org-ID")
        if org_header:
            org = self._store.get_organization(org_header)
            if org:
                request.state.org_id = org.id

        # Fall back to base auth for non-org routes
        if self._requires_base_auth(request.url.path):
            if self._api_key and not auth.startswith("Bearer "):
                return Response(
                    content='{"detail": "Missing Authorization header"}',
                    status_code=401,
                    media_type="application/json",
                )
            if self._api_key:
                scheme, _, token = auth.partition(" ")
                if scheme.lower() != "bearer" or not self._verify_base_key(token):
                    return Response(
                        content='{"detail": "Invalid API key"}',
                        status_code=401,
                        media_type="application/json",
                    )

        return await call_next(request)

    def _validate_api_key(self, api_key: str) -> tuple[Optional[str], Optional[Dict]]:
        """Validate API key against all organizations.

        Returns (org_id, key_info) or (None, None)
        """
        # For performance, in production you'd index keys by prefix
        # For now, check recent organizations
        # This is a simplified version - in production use a dedicated key lookup table
        orgs = self._store.list_organizations_for_user("")  # Gets all orgs, not ideal
        for org in orgs:
            keys = self._store.list_api_keys(org.id)
            for key in keys:
                if key.revoked_at:
                    continue
                if key.expires_at and key.expires_at < time.time():
                    continue
                if verify_api_key(api_key, key.key_hash):
                    return org.id, {
                        "id": key.id,
                        "name": key.name,
                        "scopes": [s.value for s in key.scopes],
                        "created_by": key.created_by,
                    }
        return None, None

    def _verify_base_key(self, token: str) -> bool:
        """Verify base API key (for backward compatibility)."""
        import secrets
        try:
            return secrets.compare_digest(token.encode(), self._api_key.encode())
        except Exception:
            return False

    def _requires_base_auth(self, path: str) -> bool:
        """Check if path requires base API key auth."""
        return (
            path.startswith("/v1/")
            or path.startswith("/api/")
            or path == "/metrics"
            or path.startswith("/metrics/")
        )

    @staticmethod
    def _is_cors_preflight(request: Request) -> bool:
        return (
            request.method == "OPTIONS"
            and bool(request.headers.get("Origin"))
            and bool(request.headers.get("Access-Control-Request-Method"))
        )


def require_scope(required_scopes: List[ApiKeyScope]):
    """Dependency to require specific API key scopes."""
    async def check_scope(request: Request) -> bool:
        scopes = getattr(request.state, "api_key_scopes", [])
        if not scopes:
            raise HTTPException(status_code=401, detail="API key required")
        if ApiKeyScope.ALL in scopes:
            return True
        for required in required_scopes:
            if required not in scopes:
                raise HTTPException(
                    status_code=403,
                    detail=f"Required scope: {required.value}",
                )
        return True
    return check_scope


def get_org_id(request: Request) -> Optional[str]:
    """Get organization ID from request state."""
    return getattr(request.state, "org_id", None)


def get_api_key_scopes(request: Request) -> List[ApiKeyScope]:
    """Get API key scopes from request state."""
    scopes = getattr(request.state, "api_key_scopes", [])
    return scopes