"""Stripe billing integration for Ultron Enterprise."""

from __future__ import annotations

import os
import logging
from typing import Any, Dict, List, Optional
from dataclasses import dataclass

import stripe

from ultron.orgs.models import Organization, OrganizationTier, SubscriptionStatus, TIER_PRICES

logger = logging.getLogger(__name__)

# Configure Stripe
stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PUBLISHABLE_KEY = os.environ.get("STRIPE_PUBLISHABLE_KEY", "")

# Price IDs - these should be created in Stripe Dashboard and stored in env
# Format: PRICE_ID_{TIER}_{INTERVAL}
PRICE_IDS: Dict[str, str] = {
    "pro_monthly": os.environ.get("STRIPE_PRICE_PRO_MONTHLY", ""),
    "pro_annual": os.environ.get("STRIPE_PRICE_PRO_ANNUAL", ""),
    "team_monthly": os.environ.get("STRIPE_PRICE_TEAM_MONTHLY", ""),
    "team_annual": os.environ.get("STRIPE_PRICE_TEAM_ANNUAL", ""),
    # Enterprise is custom - no fixed price ID
}


@dataclass
class CheckoutSession:
    session_id: str
    url: str


@dataclass
class PortalSession:
    url: str


@dataclass
class SubscriptionInfo:
    subscription_id: str
    status: SubscriptionStatus
    tier: OrganizationTier
    current_period_end: float
    cancel_at_period_end: bool
    trial_end: Optional[float]


def is_stripe_configured() -> bool:
    """Check if Stripe is properly configured."""
    return bool(stripe.api_key and STRIPE_WEBHOOK_SECRET)


def get_price_id(tier: OrganizationTier, billing_cycle: str) -> Optional[str]:
    """Get Stripe price ID for tier and billing cycle."""
    if tier == OrganizationTier.FREE:
        return None
    if tier == OrganizationTier.ENTERPRISE:
        return None  # Custom pricing
    key = f"{tier.value}_{billing_cycle}"
    return PRICE_IDS.get(key)


def create_or_get_stripe_customer(org: Organization, email: str, name: str) -> str:
    """Create or retrieve Stripe customer for organization."""
    if org.stripe_customer_id:
        try:
            customer = stripe.Customer.retrieve(org.stripe_customer_id)
            return customer.id
        except stripe.error.InvalidRequestError:
            pass  # Customer deleted, create new

    customer = stripe.Customer.create(
        email=email,
        name=name,
        metadata={"org_id": org.id},
    )
    return customer.id


def create_checkout_session(
    org: Organization,
    tier: OrganizationTier,
    billing_cycle: str,
    success_url: str,
    cancel_url: str,
    customer_email: Optional[str] = None,
) -> CheckoutSession:
    """Create Stripe Checkout session for subscription."""
    if tier == OrganizationTier.FREE:
        raise ValueError("Cannot create checkout for free tier")
    if tier == OrganizationTier.ENTERPRISE:
        raise ValueError("Enterprise tier requires custom quote")

    price_id = get_price_id(tier, billing_cycle)
    if not price_id:
        raise ValueError(f"No price ID configured for {tier.value} {billing_cycle}")

    customer_id = create_or_get_stripe_customer(
        org, customer_email or "", org.name
    )

    session = stripe.checkout.Session.create(
        customer=customer_id,
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={
            "org_id": org.id,
            "target_tier": tier.value,
            "billing_cycle": billing_cycle,
        },
        subscription_data={
            "metadata": {"org_id": org.id},
            "trial_period_days": 14 if org.subscription_status == SubscriptionStatus.INCOMPLETE else 0,
        },
        allow_promotion_codes=True,
        billing_address_collection="required",
    )

    return CheckoutSession(session_id=session.id, url=session.url)


def create_billing_portal_session(org: Organization, return_url: str) -> PortalSession:
    """Create Stripe Billing Portal session."""
    if not org.stripe_customer_id:
        raise ValueError("Organization has no Stripe customer")

    session = stripe.billing_portal.Session.create(
        customer=org.stripe_customer_id,
        return_url=return_url,
    )
    return PortalSession(url=session.url)


def cancel_subscription(org: Organization, at_period_end: bool = True) -> SubscriptionInfo:
    """Cancel organization subscription."""
    if not org.stripe_subscription_id:
        raise ValueError("No active subscription")

    if at_period_end:
        sub = stripe.Subscription.modify(
            org.stripe_subscription_id,
            cancel_at_period_end=True,
        )
    else:
        sub = stripe.Subscription.delete(org.stripe_subscription_id)

    return _subscription_to_info(sub)


def resume_subscription(org: Organization) -> SubscriptionInfo:
    """Resume a subscription set to cancel at period end."""
    if not org.stripe_subscription_id:
        raise ValueError("No subscription to resume")

    sub = stripe.Subscription.modify(
        org.stripe_subscription_id,
        cancel_at_period_end=False,
    )
    return _subscription_to_info(sub)


def get_subscription_info(org: Organization) -> Optional[SubscriptionInfo]:
    """Get current subscription info from Stripe."""
    if not org.stripe_subscription_id:
        return None
    try:
        sub = stripe.Subscription.retrieve(org.stripe_subscription_id)
        return _subscription_to_info(sub)
    except stripe.error.InvalidRequestError:
        return None


def _subscription_to_info(sub: stripe.Subscription) -> SubscriptionInfo:
    """Convert Stripe subscription to internal model."""
    status_map = {
        "active": SubscriptionStatus.ACTIVE,
        "trialing": SubscriptionStatus.TRIALING,
        "past_due": SubscriptionStatus.PAST_DUE,
        "canceled": SubscriptionStatus.CANCELED,
        "unpaid": SubscriptionStatus.UNPAID,
        "incomplete": SubscriptionStatus.INCOMPLETE,
        "incomplete_expired": SubscriptionStatus.INCOMPLETE_EXPIRED,
        "paused": SubscriptionStatus.PAUSED,
    }

    # Determine tier from price
    tier = OrganizationTier.FREE
    if sub.items.data:
        price_id = sub.items.data[0].price.id
        for key, pid in PRICE_IDS.items():
            if pid == price_id:
                if key.startswith("pro"):
                    tier = OrganizationTier.PRO
                elif key.startswith("team"):
                    tier = OrganizationTier.TEAM
                break

    return SubscriptionInfo(
        subscription_id=sub.id,
        status=status_map.get(sub.status, SubscriptionStatus.INCOMPLETE),
        tier=tier,
        current_period_end=sub.current_period_end,
        cancel_at_period_end=sub.cancel_at_period_end,
        trial_end=sub.trial_end,
    )


def handle_webhook_event(payload: bytes, sig_header: str) -> Dict[str, Any]:
    """Verify and parse Stripe webhook event."""
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, STRIPE_WEBHOOK_SECRET
        )
        return {"success": True, "event": event}
    except ValueError as e:
        logger.error("Invalid webhook payload: %s", e)
        return {"success": False, "error": "Invalid payload"}
    except stripe.error.SignatureVerificationError as e:
        logger.error("Invalid webhook signature: %s", e)
        return {"success": False, "error": "Invalid signature"}


def process_subscription_event(event: stripe.Event, org_store) -> bool:
    """Process subscription-related webhook events.

    Returns True if event was handled, False otherwise.
    """
    obj = event.data.object
    org_id = obj.metadata.get("org_id")
    if not org_id:
        logger.warning("Webhook event missing org_id metadata")
        return False

    org = org_store.get_organization(org_id)
    if not org:
        logger.warning("Organization not found for webhook: %s", org_id)
        return False

    event_type = event.type

    if event_type == "checkout.session.completed":
        # Subscription created via checkout
        sub_id = obj.subscription
        if sub_id:
            sub = stripe.Subscription.retrieve(sub_id)
            info = _subscription_to_info(sub)
            org.stripe_customer_id = obj.customer
            org.stripe_subscription_id = sub_id
            org.subscription_status = info.status
            org.subscription_tier = info.tier
            org.subscription_current_period_end = info.current_period_end
            org.trial_end = info.trial_end
            org_store.update_organization(org)

    elif event_type == "customer.subscription.updated":
        info = _subscription_to_info(obj)
        org.stripe_subscription_id = obj.id
        org.subscription_status = info.status
        org.subscription_tier = info.tier
        org.subscription_current_period_end = info.current_period_end
        org.trial_end = info.trial_end
        org_store.update_organization(org)

    elif event_type == "customer.subscription.deleted":
        org.subscription_status = SubscriptionStatus.CANCELED
        org.subscription_tier = OrganizationTier.FREE
        org.stripe_subscription_id = None
        org.subscription_current_period_end = None
        org_store.update_organization(org)

    elif event_type == "invoice.payment_failed":
        org.subscription_status = SubscriptionStatus.PAST_DUE
        org_store.update_organization(org)

    elif event_type == "invoice.payment_succeeded":
        if org.subscription_status == SubscriptionStatus.PAST_DUE:
            org.subscription_status = SubscriptionStatus.ACTIVE
            org_store.update_organization(org)

    else:
        return False

    return True


def get_pricing_info() -> List[Dict[str, Any]]:
    """Get public pricing information for frontend."""
    return [
        {
            "tier": "free",
            "name": "Free",
            "monthly_cents": 0,
            "annual_cents": 0,
            "features": [
                "1 member",
                "2 API keys",
                "3 agents",
                "100k tokens/month",
                "Community support",
            ],
            "limits": TIER_LIMITS[OrganizationTier.FREE],
        },
        {
            "tier": "pro",
            "name": "Pro",
            "monthly_cents": TIER_PRICES[OrganizationTier.PRO]["monthly_cents"],
            "annual_cents": TIER_PRICES[OrganizationTier.PRO]["annual_cents"],
            "features": [
                "5 members",
                "10 API keys",
                "10 agents",
                "2M tokens/month",
                "Custom models",
                "Audit logs",
                "Priority support",
            ],
            "limits": TIER_LIMITS[OrganizationTier.PRO],
        },
        {
            "tier": "team",
            "name": "Team",
            "monthly_cents": TIER_PRICES[OrganizationTier.TEAM]["monthly_cents"],
            "annual_cents": TIER_PRICES[OrganizationTier.TEAM]["annual_cents"],
            "features": [
                "25 members",
                "50 API keys",
                "50 agents",
                "20M tokens/month",
                "SSO (OIDC/SAML)",
                "Custom models",
                "Audit logs",
                "Priority support",
            ],
            "limits": TIER_LIMITS[OrganizationTier.TEAM],
        },
        {
            "tier": "enterprise",
            "name": "Enterprise",
            "monthly_cents": 0,
            "annual_cents": 0,
            "custom": True,
            "features": [
                "Unlimited members",
                "Unlimited API keys",
                "Unlimited agents",
                "Unlimited tokens",
                "SSO (OIDC/SAML)",
                "White-label",
                "Custom contracts",
                "Dedicated support",
                "On-prem deployment",
            ],
            "limits": TIER_LIMITS[OrganizationTier.ENTERPRISE],
        },
    ]