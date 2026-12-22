"""SQLite-backed organization store."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Iterator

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
    get_current_period,
)


class OrganizationStore:
    """SQLite-backed multi-tenant organization persistence."""

    def __init__(self, db_path: str | Path = "") -> None:
        if not db_path:
            from ultron.core.config import DEFAULT_CONFIG_DIR
            db_path = str(DEFAULT_CONFIG_DIR / "organizations.db")

        self._db_path = str(db_path)
        Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS organizations (
                id           TEXT PRIMARY KEY,
                name         TEXT NOT NULL,
                slug         TEXT UNIQUE NOT NULL,
                tier         TEXT NOT NULL DEFAULT 'free',
                owner_id     TEXT NOT NULL,
                created_at   REAL NOT NULL,
                updated_at   REAL NOT NULL,
                settings     TEXT NOT NULL DEFAULT '{}',
                stripe_customer_id     TEXT,
                stripe_subscription_id TEXT,
                subscription_status    TEXT NOT NULL DEFAULT 'incomplete',
                subscription_tier      TEXT NOT NULL DEFAULT 'free',
                subscription_current_period_end REAL,
                trial_end              REAL
            );

            CREATE INDEX IF NOT EXISTS idx_org_owner ON organizations(owner_id);
            CREATE INDEX IF NOT EXISTS idx_org_stripe_customer ON organizations(stripe_customer_id);
            CREATE INDEX IF NOT EXISTS idx_org_stripe_subscription ON organizations(stripe_subscription_id);

            CREATE TABLE IF NOT EXISTS organization_members (
                id           TEXT PRIMARY KEY,
                org_id       TEXT NOT NULL,
                user_id      TEXT NOT NULL,
                role         TEXT NOT NULL DEFAULT 'member',
                joined_at    REAL NOT NULL,
                invited_by   TEXT,
                accepted_at  REAL,
                UNIQUE(org_id, user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_member_org ON organization_members(org_id);
            CREATE INDEX IF NOT EXISTS idx_member_user ON organization_members(user_id);

            CREATE TABLE IF NOT EXISTS api_keys (
                id              TEXT PRIMARY KEY,
                org_id          TEXT NOT NULL,
                name            TEXT NOT NULL,
                key_hash        TEXT NOT NULL,
                key_prefix      TEXT NOT NULL,
                scopes          TEXT NOT NULL DEFAULT '["chat"]',
                created_by      TEXT NOT NULL,
                created_at      REAL NOT NULL,
                last_used_at    REAL,
                expires_at      REAL,
                revoked_at      REAL
            );

            CREATE INDEX IF NOT EXISTS idx_apikey_org ON api_keys(org_id);
            CREATE INDEX IF NOT EXISTS idx_apikey_prefix ON api_keys(key_prefix);

            CREATE TABLE IF NOT EXISTS usage_records (
                id                TEXT PRIMARY KEY,
                org_id            TEXT NOT NULL,
                period_start      REAL NOT NULL,
                period_end        REAL NOT NULL,
                tokens_used       INTEGER NOT NULL DEFAULT 0,
                requests_made     INTEGER NOT NULL DEFAULT 0,
                model_breakdown   TEXT NOT NULL DEFAULT '{}',
                created_at        REAL NOT NULL,
                updated_at        REAL NOT NULL,
                UNIQUE(org_id, period_start)
            );

            CREATE INDEX IF NOT EXISTS idx_usage_org_period ON usage_records(org_id, period_start);

            CREATE TABLE IF NOT EXISTS invitations (
                id           TEXT PRIMARY KEY,
                org_id       TEXT NOT NULL,
                email        TEXT NOT NULL,
                role         TEXT NOT NULL DEFAULT 'member',
                invited_by   TEXT NOT NULL,
                token        TEXT UNIQUE NOT NULL,
                created_at   REAL NOT NULL,
                expires_at   REAL NOT NULL,
                accepted_at  REAL
            );

            CREATE INDEX IF NOT EXISTS idx_invitation_org ON invitations(org_id);
            CREATE INDEX IF NOT EXISTS idx_invitation_token ON invitations(token);
            CREATE INDEX IF NOT EXISTS idx_invitation_email ON invitations(email);

            CREATE TABLE IF NOT EXISTS audit_logs (
                id           TEXT PRIMARY KEY,
                org_id       TEXT NOT NULL,
                user_id      TEXT NOT NULL,
                action       TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                resource_id  TEXT NOT NULL,
                metadata     TEXT NOT NULL DEFAULT '{}',
                ip_address   TEXT,
                user_agent   TEXT,
                created_at   REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_audit_org ON audit_logs(org_id);
            CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_logs(user_id);
            CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);
            CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
        """)
        self._conn.commit()

    # --- Organization CRUD ---

    def create_organization(self, org: Organization) -> Organization:
        self._conn.execute("""
            INSERT INTO organizations (
                id, name, slug, tier, owner_id, created_at, updated_at,
                settings, stripe_customer_id, stripe_subscription_id,
                subscription_status, subscription_tier,
                subscription_current_period_end, trial_end
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            org.id, org.name, org.slug, org.tier.value, org.owner_id,
            org.created_at, org.updated_at, json.dumps(org.settings),
            org.stripe_customer_id, org.stripe_subscription_id,
            org.subscription_status.value, org.subscription_tier.value,
            org.subscription_current_period_end, org.trial_end,
        ))
        self._conn.commit()
        return org

    def get_organization(self, org_id: str) -> Optional[Organization]:
        row = self._conn.execute(
            "SELECT * FROM organizations WHERE id = ?", (org_id,)
        ).fetchone()
        return self._row_to_org(row) if row else None

    def get_organization_by_slug(self, slug: str) -> Optional[Organization]:
        row = self._conn.execute(
            "SELECT * FROM organizations WHERE slug = ?", (slug,)
        ).fetchone()
        return self._row_to_org(row) if row else None

    def get_organization_by_stripe_customer(self, customer_id: str) -> Optional[Organization]:
        row = self._conn.execute(
            "SELECT * FROM organizations WHERE stripe_customer_id = ?", (customer_id,)
        ).fetchone()
        return self._row_to_org(row) if row else None

    def get_organization_by_stripe_subscription(self, subscription_id: str) -> Optional[Organization]:
        row = self._conn.execute(
            "SELECT * FROM organizations WHERE stripe_subscription_id = ?", (subscription_id,)
        ).fetchone()
        return self._row_to_org(row) if row else None

    def list_organizations_for_user(self, user_id: str) -> List[Organization]:
        rows = self._conn.execute("""
            SELECT o.* FROM organizations o
            JOIN organization_members m ON o.id = m.org_id
            WHERE m.user_id = ? AND m.accepted_at IS NOT NULL
            ORDER BY o.created_at DESC
        """, (user_id,)).fetchall()
        return [self._row_to_org(r) for r in rows]

    def update_organization(self, org: Organization) -> Organization:
        org.updated_at = time.time()
        self._conn.execute("""
            UPDATE organizations SET
                name = ?, slug = ?, tier = ?, updated_at = ?,
                settings = ?, stripe_customer_id = ?, stripe_subscription_id = ?,
                subscription_status = ?, subscription_tier = ?,
                subscription_current_period_end = ?, trial_end = ?
            WHERE id = ?
        """, (
            org.name, org.slug, org.tier.value, org.updated_at,
            json.dumps(org.settings), org.stripe_customer_id,
            org.stripe_subscription_id, org.subscription_status.value,
            org.subscription_tier.value, org.subscription_current_period_end,
            org.trial_end, org.id,
        ))
        self._conn.commit()
        return org

    def delete_organization(self, org_id: str) -> bool:
        cur = self._conn.execute("DELETE FROM organizations WHERE id = ?", (org_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def _row_to_org(self, row: sqlite3.Row) -> Organization:
        return Organization(
            id=row["id"],
            name=row["name"],
            slug=row["slug"],
            tier=OrganizationTier(row["tier"]),
            owner_id=row["owner_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            settings=json.loads(row["settings"] or "{}"),
            stripe_customer_id=row["stripe_customer_id"],
            stripe_subscription_id=row["stripe_subscription_id"],
            subscription_status=SubscriptionStatus(row["subscription_status"]),
            subscription_tier=OrganizationTier(row["subscription_tier"]),
            subscription_current_period_end=row["subscription_current_period_end"],
            trial_end=row["trial_end"],
        )

    # --- Member CRUD ---

    def add_member(self, member: OrganizationMember) -> OrganizationMember:
        self._conn.execute("""
            INSERT INTO organization_members (id, org_id, user_id, role, joined_at, invited_by, accepted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            member.id, member.org_id, member.user_id, member.role.value,
            member.joined_at, member.invited_by, member.accepted_at,
        ))
        self._conn.commit()
        return member

    def get_member(self, org_id: str, user_id: str) -> Optional[OrganizationMember]:
        row = self._conn.execute(
            "SELECT * FROM organization_members WHERE org_id = ? AND user_id = ?",
            (org_id, user_id)
        ).fetchone()
        return self._row_to_member(row) if row else None

    def list_members(self, org_id: str) -> List[OrganizationMember]:
        rows = self._conn.execute(
            "SELECT * FROM organization_members WHERE org_id = ? AND accepted_at IS NOT NULL ORDER BY joined_at",
            (org_id,)
        ).fetchall()
        return [self._row_to_member(r) for r in rows]

    def list_pending_invitations(self, org_id: str) -> List[OrganizationMember]:
        rows = self._conn.execute(
            "SELECT * FROM organization_members WHERE org_id = ? AND accepted_at IS NULL ORDER BY joined_at",
            (org_id,)
        ).fetchall()
        return [self._row_to_member(r) for r in rows]

    def update_member_role(self, org_id: str, user_id: str, role: OrganizationRole) -> bool:
        cur = self._conn.execute(
            "UPDATE organization_members SET role = ? WHERE org_id = ? AND user_id = ?",
            (role.value, org_id, user_id)
        )
        self._conn.commit()
        return cur.rowcount > 0

    def remove_member(self, org_id: str, user_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM organization_members WHERE org_id = ? AND user_id = ?",
            (org_id, user_id)
        )
        self._conn.commit()
        return cur.rowcount > 0

    def accept_invitation(self, org_id: str, user_id: str) -> Optional[OrganizationMember]:
        cur = self._conn.execute("""
            UPDATE organization_members
            SET accepted_at = ?, role = COALESCE(role, 'member')
            WHERE org_id = ? AND user_id = ? AND accepted_at IS NULL
        """, (time.time(), org_id, user_id))
        self._conn.commit()
        if cur.rowcount > 0:
            return self.get_member(org_id, user_id)
        return None

    def _row_to_member(self, row: sqlite3.Row) -> OrganizationMember:
        return OrganizationMember(
            id=row["id"],
            org_id=row["org_id"],
            user_id=row["user_id"],
            role=OrganizationRole(row["role"]),
            joined_at=row["joined_at"],
            invited_by=row["invited_by"],
            accepted_at=row["accepted_at"],
        )

    # --- API Key CRUD ---

    def create_api_key(self, key: ApiKey) -> ApiKey:
        self._conn.execute("""
            INSERT INTO api_keys (id, org_id, name, key_hash, key_prefix, scopes, created_by, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            key.id, key.org_id, key.name, key.key_hash, key.key_prefix,
            json.dumps([s.value for s in key.scopes]), key.created_by,
            key.created_at, key.expires_at,
        ))
        self._conn.commit()
        return key

    def get_api_key(self, key_id: str) -> Optional[ApiKey]:
        row = self._conn.execute(
            "SELECT * FROM api_keys WHERE id = ?", (key_id,)
        ).fetchone()
        return self._row_to_api_key(row) if row else None

    def get_api_key_by_prefix(self, prefix: str) -> Optional[ApiKey]:
        row = self._conn.execute(
            "SELECT * FROM api_keys WHERE key_prefix = ? AND revoked_at IS NULL", (prefix,)
        ).fetchone()
        return self._row_to_api_key(row) if row else None

    def list_api_keys(self, org_id: str) -> List[ApiKey]:
        rows = self._conn.execute(
            "SELECT * FROM api_keys WHERE org_id = ? AND revoked_at IS NULL ORDER BY created_at DESC",
            (org_id,)
        ).fetchall()
        return [self._row_to_api_key(r) for r in rows]

    def update_api_key_last_used(self, key_id: str) -> None:
        self._conn.execute(
            "UPDATE api_keys SET last_used_at = ? WHERE id = ?",
            (time.time(), key_id)
        )
        self._conn.commit()

    def revoke_api_key(self, key_id: str) -> bool:
        cur = self._conn.execute(
            "UPDATE api_keys SET revoked_at = ? WHERE id = ?",
            (time.time(), key_id)
        )
        self._conn.commit()
        return cur.rowcount > 0

    def _row_to_api_key(self, row: sqlite3.Row) -> ApiKey:
        return ApiKey(
            id=row["id"],
            org_id=row["org_id"],
            name=row["name"],
            key_hash=row["key_hash"],
            key_prefix=row["key_prefix"],
            scopes=[ApiKeyScope(s) for s in json.loads(row["scopes"] or "[]")],
            created_by=row["created_by"],
            created_at=row["created_at"],
            last_used_at=row["last_used_at"],
            expires_at=row["expires_at"],
            revoked_at=row["revoked_at"],
        )

    # --- Usage Tracking ---

    def get_or_create_usage_record(self, org_id: str) -> UsageRecord:
        period_start, period_end = get_current_period()
        row = self._conn.execute(
            "SELECT * FROM usage_records WHERE org_id = ? AND period_start = ?",
            (org_id, period_start)
        ).fetchone()
        if row:
            return self._row_to_usage(row)

        record = UsageRecord(
            org_id=org_id,
            period_start=period_start,
            period_end=period_end,
        )
        self._conn.execute("""
            INSERT INTO usage_records (id, org_id, period_start, period_end, tokens_used, requests_made, model_breakdown, created_at, updated_at)
            VALUES (?, ?, ?, ?, 0, 0, '{}', ?, ?)
        """, (record.id, org_id, period_start, period_end, time.time(), time.time()))
        self._conn.commit()
        return record

    def increment_usage(self, org_id: str, tokens: int, requests: int = 1, model: str = "") -> UsageRecord:
        record = self.get_or_create_usage_record(org_id)
        record.tokens_used += tokens
        record.requests_made += requests
        record.updated_at = time.time()

        if model:
            breakdown = record.model_breakdown
            if model not in breakdown:
                breakdown[model] = {"tokens": 0, "requests": 0}
            breakdown[model]["tokens"] += tokens
            breakdown[model]["requests"] += requests
            record.model_breakdown = breakdown

        self._conn.execute("""
            UPDATE usage_records
            SET tokens_used = ?, requests_made = ?, model_breakdown = ?, updated_at = ?
            WHERE id = ?
        """, (record.tokens_used, record.requests_made, json.dumps(record.model_breakdown), record.updated_at, record.id))
        self._conn.commit()
        return record

    def get_usage(self, org_id: str, period_start: Optional[float] = None) -> Optional[UsageRecord]:
        if period_start is None:
            period_start, _ = get_current_period()
        row = self._conn.execute(
            "SELECT * FROM usage_records WHERE org_id = ? AND period_start = ?",
            (org_id, period_start)
        ).fetchone()
        return self._row_to_usage(row) if row else None

    def get_usage_history(self, org_id: str, months: int = 12) -> List[UsageRecord]:
        period_start, _ = get_current_period()
        cutoff = period_start - (months * 30 * 24 * 3600)
        rows = self._conn.execute(
            "SELECT * FROM usage_records WHERE org_id = ? AND period_start >= ? ORDER BY period_start DESC",
            (org_id, cutoff)
        ).fetchall()
        return [self._row_to_usage(r) for r in rows]

    def _row_to_usage(self, row: sqlite3.Row) -> UsageRecord:
        return UsageRecord(
            id=row["id"],
            org_id=row["org_id"],
            period_start=row["period_start"],
            period_end=row["period_end"],
            tokens_used=row["tokens_used"],
            requests_made=row["requests_made"],
            model_breakdown=json.loads(row["model_breakdown"] or "{}"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # --- Invitations ---

    def create_invitation(self, invitation: Invitation) -> Invitation:
        self._conn.execute("""
            INSERT INTO invitations (id, org_id, email, role, invited_by, token, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            invitation.id, invitation.org_id, invitation.email,
            invitation.role.value, invitation.invited_by,
            invitation.token, invitation.created_at, invitation.expires_at,
        ))
        self._conn.commit()
        return invitation

    def get_invitation_by_token(self, token: str) -> Optional[Invitation]:
        row = self._conn.execute(
            "SELECT * FROM invitations WHERE token = ?", (token,)
        ).fetchone()
        return self._row_to_invitation(row) if row else None

    def accept_invitation(self, token: str, user_id: str) -> Optional[Invitation]:
        invitation = self.get_invitation_by_token(token)
        if not invitation or invitation.expires_at < time.time():
            return None
        if invitation.accepted_at:
            return None

        # Create or update member
        member = self.get_member(invitation.org_id, user_id)
        if member:
            if not member.accepted_at:
                self.accept_invitation(invitation.org_id, user_id)
        else:
            member = OrganizationMember(
                org_id=invitation.org_id,
                user_id=user_id,
                role=invitation.role,
                invited_by=invitation.invited_by,
                accepted_at=time.time(),
            )
            self.add_member(member)

        # Mark invitation accepted
        self._conn.execute(
            "UPDATE invitations SET accepted_at = ? WHERE token = ?",
            (time.time(), token)
        )
        self._conn.commit()
        invitation.accepted_at = time.time()
        return invitation

    def list_invitations(self, org_id: str) -> List[Invitation]:
        rows = self._conn.execute(
            "SELECT * FROM invitations WHERE org_id = ? ORDER BY created_at DESC",
            (org_id,)
        ).fetchall()
        return [self._row_to_invitation(r) for r in rows]

    def _row_to_invitation(self, row: sqlite3.Row) -> Invitation:
        return Invitation(
            id=row["id"],
            org_id=row["org_id"],
            email=row["email"],
            role=OrganizationRole(row["role"]),
            invited_by=row["invited_by"],
            token=row["token"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            accepted_at=row["accepted_at"],
        )

    # --- Audit Logs ---

    def add_audit_log(self, log: AuditLog) -> AuditLog:
        self._conn.execute("""
            INSERT INTO audit_logs (id, org_id, user_id, action, resource_type, resource_id, metadata, ip_address, user_agent, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            log.id, log.org_id, log.user_id, log.action,
            log.resource_type, log.resource_id, json.dumps(log.metadata),
            log.ip_address, log.user_agent, log.created_at,
        ))
        self._conn.commit()
        return log

    def get_audit_logs(self, org_id: str, limit: int = 100, offset: int = 0) -> List[AuditLog]:
        rows = self._conn.execute("""
            SELECT * FROM audit_logs WHERE org_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?
        """, (org_id, limit, offset)).fetchall()
        return [self._row_to_audit(r) for r in rows]

    def _row_to_audit(self, row: sqlite3.Row) -> AuditLog:
        return AuditLog(
            id=row["id"],
            org_id=row["org_id"],
            user_id=row["user_id"],
            action=row["action"],
            resource_type=row["resource_type"],
            resource_id=row["resource_id"],
            metadata=json.loads(row["metadata"] or "{}"),
            ip_address=row["ip_address"],
            user_agent=row["user_agent"],
            created_at=row["created_at"],
        )

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "OrganizationStore":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()