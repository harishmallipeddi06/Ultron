"""Ultron Enterprise - Multi-tenant organizations, billing, and SSO."""

from __future__ import annotations

from ultron.orgs.models import (
    Organization,
    OrganizationMember,
    ApiKey,
    UsageRecord,
    Invitation,
    AuditLog,
    OrganizationTier,
    OrganizationRole,
    SubscriptionStatus,
    ApiKeyScope,
    TIER_LIMITS,
    TIER_PRICES,
    generate_api_key,
    verify_api_key,
)
from ultron.orgs.store import OrganizationStore
from ultron.orgs.routes import orgs_router, get_store
from ultron.orgs.auth import OrgAuthMiddleware, require_scope, get_org_id, get_api_key_scopes
from ultron.billing.stripe_client import (
    create_checkout_session,
    create_billing_portal_session,
    cancel_subscription,
    resume_subscription,
    get_subscription_info,
    get_pricing_info,
    process_subscription_event,
    handle_webhook_event,
    is_stripe_configured,
)
from ultron.auth.oidc import (
    OIDCManager,
    OIDCProvider,
    OIDCTokens,
    OIDCUserInfo,
    create_google_provider,
    create_microsoft_provider,
    create_okta_provider,
    create_custom_provider,
    load_providers_from_env,
)

__all__ = [
    # Models
    "Organization",
    "OrganizationMember",
    "ApiKey",
    "UsageRecord",
    "Invitation",
    "AuditLog",
    "OrganizationTier",
    "OrganizationRole",
    "SubscriptionStatus",
    "ApiKeyScope",
    "TIER_LIMITS",
    "TIER_PRICES",
    "generate_api_key",
    "verify_api_key",
    # Store
    "OrganizationStore",
    # Routes
    "orgs_router",
    "get_store",
    # Auth
    "OrgAuthMiddleware",
    "require_scope",
    "get_org_id",
    "get_api_key_scopes",
    # Billing
    "create_checkout_session",
    "create_billing_portal_session",
    "cancel_subscription",
    "resume_subscription",
    "get_subscription_info",
    "get_pricing_info",
    "process_subscription_event",
    "handle_webhook_event",
    "is_stripe_configured",
    # OIDC/SSO
    "OIDCManager",
    "OIDCProvider",
    "OIDCTokens",
    "OIDCUserInfo",
    "create_google_provider",
    "create_microsoft_provider",
    "create_okta_provider",
    "create_custom_provider",
    "load_providers_from_env",
]