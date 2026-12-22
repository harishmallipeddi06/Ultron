"""OIDC/SSO authentication for Ultron Enterprise."""

from __future__ import annotations

import json
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx
from jose import jwt, jwk
from jose.exceptions import JWTError

from ultron.orgs.models import Organization, OrganizationTier

logger = logging.getLogger(__name__)


@dataclass
class OIDCProvider:
    """OIDC provider configuration."""
    name: str  # "google", "microsoft", "okta", "custom"
    display_name: str
    client_id: str
    client_secret: str
    issuer_url: str  # e.g., "https://accounts.google.com"
    scopes: List[str] = None  # Default: ["openid", "email", "profile"]
    authorize_endpoint: str = ""
    token_endpoint: str = ""
    userinfo_endpoint: str = ""
    jwks_uri: str = ""
    logout_endpoint: str = ""

    def __post_init__(self):
        if self.scopes is None:
            self.scopes = ["openid", "email", "profile"]
        # Auto-discover endpoints if not provided
        if not self.authorize_endpoint and self.issuer_url:
            self._discover_endpoints()

    def _discover_endpoints(self) -> None:
        """Fetch OIDC discovery document."""
        try:
            import httpx
            resp = httpx.get(f"{self.issuer_url.rstrip('/')}/.well-known/openid-configuration", timeout=10)
            if resp.status_code == 200:
                config = resp.json()
                self.authorize_endpoint = config.get("authorization_endpoint", "")
                self.token_endpoint = config.get("token_endpoint", "")
                self.userinfo_endpoint = config.get("userinfo_endpoint", "")
                self.jwks_uri = config.get("jwks_uri", "")
                self.logout_endpoint = config.get("end_session_endpoint", "")
        except Exception as e:
            logger.warning("OIDC discovery failed for %s: %s", self.name, e)


@dataclass
class OIDCTokens:
    """OIDC token response."""
    access_token: str
    id_token: str
    refresh_token: Optional[str]
    expires_in: int
    token_type: str
    scope: str


@dataclass
class OIDCUserInfo:
    """User info from OIDC provider."""
    sub: str  # Unique user identifier
    email: str
    email_verified: bool
    name: str
    given_name: Optional[str] = None
    family_name: Optional[str] = None
    picture: Optional[str] = None
    locale: Optional[str] = None
    hd: Optional[str] = None  # Hosted domain (Google Workspace)
    raw: Dict[str, Any] = None


class OIDCManager:
    """Manages OIDC providers and authentication flows."""

    def __init__(self) -> None:
        self._providers: Dict[str, OIDCProvider] = {}
        self._jwks_cache: Dict[str, Dict] = {}
        self._state_store: Dict[str, Dict] = {}  # In production, use Redis

    def register_provider(self, provider: OIDCProvider) -> None:
        """Register an OIDC provider."""
        self._providers[provider.name] = provider
        logger.info("Registered OIDC provider: %s", provider.name)

    def get_provider(self, name: str) -> Optional[OIDCProvider]:
        return self._providers.get(name)

    def list_providers(self) -> List[OIDCProvider]:
        return list(self._providers.values())

    def get_authorization_url(
        self,
        provider_name: str,
        redirect_uri: str,
        state: Optional[str] = None,
        nonce: Optional[str] = None,
        extra_params: Optional[Dict[str, str]] = None,
    ) -> tuple[str, str, str]:
        """Generate authorization URL for OIDC flow.

        Returns: (url, state, nonce)
        """
        provider = self.get_provider(provider_name)
        if not provider:
            raise ValueError(f"Unknown provider: {provider_name}")

        state = state or secrets.token_urlsafe(32)
        nonce = nonce or secrets.token_urlsafe(32)

        params = {
            "client_id": provider.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(provider.scopes),
            "state": state,
            "nonce": nonce,
            "access_type": "offline",  # Request refresh token
            "prompt": "consent",
        }
        if extra_params:
            params.update(extra_params)

        # Store state for validation
        self._state_store[state] = {
            "provider": provider_name,
            "redirect_uri": redirect_uri,
            "nonce": nonce,
            "created_at": time.time(),
        }

        url = f"{provider.authorize_endpoint}?{urlencode(params)}"
        return url, state, nonce

    def exchange_code(
        self,
        provider_name: str,
        code: str,
        redirect_uri: str,
        state: str,
    ) -> tuple[OIDCTokens, OIDCUserInfo]:
        """Exchange authorization code for tokens and user info."""
        provider = self.get_provider(provider_name)
        if not provider:
            raise ValueError(f"Unknown provider: {provider_name}")

        # Validate state
        stored = self._state_store.pop(state, None)
        if not stored or stored["provider"] != provider_name:
            raise ValueError("Invalid or expired state")
        if stored["redirect_uri"] != redirect_uri:
            raise ValueError("Redirect URI mismatch")

        # Exchange code for tokens
        token_data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": provider.client_id,
            "client_secret": provider.client_secret,
        }

        resp = httpx.post(provider.token_endpoint, data=token_data, timeout=30)
        resp.raise_for_status()
        token_json = resp.json()

        tokens = OIDCTokens(
            access_token=token_json["access_token"],
            id_token=token_json["id_token"],
            refresh_token=token_json.get("refresh_token"),
            expires_in=token_json.get("expires_in", 3600),
            token_type=token_json.get("token_type", "Bearer"),
            scope=token_json.get("scope", ""),
        )

        # Validate and decode ID token
        claims = self._validate_id_token(provider, tokens.id_token, stored["nonce"])

        # Fetch user info
        userinfo = self._fetch_userinfo(provider, tokens.access_token)

        return tokens, userinfo

    def _validate_id_token(self, provider: OIDCProvider, id_token: str, nonce: str) -> Dict[str, Any]:
        """Validate ID token signature and claims."""
        # Get JWKS
        jwks = self._get_jwks(provider)

        # Decode header to get kid
        header = jwt.get_unverified_header(id_token)
        kid = header.get("kid")
        if not kid:
            raise ValueError("ID token missing kid")

        # Find matching key
        key = None
        for k in jwks.get("keys", []):
            if k.get("kid") == kid:
                key = jwk.construct(k)
                break

        if not key:
            raise ValueError("No matching JWK found for kid")

        # Verify and decode
        claims = jwt.decode(
            id_token,
            key,
            algorithms=["RS256"],
            audience=provider.client_id,
            issuer=provider.issuer_url,
            options={"verify_at_hash": False},
        )

        # Validate nonce
        if claims.get("nonce") != nonce:
            raise ValueError("Nonce mismatch")

        return claims

    def _get_jwks(self, provider: OIDCProvider) -> Dict[str, Any]:
        """Get JWKS with caching."""
        if provider.jwks_uri in self._jwks_cache:
            cached = self._jwks_cache[provider.jwks_uri]
            if time.time() - cached["fetched_at"] < 3600:  # 1 hour cache
                return cached["jwks"]

        resp = httpx.get(provider.jwks_uri, timeout=10)
        resp.raise_for_status()
        jwks = resp.json()
        self._jwks_cache[provider.jwks_uri] = {
            "jwks": jwks,
            "fetched_at": time.time(),
        }
        return jwks

    def _fetch_userinfo(self, provider: OIDCProvider, access_token: str) -> OIDCUserInfo:
        """Fetch user info from provider."""
        resp = httpx.get(
            provider.userinfo_endpoint,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        return OIDCUserInfo(
            sub=data.get("sub", ""),
            email=data.get("email", ""),
            email_verified=data.get("email_verified", False),
            name=data.get("name", ""),
            given_name=data.get("given_name"),
            family_name=data.get("family_name"),
            picture=data.get("picture"),
            locale=data.get("locale"),
            hd=data.get("hd"),
            raw=data,
        )

    def refresh_access_token(self, provider_name: str, refresh_token: str) -> OIDCTokens:
        """Refresh access token using refresh token."""
        provider = self.get_provider(provider_name)
        if not provider:
            raise ValueError(f"Unknown provider: {provider_name}")

        resp = httpx.post(
            provider.token_endpoint,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": provider.client_id,
                "client_secret": provider.client_secret,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()

        return OIDCTokens(
            access_token=data["access_token"],
            id_token=data.get("id_token", ""),
            refresh_token=data.get("refresh_token"),
            expires_in=data.get("expires_in", 3600),
            token_type=data.get("token_type", "Bearer"),
            scope=data.get("scope", ""),
        )

    def get_logout_url(self, provider_name: str, post_logout_redirect_uri: str) -> Optional[str]:
        """Get provider logout URL."""
        provider = self.get_provider(provider_name)
        if not provider or not provider.logout_endpoint:
            return None

        params = {
            "post_logout_redirect_uri": post_logout_redirect_uri,
            "client_id": provider.client_id,
        }
        return f"{provider.logout_endpoint}?{urlencode(params)}"


# Pre-configured providers
def create_google_provider(client_id: str, client_secret: str) -> OIDCProvider:
    return OIDCProvider(
        name="google",
        display_name="Google",
        client_id=client_id,
        client_secret=client_secret,
        issuer_url="https://accounts.google.com",
        scopes=["openid", "email", "profile"],
    )


def create_microsoft_provider(client_id: str, client_secret: str, tenant: str = "common") -> OIDCProvider:
    return OIDCProvider(
        name="microsoft",
        display_name="Microsoft",
        client_id=client_id,
        client_secret=client_secret,
        issuer_url=f"https://login.microsoftonline.com/{tenant}/v2.0",
        scopes=["openid", "email", "profile", "User.Read"],
    )


def create_okta_provider(client_id: str, client_secret: str, domain: str) -> OIDCProvider:
    return OIDCProvider(
        name="okta",
        display_name="Okta",
        client_id=client_id,
        client_secret=client_secret,
        issuer_url=f"https://{domain}",
        scopes=["openid", "email", "profile"],
    )


def create_custom_provider(
    name: str,
    display_name: str,
    client_id: str,
    client_secret: str,
    issuer_url: str,
    scopes: List[str] = None,
) -> OIDCProvider:
    return OIDCProvider(
        name=name,
        display_name=display_name,
        client_id=client_id,
        client_secret=client_secret,
        issuer_url=issuer_url,
        scopes=scopes or ["openid", "email", "profile"],
    )


def load_providers_from_env() -> List[OIDCProvider]:
    """Load OIDC providers from environment variables.

    Expected format:
    OIDC_GOOGLE_CLIENT_ID, OIDC_GOOGLE_CLIENT_SECRET
    OIDC_MICROSOFT_CLIENT_ID, OIDC_MICROSOFT_CLIENT_SECRET, OIDC_MICROSOFT_TENANT
    OIDC_OKTA_CLIENT_ID, OIDC_OKTA_CLIENT_SECRET, OIDC_OKTA_DOMAIN
    OIDC_CUSTOM_{NAME}_CLIENT_ID, OIDC_CUSTOM_{NAME}_CLIENT_SECRET, OIDC_CUSTOM_{NAME}_ISSUER, OIDC_CUSTOM_{NAME}_SCOPES
    """
    providers = []

    # Google
    google_id = os.environ.get("OIDC_GOOGLE_CLIENT_ID")
    google_secret = os.environ.get("OIDC_GOOGLE_CLIENT_SECRET")
    if google_id and google_secret:
        providers.append(create_google_provider(google_id, google_secret))

    # Microsoft
    ms_id = os.environ.get("OIDC_MICROSOFT_CLIENT_ID")
    ms_secret = os.environ.get("OIDC_MICROSOFT_CLIENT_SECRET")
    ms_tenant = os.environ.get("OIDC_MICROSOFT_TENANT", "common")
    if ms_id and ms_secret:
        providers.append(create_microsoft_provider(ms_id, ms_secret, ms_tenant))

    # Okta
    okta_id = os.environ.get("OIDC_OKTA_CLIENT_ID")
    okta_secret = os.environ.get("OIDC_OKTA_CLIENT_SECRET")
    okta_domain = os.environ.get("OIDC_OKTA_DOMAIN")
    if okta_id and okta_secret and okta_domain:
        providers.append(create_okta_provider(okta_id, okta_secret, okta_domain))

    # Custom providers (scan for OIDC_CUSTOM_*_CLIENT_ID)
    for key in os.environ:
        if key.startswith("OIDC_CUSTOM_") and key.endswith("_CLIENT_ID"):
            prefix = key[:-10]  # Remove "_CLIENT_ID"
            name = prefix[12:].lower()  # Remove "OIDC_CUSTOM_"
            client_id = os.environ.get(key)
            client_secret = os.environ.get(f"{prefix}_CLIENT_SECRET")
            issuer = os.environ.get(f"{prefix}_ISSUER")
            scopes_str = os.environ.get(f"{prefix}_SCOPES", "")
            scopes = scopes_str.split(",") if scopes_str else None
            if client_id and client_secret and issuer:
                providers.append(create_custom_provider(name, name.title(), client_id, client_secret, issuer, scopes))

    return providers


import os  # Moved to bottom to avoid circular import issues