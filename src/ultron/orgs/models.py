"""Multi-tenant organization models for Ultron Enterprise."""

from __future__ import annotations

import enum
import secrets
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class OrganizationTier(str, enum.Enum):
    """Organization subscription tiers."""
    FREE = "free"
    PRO = "pro"
    TEAM = "team"
    ENTERPRISE = "enterprise"


class OrganizationRole(str, enum.Enum):
    """User roles within an organization."""
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class SubscriptionStatus(str, enum.Enum):
    """Stripe subscription statuses."""
    ACTIVE = "active"
    TRIALING = "trialing"
    PAST_DUE = "past_due"
    CANCELED = "canceled"
    UNPAID = "unpaid"
    INCOMPLETE = "incomplete"
    INCOMPLETE_EXPIRED = "incomplete_expired"
    PAUSED = "paused"


class ApiKeyScope(str, enum.Enum):
    """API key permission scopes."""
    CHAT = "chat"
    AGENTS = "agents"
    MEMORY = "memory"
    SKILLS = "skills"
    ADMIN = "admin"
    ALL = "all"


# Tier limits configuration
TIER_LIMITS: Dict[OrganizationTier, Dict[str, Any]] = {
    OrganizationTier.FREE: {
        "max_members": 1,
        "max_api_keys": 2,
        "max_agents": 3,
        "max_monthly_tokens": 100_000,
        "max_monthly_requests": 1_000,
        "custom_models": False,
        "sso_enabled": False,
        "audit_logs": False,
        "priority_support": False,
        "white_label": False,
    },
    OrganizationTier.PRO: {
        "max_members": 5,
        "max_api_keys": 10,
        "max_agents": 10,
        "max_monthly_tokens": 2_000_000,
        "max_monthly_requests": 50_000,
        "custom_models": True,
        "sso_enabled": False,
        "audit_logs": True,
        "priority_support": True,
        "white_label": False,
    },
    OrganizationTier.TEAM: {
        "max_members": 25,
        "max_api_keys": 50,
        "max_agents": 50,
        "max_monthly_tokens": 20_000_000,
        "max_monthly_requests": 500_000,
        "custom_models": True,
        "sso_enabled": True,
        "audit_logs": True,
        "priority_support": True,
        "white_label": False,
    },
    OrganizationTier.ENTERPRISE: {
        "max_members": -1,  # unlimited
        "max_api_keys": -1,
        "max_agents": -1,
        "max_monthly_tokens": -1,
        "max_monthly_requests": -1,
        "custom_models": True,
        "sso_enabled": True,
        "audit_logs": True,
        "priority_support": True,
        "white_label": True,
    },
}

TIER_PRICES: Dict[OrganizationTier, Dict[str, int]] = {
    OrganizationTier.FREE: {"monthly_cents": 0, "annual_cents": 0},
    OrganizationTier.PRO: {"monthly_cents": 1500, "annual_cents": 15000},  # $15/mo, $150/yr
    OrganizationTier.TEAM: {"monthly_cents": 3000, "annual_cents": 30000},  # $30/mo, $300/yr
    OrganizationTier.ENTERPRISE: {"monthly_cents": 0, "annual_cents": 0},  # Custom pricing
}


@dataclass(slots=True)
class Organization:
    """Multi-tenant organization."""
    id: str = field(default_factory=lambda: f"org_{uuid.uuid4().hex[:16]}")
    name: str = ""
    slug: str = ""
    tier: OrganizationTier = OrganizationTier.FREE
    owner_id: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    settings: Dict[str, Any] = field(default_factory=dict)
    stripe_customer_id: Optional[str] = None
    stripe_subscription_id: Optional[str] = None
    subscription_status: SubscriptionStatus = SubscriptionStatus.INCOMPLETE
    subscription_tier: OrganizationTier = OrganizationTier.FREE
    subscription_current_period_end: Optional[float] = None
    trial_end: Optional[float] = None


@dataclass(slots=True)
class OrganizationMember:
    """User membership in an organization."""
    id: str = field(default_factory=lambda: f"mem_{uuid.uuid4().hex[:16]}")
    org_id: str = ""
    user_id: str = ""
    role: OrganizationRole = OrganizationRole.MEMBER
    joined_at: float = field(default_factory=time.time)
    invited_by: Optional[str] = None
    accepted_at: Optional[float] = None


@dataclass(slots=True)
class ApiKey:
    """Organization-scoped API key."""
    id: str = field(default_factory=lambda: f"key_{uuid.uuid4().hex[:16]}")
    org_id: str = ""
    name: str = ""
    key_hash: str = ""  # bcrypt hash
    key_prefix: str = ""  # First 8 chars for display
    scopes: List[ApiKeyScope] = field(default_factory=list)
    created_by: str = ""
    created_at: float = field(default_factory=time.time)
    last_used_at: Optional[float] = None
    expires_at: Optional[float] = None
    revoked_at: Optional[float] = None


@dataclass(slots=True)
class UsageRecord:
    """Token/request usage tracking per organization."""
    id: str = field(default_factory=lambda: f"usage_{uuid.uuid4().hex[:16]}")
    org_id: str = ""
    period_start: float = 0.0  # Monthly period start timestamp
    period_end: float = 0.0
    tokens_used: int = 0
    requests_made: int = 0
    model_breakdown: Dict[str, Dict[str, int]] = field(default_factory=dict)  # model -> {tokens, requests}
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


@dataclass(slots=True)
class Invitation:
    """Organization invitation."""
    id: str = field(default_factory=lambda: f"inv_{uuid.uuid4().hex[:16]}")
    org_id: str = ""
    email: str = ""
    role: OrganizationRole = OrganizationRole.MEMBER
    invited_by: str = ""
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    created_at: float = field(default_factory=time.time)
    expires_at: float = field(default_factory=lambda: time.time() + 7 * 24 * 3600)  # 7 days
    accepted_at: Optional[float] = None


@dataclass(slots=True)
class AuditLog:
    """Organization audit log entry."""
    id: str = field(default_factory=lambda: f"audit_{uuid.uuid4().hex[:16]}")
    org_id: str = ""
    user_id: str = ""
    action: str = ""  # e.g., "api_key.created", "member.invited", "settings.changed"
    resource_type: str = ""  # e.g., "api_key", "member", "organization"
    resource_id: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    created_at: float = field(default_factory=time.time)


# Pydantic models for API

class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9-]+$", max_length=50)


class OrganizationUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    settings: Optional[Dict[str, Any]] = None


class OrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    tier: OrganizationTier
    owner_id: str
    created_at: float
    subscription_status: SubscriptionStatus
    subscription_tier: OrganizationTier
    subscription_current_period_end: Optional[float]
    trial_end: Optional[float]
    limits: Dict[str, Any]

    @classmethod
    def from_org(cls, org: Organization) -> "OrganizationResponse":
        return cls(
            id=org.id,
            name=org.name,
            slug=org.slug,
            tier=org.tier,
            owner_id=org.owner_id,
            created_at=org.created_at,
            subscription_status=org.subscription_status,
            subscription_tier=org.subscription_tier,
            subscription_current_period_end=org.subscription_current_period_end,
            trial_end=org.trial_end,
            limits=TIER_LIMITS.get(org.subscription_tier, TIER_LIMITS[OrganizationTier.FREE]),
        )


class MemberResponse(BaseModel):
    id: str
    org_id: str
    user_id: str
    user_email: str
    user_name: str
    role: OrganizationRole
    joined_at: float
    invited_by: Optional[str]


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    scopes: List[ApiKeyScope] = Field(default_factory=lambda: [ApiKeyScope.CHAT])
    expires_in_days: Optional[int] = Field(None, ge=1, le=365)


class ApiKeyResponse(BaseModel):
    id: str
    name: str
    key_prefix: str
    key_full: Optional[str] = None  # Only returned on creation
    scopes: List[ApiKeyScope]
    created_at: float
    last_used_at: Optional[float]
    expires_at: Optional[float]
    revoked_at: Optional[float]


class InvitationCreate(BaseModel):
    email: str = Field(..., pattern=r"^[^@]+@[^@]+\.[^@]+$")
    role: OrganizationRole = OrganizationRole.MEMBER


class InvitationResponse(BaseModel):
    id: str
    org_id: str
    email: str
    role: OrganizationRole
    invited_by: str
    created_at: float
    expires_at: float
    accepted_at: Optional[float]


class UsageResponse(BaseModel):
    org_id: str
    period_start: float
    period_end: float
    tokens_used: int
    requests_made: int
    model_breakdown: Dict[str, Dict[str, int]]
    limits: Dict[str, Any]
    utilization_pct: Dict[str, float]


class SubscriptionUpdate(BaseModel):
    tier: OrganizationTier
    billing_cycle: str = Field("monthly", pattern=r"^(monthly|annual)$")


class StripePortalSession(BaseModel):
    url: str


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key.

    Returns:
        (full_key, prefix, hash)
    """
    raw = f"ultron_{secrets.token_urlsafe(32)}"
    prefix = raw[:12]
    import bcrypt
    key_hash = bcrypt.hashpw(raw.encode(), bcrypt.gensalt()).decode()
    return raw, prefix, key_hash


def verify_api_key(presented: str, stored_hash: str) -> bool:
    """Verify an API key against its hash."""
    import bcrypt
    try:
        return bcrypt.checkpw(presented.encode(), stored_hash.encode())
    except Exception:
        return False


def get_current_period() -> tuple[float, float]:
    """Get current monthly billing period start/end timestamps."""
    import datetime
    now = time.time()
    dt = datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc)
    period_start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    if dt.month == 12:
        next_month = dt.replace(year=dt.year + 1, month=1)
    else:
        next_month = dt.replace(month=dt.month + 1)
    period_end = next_month.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    return period_start, period_end