"""Organization API routes for Ultron Enterprise."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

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
    OrganizationCreate,
    OrganizationUpdate,
    OrganizationResponse,
    MemberResponse,
    ApiKeyCreate,
    ApiKeyResponse,
    InvitationCreate,
    InvitationResponse,
    UsageResponse,
    SubscriptionUpdate,
    StripePortalSession,
    TIER_LIMITS,
    generate_api_key,
    verify_api_key,
    get_current_period,
)
from ultron.orgs.store import OrganizationStore
from ultron.billing.stripe_client import (
    create_checkout_session,
    create_billing_portal_session,
    cancel_subscription,
    resume_subscription,
    get_subscription_info,
    get_pricing_info,
    process_subscription_event,
    is_stripe_configured,
)
from ultron.auth.oidc import OIDCManager, load_providers_from_env
from ultron.server.auth_middleware import AuthMiddleware

logger = logging.getLogger(__name__)

# Router
orgs_router = APIRouter(prefix="/v1/orgs", tags=["organizations"])

# Global store instance (initialized on first use)
_store: Optional[OrganizationStore] = None
_oidc_manager: Optional[OIDCManager] = None


def get_store() -> OrganizationStore:
    global _store
    if _store is None:
        _store = OrganizationStore()
    return _store


def get_oidc_manager() -> OIDCManager:
    global _oidc_manager
    if _oidc_manager is None:
        _oidc_manager = OIDCManager()
        for provider in load_providers_from_env():
            _oidc_manager.register_provider(provider)
    return _oidc_manager


# --- Auth helpers ---

async def get_current_user_id(request: Request) -> str:
    """Extract user ID from request (API key or session)."""
    # Check for API key
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        api_key = auth[7:]
        store = get_store()
        # Find API key by prefix
        for org in store.list_organizations_for_user(""):  # We'll search all orgs
            keys = store.list_api_keys(org.id)
            for key in keys:
                if verify_api_key(api_key, key.key_hash):
                    # Update last used
                    store.update_api_key_last_used(key.id)
                    # Store org context
                    request.state.org_id = org.id
                    request.state.api_key_id = key.id
                    request.state.api_key_scopes = key.scopes
                    return key.created_by  # User who created the key

    # Fallback to session/user ID from middleware
    # In production, integrate with your auth system
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        # For development, use a default
        user_id = request.headers.get("X-User-ID", "dev-user")
    return user_id


async def get_org_context(request: Request) -> Organization:
    """Get organization from request context."""
    org_id = getattr(request.state, "org_id", None)
    if not org_id:
        # Try to get from header
        org_id = request.headers.get("X-Org-ID")
    if not org_id:
        raise HTTPException(status_code=400, detail="Organization context required")

    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


async def require_org_role(
    request: Request,
    allowed_roles: List[OrganizationRole],
) -> OrganizationMember:
    """Require specific organization role."""
    user_id = await get_current_user_id(request)
    org = await get_org_context(request)
    store = get_store()
    member = store.get_member(org.id, user_id)
    if not member or member.role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return member


# --- Organization CRUD ---

@orgs_router.post("", response_model=OrganizationResponse)
async def create_organization(
    req: OrganizationCreate,
    request: Request,
):
    """Create a new organization."""
    user_id = await get_current_user_id(request)
    store = get_store()

    # Check if user already has a free org (limit 1)
    existing = store.list_organizations_for_user(user_id)
    free_orgs = [o for o in existing if o.tier == OrganizationTier.FREE]
    if free_orgs:
        raise HTTPException(
            status_code=400,
            detail="You already have a free organization. Upgrade or delete it first.",
        )

    # Generate slug
    slug = req.slug or req.name.lower().replace(" ", "-")[:50]
    slug = "".join(c for c in slug if c.isalnum() or c == "-")
    # Ensure uniqueness
    base_slug = slug
    counter = 1
    while store.get_organization_by_slug(slug):
        slug = f"{base_slug}-{counter}"
        counter += 1

    org = Organization(
        name=req.name,
        slug=slug,
        tier=OrganizationTier.FREE,
        owner_id=user_id,
        subscription_tier=OrganizationTier.FREE,
        subscription_status=SubscriptionStatus.INCOMPLETE,
    )

    # Add owner as member
    member = OrganizationMember(
        org_id=org.id,
        user_id=user_id,
        role=OrganizationRole.OWNER,
        accepted_at=time.time(),
    )

    store.create_organization(org)
    store.add_member(member)

    # Audit log
    store.add_audit_log(AuditLog(
        org_id=org.id,
        user_id=user_id,
        action="organization.created",
        resource_type="organization",
        resource_id=org.id,
        metadata={"name": org.name, "slug": org.slug},
    ))

    return OrganizationResponse.from_org(org)


@orgs_router.get("", response_model=List[OrganizationResponse])
async def list_organizations(request: Request):
    """List organizations for current user."""
    user_id = await get_current_user_id(request)
    store = get_store()
    orgs = store.list_organizations_for_user(user_id)
    return [OrganizationResponse.from_org(o) for o in orgs]


@orgs_router.get("/{org_id}", response_model=OrganizationResponse)
async def get_organization(org_id: str, request: Request):
    """Get organization details."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Verify membership
    user_id = await get_current_user_id(request)
    member = store.get_member(org_id, user_id)
    if not member:
        raise HTTPException(status_code=403, detail="Not a member of this organization")

    return OrganizationResponse.from_org(org)


@orgs_router.patch("/{org_id}", response_model=OrganizationResponse)
async def update_organization(
    org_id: str,
    req: OrganizationUpdate,
    request: Request,
):
    """Update organization settings."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Require admin or owner
    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    if req.name:
        org.name = req.name
    if req.settings:
        org.settings.update(req.settings)

    store.update_organization(org)

    store.add_audit_log(AuditLog(
        org_id=org.id,
        user_id=(await get_current_user_id(request)),
        action="organization.updated",
        resource_type="organization",
        resource_id=org.id,
        metadata=req.settings or {},
    ))

    return OrganizationResponse.from_org(org)


@orgs_router.delete("/{org_id}")
async def delete_organization(org_id: str, request: Request):
    """Delete organization (owner only)."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Only owner can delete
    await require_org_role(request, [OrganizationRole.OWNER])

    store.delete_organization(org_id)

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=(await get_current_user_id(request)),
        action="organization.deleted",
        resource_type="organization",
        resource_id=org_id,
    ))

    return {"status": "deleted"}


# --- Members ---

@orgs_router.get("/{org_id}/members", response_model=List[MemberResponse])
async def list_members(org_id: str, request: Request):
    """List organization members."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.MEMBER, OrganizationRole.VIEWER])

    members = store.list_members(org_id)
    # Enrich with user info (in production, fetch from user service)
    result = []
    for m in members:
        result.append(MemberResponse(
            id=m.id,
            org_id=m.org_id,
            user_id=m.user_id,
            user_email=f"{m.user_id}@example.com",  # Placeholder
            user_name=m.user_id,
            role=m.role,
            joined_at=m.joined_at,
            invited_by=m.invited_by,
        ))
    return result


@orgs_router.patch("/{org_id}/members/{user_id}")
async def update_member_role(
    org_id: str,
    user_id: str,
    role: OrganizationRole,
    request: Request,
):
    """Update member role."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Only owner/admin can change roles, owner role cannot be changed
    actor = await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])
    if role == OrganizationRole.OWNER and actor.role != OrganizationRole.OWNER:
        raise HTTPException(status_code=403, detail="Only owner can assign owner role")

    target_member = store.get_member(org_id, user_id)
    if not target_member:
        raise HTTPException(status_code=404, detail="Member not found")

    if target_member.role == OrganizationRole.OWNER:
        raise HTTPException(status_code=400, detail="Cannot change owner role")

    store.update_member_role(org_id, user_id, role)

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=(await get_current_user_id(request)),
        action="member.role_changed",
        resource_type="member",
        resource_id=user_id,
        metadata={"new_role": role.value},
    ))

    return {"status": "updated", "role": role.value}


@orgs_router.delete("/{org_id}/members/{user_id}")
async def remove_member(org_id: str, user_id: str, request: Request):
    """Remove member from organization."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    actor = await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])
    target = store.get_member(org_id, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Member not found")

    # Cannot remove owner
    if target.role == OrganizationRole.OWNER:
        raise HTTPException(status_code=400, detail="Cannot remove owner")

    # Admins can only remove members/viewers
    if actor.role == OrganizationRole.ADMIN and target.role in [OrganizationRole.OWNER, OrganizationRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    store.remove_member(org_id, user_id)

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=(await get_current_user_id(request)),
        action="member.removed",
        resource_type="member",
        resource_id=user_id,
    ))

    return {"status": "removed"}


# --- Invitations ---

@orgs_router.post("/{org_id}/invitations", response_model=InvitationResponse)
async def create_invitation(
    org_id: str,
    req: InvitationCreate,
    request: Request,
):
    """Invite user to organization."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    # Check member limit
    limits = TIER_LIMITS[org.subscription_tier]
    current_members = len(store.list_members(org_id))
    if limits["max_members"] > 0 and current_members >= limits["max_members"]:
        raise HTTPException(status_code=400, detail="Member limit reached for current tier")

    invitation = Invitation(
        org_id=org_id,
        email=req.email,
        role=req.role,
        invited_by=(await get_current_user_id(request)),
    )

    store.create_invitation(invitation)

    # TODO: Send invitation email

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=(await get_current_user_id(request)),
        action="invitation.created",
        resource_type="invitation",
        resource_id=invitation.id,
        metadata={"email": req.email, "role": req.role.value},
    ))

    return InvitationResponse(
        id=invitation.id,
        org_id=invitation.org_id,
        email=invitation.email,
        role=invitation.role,
        invited_by=invitation.invited_by,
        created_at=invitation.created_at,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
    )


@orgs_router.get("/{org_id}/invitations", response_model=List[InvitationResponse])
async def list_invitations(org_id: str, request: Request):
    """List pending invitations."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    invitations = store.list_invitations(org_id)
    return [
        InvitationResponse(
            id=i.id,
            org_id=i.org_id,
            email=i.email,
            role=i.role,
            invited_by=i.invited_by,
            created_at=i.created_at,
            expires_at=i.expires_at,
            accepted_at=i.accepted_at,
        )
        for i in invitations
    ]


@orgs_router.post("/invitations/accept")
async def accept_invitation(token: str, request: Request):
    """Accept invitation via token."""
    store = get_store()
    user_id = await get_current_user_id(request)

    invitation = store.accept_invitation(token, user_id)
    if not invitation:
        raise HTTPException(status_code=400, detail="Invalid or expired invitation")

    return {"status": "accepted", "org_id": invitation.org_id}


@orgs_router.delete("/{org_id}/invitations/{invitation_id}")
async def revoke_invitation(org_id: str, invitation_id: str, request: Request):
    """Revoke pending invitation."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    # Mark as accepted (revoked) by setting accepted_at to past
    # In production, add a revoked_at field
    store._conn.execute(
        "UPDATE invitations SET accepted_at = ? WHERE id = ? AND org_id = ?",
        (time.time(), invitation_id, org_id)
    )
    store._conn.commit()

    return {"status": "revoked"}


# --- API Keys ---

@orgs_router.post("/{org_id}/api-keys", response_model=ApiKeyResponse)
async def create_api_key(
    org_id: str,
    req: ApiKeyCreate,
    request: Request,
):
    """Create API key for organization."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    # Check API key limit
    limits = TIER_LIMITS[org.subscription_tier]
    current_keys = len(store.list_api_keys(org_id))
    if limits["max_api_keys"] > 0 and current_keys >= limits["max_api_keys"]:
        raise HTTPException(status_code=400, detail="API key limit reached for current tier")

    user_id = await get_current_user_id(request)
    full_key, prefix, key_hash = generate_api_key()
    expires_at = None
    if req.expires_in_days:
        expires_at = time.time() + (req.expires_in_days * 24 * 3600)

    api_key = ApiKey(
        org_id=org_id,
        name=req.name,
        key_hash=key_hash,
        key_prefix=prefix,
        scopes=req.scopes,
        created_by=user_id,
        expires_at=expires_at,
    )

    store.create_api_key(api_key)

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=user_id,
        action="api_key.created",
        resource_type="api_key",
        resource_id=api_key.id,
        metadata={"name": req.name, "scopes": [s.value for s in req.scopes]},
    ))

    # Return full key only on creation
    return ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        key_full=full_key,
        scopes=api_key.scopes,
        created_at=api_key.created_at,
        last_used_at=api_key.last_used_at,
        expires_at=api_key.expires_at,
        revoked_at=api_key.revoked_at,
    )


@orgs_router.get("/{org_id}/api-keys", response_model=List[ApiKeyResponse])
async def list_api_keys(org_id: str, request: Request):
    """List organization API keys (without full keys)."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    keys = store.list_api_keys(org_id)
    return [
        ApiKeyResponse(
            id=k.id,
            name=k.name,
            key_prefix=k.key_prefix,
            key_full=None,
            scopes=k.scopes,
            created_at=k.created_at,
            last_used_at=k.last_used_at,
            expires_at=k.expires_at,
            revoked_at=k.revoked_at,
        )
        for k in keys
    ]


@orgs_router.delete("/{org_id}/api-keys/{key_id}")
async def revoke_api_key(org_id: str, key_id: str, request: Request):
    """Revoke API key."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    store.revoke_api_key(key_id)

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=(await get_current_user_id(request)),
        action="api_key.revoked",
        resource_type="api_key",
        resource_id=key_id,
    ))

    return {"status": "revoked"}


# --- Usage ---

@orgs_router.get("/{org_id}/usage", response_model=UsageResponse)
async def get_usage(org_id: str, request: Request):
    """Get current usage for organization."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.MEMBER, OrganizationRole.VIEWER])

    usage = store.get_usage(org_id)
    if not usage:
        period_start, period_end = get_current_period()
        usage = UsageRecord(org_id=org_id, period_start=period_start, period_end=period_end)

    limits = TIER_LIMITS[org.subscription_tier]
    utilization = {}
    if limits["max_monthly_tokens"] > 0:
        utilization["tokens"] = (usage.tokens_used / limits["max_monthly_tokens"]) * 100
    if limits["max_monthly_requests"] > 0:
        utilization["requests"] = (usage.requests_made / limits["max_monthly_requests"]) * 100

    return UsageResponse(
        org_id=org_id,
        period_start=usage.period_start,
        period_end=usage.period_end,
        tokens_used=usage.tokens_used,
        requests_made=usage.requests_made,
        model_breakdown=usage.model_breakdown,
        limits=limits,
        utilization_pct=utilization,
    )


@orgs_router.get("/{org_id}/usage/history")
async def get_usage_history(org_id: str, months: int = 12, request: Request = None):
    """Get usage history."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.MEMBER, OrganizationRole.VIEWER])

    history = store.get_usage_history(org_id, months)
    limits = TIER_LIMITS[org.subscription_tier]

    return [
        {
            "period_start": u.period_start,
            "period_end": u.period_end,
            "tokens_used": u.tokens_used,
            "requests_made": u.requests_made,
            "model_breakdown": u.model_breakdown,
            "utilization_pct": {
                "tokens": (u.tokens_used / limits["max_monthly_tokens"]) * 100 if limits["max_monthly_tokens"] > 0 else 0,
                "requests": (u.requests_made / limits["max_monthly_requests"]) * 100 if limits["max_monthly_requests"] > 0 else 0,
            },
        }
        for u in history
    ]


# --- Audit Logs ---

@orgs_router.get("/{org_id}/audit-logs")
async def get_audit_logs(
    org_id: str,
    limit: int = 100,
    offset: int = 0,
    request: Request = None,
):
    """Get organization audit logs."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Only owner/admin can view audit logs
    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    # Check tier supports audit logs
    limits = TIER_LIMITS[org.subscription_tier]
    if not limits["audit_logs"]:
        raise HTTPException(status_code=403, detail="Audit logs not available in current tier")

    logs = store.get_audit_logs(org_id, limit, offset)
    return {
        "logs": [
            {
                "id": l.id,
                "user_id": l.user_id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "metadata": l.metadata,
                "ip_address": l.ip_address,
                "user_agent": l.user_agent,
                "created_at": l.created_at,
            }
            for l in logs
        ],
        "limit": limit,
        "offset": offset,
    }


# --- Billing ---

@orgs_router.get("/pricing")
async def get_pricing():
    """Get public pricing tiers."""
    return {"tiers": get_pricing_info()}


@orgs_router.get("/{org_id}/subscription")
async def get_subscription(org_id: str, request: Request):
    """Get current subscription info."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    sub_info = get_subscription_info(org) if is_stripe_configured() else None

    return {
        "tier": org.subscription_tier.value,
        "status": org.subscription_status.value,
        "current_period_end": org.subscription_current_period_end,
        "trial_end": org.trial_end,
        "limits": TIER_LIMITS[org.subscription_tier],
        "stripe": {
            "subscription_id": org.stripe_subscription_id,
            "customer_id": org.stripe_customer_id,
            "cancel_at_period_end": sub_info.cancel_at_period_end if sub_info else False,
        } if sub_info else None,
    }


@orgs_router.post("/{org_id}/subscription/checkout")
async def create_subscription_checkout(
    org_id: str,
    req: SubscriptionUpdate,
    request: Request,
):
    """Create Stripe Checkout session for subscription."""
    if not is_stripe_configured():
        raise HTTPException(status_code=503, detail="Billing not configured")

    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    if req.tier == OrganizationTier.FREE:
        raise HTTPException(status_code=400, detail="Cannot checkout for free tier")
    if req.tier == OrganizationTier.ENTERPRISE:
        raise HTTPException(status_code=400, detail="Enterprise requires custom quote")

    # Get success/cancel URLs from request or config
    base_url = str(request.base_url).rstrip("/")
    success_url = f"{base_url}/orgs/{org_id}/subscription/success"
    cancel_url = f"{base_url}/orgs/{org_id}/subscription/cancel"

    session = create_checkout_session(
        org=org,
        tier=req.tier,
        billing_cycle=req.billing_cycle,
        success_url=success_url,
        cancel_url=cancel_url,
    )

    return {"session_id": session.session_id, "url": session.url}


@orgs_router.post("/{org_id}/subscription/portal", response_model=StripePortalSession)
async def create_portal_session(org_id: str, request: Request):
    """Create Stripe Billing Portal session."""
    if not is_stripe_configured():
        raise HTTPException(status_code=503, detail="Billing not configured")

    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER, OrganizationRole.ADMIN])

    base_url = str(request.base_url).rstrip("/")
    return_url = f"{base_url}/orgs/{org_id}/subscription"

    session = create_billing_portal_session(org, return_url)
    return StripePortalSession(url=session.url)


@orgs_router.post("/{org_id}/subscription/cancel")
async def cancel_org_subscription(org_id: str, at_period_end: bool = True, request: Request = None):
    """Cancel organization subscription."""
    if not is_stripe_configured():
        raise HTTPException(status_code=503, detail="Billing not configured")

    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER])

    info = cancel_subscription(org, at_period_end)

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=(await get_current_user_id(request)),
        action="subscription.canceled",
        resource_type="subscription",
        resource_id=org.stripe_subscription_id or "",
        metadata={"at_period_end": at_period_end},
    ))

    return {
        "status": "canceled" if not at_period_end else "scheduled",
        "current_period_end": info.current_period_end,
    }


@orgs_router.post("/{org_id}/subscription/resume")
async def resume_org_subscription(org_id: str, request: Request):
    """Resume canceled subscription."""
    if not is_stripe_configured():
        raise HTTPException(status_code=503, detail="Billing not configured")

    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_org_role(request, [OrganizationRole.OWNER])

    info = resume_subscription(org)

    store.add_audit_log(AuditLog(
        org_id=org_id,
        user_id=(await get_current_user_id(request)),
        action="subscription.resumed",
        resource_type="subscription",
        resource_id=org.stripe_subscription_id or "",
    ))

    return {"status": "resumed", "current_period_end": info.current_period_end}


# --- SSO / OIDC ---

@orgs_router.get("/sso/providers")
async def list_sso_providers():
    """List configured SSO providers."""
    manager = get_oidc_manager()
    return {
        "providers": [
            {
                "name": p.name,
                "display_name": p.display_name,
            }
            for p in manager.list_providers()
        ]
    }


@orgs_router.get("/{org_id}/sso/login/{provider_name}")
async def sso_login(
    org_id: str,
    provider_name: str,
    request: Request,
):
    """Initiate SSO login flow."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check tier supports SSO
    limits = TIER_LIMITS[org.subscription_tier]
    if not limits["sso_enabled"]:
        raise HTTPException(status_code=403, detail="SSO not available in current tier")

    manager = get_oidc_manager()
    provider = manager.get_provider(provider_name)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    base_url = str(request.base_url).rstrip("/")
    redirect_uri = f"{base_url}/v1/orgs/{org_id}/sso/callback/{provider_name}"

    url, state, nonce = manager.get_authorization_url(
        provider_name, redirect_uri
    )

    return RedirectResponse(url=url)


@orgs_router.get("/{org_id}/sso/callback/{provider_name}")
async def sso_callback(
    org_id: str,
    provider_name: str,
    code: str,
    state: str,
    request: Request,
):
    """Handle SSO callback."""
    store = get_store()
    org = store.get_organization(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    manager = get_oidc_manager()
    base_url = str(request.base_url).rstrip("/")
    redirect_uri = f"{base_url}/v1/orgs/{org_id}/sso/callback/{provider_name}"

    try:
        tokens, userinfo = manager.exchange_code(
            provider_name, code, redirect_uri, state
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Find or create user
    # In production, link to your user system
    user_id = f"oidc_{provider_name}_{userinfo.sub}"

    # Add/update member
    member = store.get_member(org_id, user_id)
    if not member:
        member = OrganizationMember(
            org_id=org_id,
            user_id=user_id,
            role=OrganizationRole.MEMBER,
            accepted_at=time.time(),
        )
        store.add_member(member)

    # Create session (in production, set secure cookie/JWT)
    # For now, return user info for frontend to handle
    return {
        "user": {
            "id": user_id,
            "email": userinfo.email,
            "name": userinfo.name,
            "picture": userinfo.picture,
            "provider": provider_name,
        },
        "tokens": {
            "access_token": tokens.access_token,
            "id_token": tokens.id_token,
            "refresh_token": tokens.refresh_token,
            "expires_in": tokens.expires_in,
        },
    }


# --- Webhook ---

@orgs_router.post("/webhooks/stripe")
async def stripe_webhook(request: Request):
    """Handle Stripe webhook events."""
    if not is_stripe_configured():
        raise HTTPException(status_code=503, detail="Billing not configured")

    payload = await request.body()
    sig_header = request.headers.get("Stripe-Signature", "")

    from ultron.billing.stripe_client import handle_webhook_event, process_subscription_event
    result = handle_webhook_event(payload, sig_header)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])

    event = result["event"]
    store = get_store()

    handled = process_subscription_event(event, store)

    return {"received": True, "handled": handled}