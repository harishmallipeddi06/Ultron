/**
 * Organization Management Page
 * Manage organization settings, members, billing, API keys, and SSO
 */

import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  Users, Key, CreditCard, Shield, Settings, Plus, Trash2, Edit, Copy, ExternalLink,
  ChevronDown, ChevronUp, AlertCircle, CheckCircle, Loader2, Mail, UserPlus, LogOut,
  ArrowLeft, Building2, Crown, User, Eye, EyeOff, Bell, Zap, Globe, Lock, X,
} from 'lucide-react';
import { orgApiFetch } from '../lib/api';
import { useAppStore } from '../lib/store';

type Organization = {
  id: string;
  name: string;
  slug: string;
  tier: 'free' | 'pro' | 'team' | 'enterprise';
  owner_id: string;
  created_at: number;
  subscription_status: string;
  subscription_tier: string;
  subscription_current_period_end?: number;
  trial_end?: number;
  limits: Record<string, any>;
};

type Member = {
  id: string;
  user_id: string;
  user_email: string;
  user_name: string;
  role: 'owner' | 'admin' | 'member' | 'viewer';
  joined_at: number;
  invited_by?: string;
};

type ApiKey = {
  id: string;
  name: string;
  key_prefix: string;
  key_full?: string;
  scopes: string[];
  created_at: number;
  last_used_at?: number;
  expires_at?: number;
  revoked_at?: number;
};

type Invitation = {
  id: string;
  email: string;
  role: 'owner' | 'admin' | 'member' | 'viewer';
  created_at: number;
  expires_at: number;
  accepted_at?: number;
};

type Usage = {
  tokens_used: number;
  requests_made: number;
  model_breakdown: Record<string, { tokens: number; requests: number }>;
  limits: Record<string, any>;
  utilization_pct: Record<string, number>;
};

type Subscription = {
  tier: string;
  status: string;
  current_period_end?: number;
  trial_end?: number;
  limits: Record<string, any>;
  stripe?: {
    subscription_id?: string;
    customer_id?: string;
    cancel_at_period_end?: boolean;
  };
};

type PricingTier = {
  tier: string;
  name: string;
  monthly_cents: number;
  annual_cents: number;
  features: string[];
  limits: Record<string, any>;
  custom?: boolean;
};

const ROLE_COLORS = {
  owner: 'gold',
  admin: 'purple',
  member: 'green',
  viewer: 'gray',
};

const ROLE_LABELS = {
  owner: 'Owner',
  admin: 'Admin',
  member: 'Member',
  viewer: 'Viewer',
};

const SCOPE_LABELS: Record<string, string> = {
  chat: 'Chat',
  agents: 'Agents',
  memory: 'Memory',
  skills: 'Skills',
  admin: 'Admin',
  all: 'All Access',
};

export function OrganizationPage() {
  const navigate = useNavigate();
  const { orgId } = useParams<{ orgId: string }>();
  const { settings } = useAppStore();

  // State
  const [org, setOrg] = useState<Organization | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKey[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [pricing, setPricing] = useState<PricingTier[]>([]);
  const [ssoProviders, setSsoProviders] = useState<Array<{name: string; display_name: string}>>([]);
  const [activeTab, setActiveTab] = useState<'overview' | 'members' | 'api-keys' | 'billing' | 'sso' | 'audit'>('overview');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Modal states
  const [showInviteModal, setShowInviteModal] = useState(false);
  const [showCreateKeyModal, setShowCreateKeyModal] = useState(false);
  const [showUpgradeModal, setShowUpgradeModal] = useState(false);
  const [newKey, setNewKey] = useState<{name: string; scopes: string[]; expires_in_days?: number}>({name: '', scopes: ['chat']});
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'admin' | 'member' | 'viewer'>('member');
  const [selectedTier, setSelectedTier] = useState<'pro' | 'team'>('pro');
  const [billingCycle, setBillingCycle] = useState<'monthly' | 'annual'>('monthly');

  // Fetch data
  const fetchOrg = async () => {
    if (!orgId) return;
    try {
      const [orgRes, membersRes, keysRes, invitesRes, usageRes, subRes, pricingRes, ssoRes] = await Promise.all([
        orgApiFetch(`/v1/orgs/${orgId}`),
        orgApiFetch(`/v1/orgs/${orgId}/members`),
        orgApiFetch(`/v1/orgs/${orgId}/api-keys`),
        orgApiFetch(`/v1/orgs/${orgId}/invitations`),
        orgApiFetch(`/v1/orgs/${orgId}/usage`),
        orgApiFetch(`/v1/orgs/${orgId}/subscription`),
        orgApiFetch('/v1/orgs/pricing'),
        orgApiFetch('/v1/orgs/sso/providers'),
      ]);
      const [orgData, membersData, keysData, invitesData, usageData, subData, pricingData, ssoData] = await Promise.all([
        orgRes.json(),
        membersRes.json(),
        keysRes.json(),
        invitesRes.json(),
        usageRes.json(),
        subRes.json(),
        pricingRes.json(),
        ssoRes.json(),
      ]);
      setOrg(orgData);
      setMembers(membersData);
      setApiKeys(keysData);
      setInvitations(invitesData);
      setUsage(usageData);
      setSubscription(subData);
      setPricing(pricingData.tiers);
      setSsoProviders(ssoData.providers);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load organization');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOrg();
  }, [orgId]);

  const handleCreateApiKey = async () => {
    if (!newKey.name.trim()) return;
    try {
      setSaving(true);
      const res = await orgApiFetch(`/v1/orgs/${orgId}/api-keys`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newKey),
      });
      const data = await res.json();
      setApiKeys([data, ...apiKeys]);
      setNewKey({name: '', scopes: ['chat']});
      setShowCreateKeyModal(false);
      alert(`API Key created! Save it now:\n\n${data.key_full}`);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to create API key');
    } finally {
      setSaving(false);
    }
  };

  const handleRevokeKey = async (keyId: string) => {
    if (!confirm('Revoke this API key? This cannot be undone.')) return;
    try {
      await orgApiFetch(`/v1/orgs/${orgId}/api-keys/${keyId}`, { method: 'DELETE' });
      setApiKeys(apiKeys.filter(k => k.id !== keyId));
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to revoke API key');
    }
  };

  const handleInvite = async () => {
    if (!inviteEmail.trim()) return;
    try {
      setSaving(true);
      const res = await orgApiFetch(`/v1/orgs/${orgId}/invitations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({email: inviteEmail, role: inviteRole}),
      });
      const data = await res.json();
      setInvitations([data, ...invitations]);
      setInviteEmail('');
      setShowInviteModal(false);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to send invitation');
    } finally {
      setSaving(false);
    }
  };

  const handleRevokeInvite = async (inviteId: string) => {
    try {
      await orgApiFetch(`/v1/orgs/${orgId}/invitations/${inviteId}`, { method: 'DELETE' });
      setInvitations(invitations.filter(i => i.id !== inviteId));
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to revoke invitation');
    }
  };

  const handleUpdateMemberRole = async (userId: string, role: Member['role']) => {
    try {
      await orgApiFetch(`/v1/orgs/${orgId}/members/${userId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({role}),
      });
      setMembers(members.map(m => m.user_id === userId ? {...m, role} : m));
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update role');
    }
  };

  const handleRemoveMember = async (userId: string) => {
    if (!confirm('Remove this member?')) return;
    try {
      await orgApiFetch(`/v1/orgs/${orgId}/members/${userId}`, { method: 'DELETE' });
      setMembers(members.filter(m => m.user_id !== userId));
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to remove member');
    }
  };

  const handleUpgrade = async () => {
    try {
      setSaving(true);
      const res = await orgApiFetch(`/v1/orgs/${orgId}/subscription/checkout`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tier: selectedTier, billing_cycle: billingCycle }),
      });
      const data = await res.json();
      window.location.href = data.url;
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to create checkout session');
    } finally {
      setSaving(false);
    }
  };

  const handlePortal = async () => {
    try {
      const res = await orgApiFetch(`/v1/orgs/${orgId}/subscription/portal`, {
        method: 'POST',
      });
      const data = await res.json();
      window.location.href = data.url;
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to open billing portal');
    }
  };

  const handleCancelSub = async () => {
    if (!confirm('Cancel subscription? Access continues until period ends.')) return;
    try {
      await orgApiFetch(`/v1/orgs/${orgId}/subscription/cancel`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({at_period_end: true}),
      });
      fetchOrg();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to cancel subscription');
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    alert('Copied!');
  };

  const formatDate = (ts: number) => new Date(ts * 1000).toLocaleDateString();
  const formatNumber = (n: number) => n.toLocaleString();
  const formatBytes = (bytes: number) => {
    if (bytes >= 1e9) return (bytes / 1e9).toFixed(1) + 'B';
    if (bytes >= 1e6) return (bytes / 1e6).toFixed(1) + 'M';
    if (bytes >= 1e3) return (bytes / 1e3).toFixed(1) + 'K';
    return bytes.toString();
  };

  const getTierColor = (tier: string) => {
    switch (tier) {
      case 'free': return 'gray';
      case 'pro': return 'blue';
      case 'team': return 'purple';
      case 'enterprise': return 'gold';
      default: return 'gray';
    }
  };

  // Get user ID from localStorage (same as orgAuthHeaders)
  const getUserId = () => {
    let userId = localStorage.getItem('openjarvis.userId');
    if (!userId) {
      userId = 'user_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
      localStorage.setItem('openjarvis.userId', userId);
    }
    return userId;
  };

  const currentUserId = getUserId();

  if (loading) {
    return <div className="org-page" style={styles.container}>Loading...</div>;
  }

  if (!org) {
    return <div className="org-page" style={styles.container}>Organization not found</div>;
  }

  const isOwner = members.find(m => m.user_id === currentUserId)?.role === 'owner';
  const isAdmin = ['owner', 'admin'].includes(members.find(m => m.user_id === currentUserId)?.role || '');

  return (
    <div className="org-page" style={styles.container}>
      <style>{orgPageStyles}</style>

      {/* Header */}
      <header style={styles.header}>
        <button onClick={() => navigate(-1)} style={styles.backBtn}>
          <ArrowLeft size={20} />
        </button>
        <div style={styles.headerInfo}>
          <h1 style={styles.orgName}>{org.name}</h1>
          <div style={styles.badges}>
            <span style={{
              ...styles.badge,
              background: getTierColor(org.subscription_tier),
            }}>
              {org.subscription_tier.charAt(0).toUpperCase() + org.subscription_tier.slice(1)}
            </span>
            <span style={styles.badge}>{org.subscription_status}</span>
          </div>
        </div>
        <div style={styles.headerActions}>
          {subscription?.stripe?.subscription_id && (
            <button onClick={handlePortal} style={styles.btnSecondary}>
              <CreditCard size={16} /> Manage Billing
            </button>
          )}
          {!subscription?.stripe?.subscription_id && org.subscription_tier === 'free' && (
            <button onClick={() => setShowUpgradeModal(true)} style={styles.btnPrimary}>
              <Zap size={16} /> Upgrade
            </button>
          )}
        </div>
      </header>

      {/* Tabs */}
      <nav style={styles.tabs}>
        {[
          {id: 'overview', label: 'Overview', icon: Building2},
          {id: 'members', label: 'Members', icon: Users, adminOnly: true},
          {id: 'api-keys', label: 'API Keys', icon: Key, adminOnly: true},
          {id: 'billing', label: 'Billing', icon: CreditCard, adminOnly: true},
          {id: 'sso', label: 'SSO', icon: Shield, adminOnly: true, enterpriseOnly: true},
          {id: 'audit', label: 'Audit Logs', icon: Bell, adminOnly: true, enterpriseOnly: true},
        ].map(tab => {
          if (tab.adminOnly && !isAdmin) return null;
          if (tab.enterpriseOnly && org.subscription_tier !== 'enterprise') return null;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              style={{
                ...styles.tab,
                ...(activeTab === tab.id ? styles.tabActive : {}),
              }}
            >
              <tab.icon size={16} />
              {tab.label}
            </button>
          );
        })}
      </nav>

      {/* Error Toast */}
      {error && (
        <div style={styles.toast}>
          <AlertCircle size={20} />
          {error}
          <button onClick={() => setError(null)} style={styles.toastClose}>×</button>
        </div>
      )}

      {/* Tab Content */}
      <main style={styles.main}>

        {/* Overview Tab */}
        {activeTab === 'overview' && (
          <div style={styles.tabContent}>
            <section style={styles.section}>
              <h2>Usage This Month</h2>
              {usage && (
                <div style={styles.usageGrid}>
                  <div style={styles.usageCard}>
                    <div style={styles.usageLabel}>Tokens Used</div>
                    <div style={styles.usageValue}>
                      {formatNumber(usage.tokens_used)} / {formatNumber(usage.limits.max_monthly_tokens || 0)}
                    </div>
                    <div style={{
                      ...styles.progressBar,
                      background: usage.utilization_pct.tokens > 80 ? 'red' : 'green',
                    }}>
                      <div style={{
                        ...styles.progressFill,
                        width: `${Math.min(usage.utilization_pct.tokens, 100)}%`,
                      }} />
                    </div>
                  </div>
                  <div style={styles.usageCard}>
                    <div style={styles.usageLabel}>Requests</div>
                    <div style={styles.usageValue}>
                      {formatNumber(usage.requests_made)} / {formatNumber(usage.limits.max_monthly_requests || 0)}
                    </div>
                    <div style={styles.progressBar}>
                      <div style={{
                        ...styles.progressFill,
                        width: `${Math.min(usage.utilization_pct.requests, 100)}%`,
                      }} />
                    </div>
                  </div>
                  <div style={styles.usageCard}>
                    <div style={styles.usageLabel}>Members</div>
                    <div style={styles.usageValue}>
                      {members.length} / {usage.limits.max_members === -1 ? '∞' : usage.limits.max_members}
                    </div>
                  </div>
                  <div style={styles.usageCard}>
                    <div style={styles.usageLabel}>API Keys</div>
                    <div style={styles.usageValue}>
                      {apiKeys.length} / {usage.limits.max_api_keys === -1 ? '∞' : usage.limits.max_api_keys}
                    </div>
                  </div>
                </div>
              )}
            </section>

            {usage && Object.keys(usage.model_breakdown).length > 0 && (
              <section style={styles.section}>
                <h2>Model Breakdown</h2>
                <table style={styles.table}>
                  <thead>
                    <tr><th>Model</th><th>Tokens</th><th>Requests</th></tr>
                  </thead>
                  <tbody>
                    {Object.entries(usage.model_breakdown).map(([model, data]) => (
                      <tr key={model}>
                        <td>{model}</td>
                        <td>{formatNumber(data.tokens)}</td>
                        <td>{formatNumber(data.requests)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}

            <section style={styles.section}>
              <h2>Organization Info</h2>
              <dl style={styles.infoList}>
                <div><dt>ID</dt><dd>{org.id}</dd></div>
                <div><dt>Slug</dt><dd>{org.slug}</dd></div>
                <div><dt>Created</dt><dd>{formatDate(org.created_at)}</dd></div>
                <div><dt>Owner</dt><dd>{org.owner_id}</dd></div>
                {subscription?.current_period_end && (
                  <div><dt>Period Ends</dt><dd>{formatDate(subscription.current_period_end)}</dd></div>
                )}
                {subscription?.trial_end && (
                  <div><dt>Trial Ends</dt><dd>{formatDate(subscription.trial_end)}</dd></div>
                )}
              </dl>
            </section>
          </div>
        )}

        {/* Members Tab */}
        {activeTab === 'members' && (
          <div style={styles.tabContent}>
            <div style={styles.sectionHeader}>
              <h2>Members</h2>
              <button onClick={() => setShowInviteModal(true)} style={styles.btnPrimary}>
                <UserPlus size={16} /> Invite
              </button>
            </div>
            <table style={styles.table}>
              <thead>
                <tr><th>Member</th><th>Role</th><th>Joined</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {members.map(member => (
                  <tr key={member.id}>
                    <td>
                      <div style={styles.memberCell}>
                        <div style={styles.avatar}>{member.user_name[0].toUpperCase()}</div>
                        <div>
                          <div style={styles.memberName}>{member.user_name}</div>
                          <div style={styles.memberEmail}>{member.user_email}</div>
                        </div>
                      </div>
                    </td>
                    <td>
                      <select
                        value={member.role}
                        onChange={e => handleUpdateMemberRole(member.user_id, e.target.value as any)}
                        disabled={member.role === 'owner' || (member.user_id === currentUserId && (member.role as Member['role']) === 'owner')}
                        style={styles.roleSelect}
                      >
                        <option value="admin">Admin</option>
                        <option value="member">Member</option>
                        <option value="viewer">Viewer</option>
                      </select>
                    </td>
                    <td>{formatDate(member.joined_at)}</td>
                    <td>
                      {member.user_id !== currentUserId && (
                        <button
                          onClick={() => handleRemoveMember(member.user_id)}
                          style={styles.btnDanger}
                          disabled={member.role === 'owner'}
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {invitations.length > 0 && (
              <div style={styles.section}>
                <h3>Pending Invitations</h3>
                <table style={styles.table}>
                  <thead>
                    <tr><th>Email</th><th>Role</th><th>Expires</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {invitations.map(inv => (
                      <tr key={inv.id}>
                        <td>{inv.email}</td>
                        <td><span style={{...styles.badge, background: ROLE_COLORS[inv.role]}}>{ROLE_LABELS[inv.role]}</span></td>
                        <td>{formatDate(inv.expires_at)}</td>
                        <td>
                          <button onClick={() => handleRevokeInvite(inv.id)} style={styles.btnDanger}>
                            <Trash2 size={14} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* API Keys Tab */}
        {activeTab === 'api-keys' && (
          <div style={styles.tabContent}>
            <div style={styles.sectionHeader}>
              <h2>API Keys</h2>
              <button onClick={() => setShowCreateKeyModal(true)} style={styles.btnPrimary}>
                <Plus size={16} /> Create Key
              </button>
            </div>
            {apiKeys.length === 0 ? (
              <div style={styles.emptyState}>
                <Key size={48} />
                <p>No API keys yet</p>
                <button onClick={() => setShowCreateKeyModal(true)} style={styles.btnPrimary}>
                  Create your first key
                </button>
              </div>
            ) : (
              <table style={styles.table}>
                <thead>
                  <tr><th>Name</th><th>Prefix</th><th>Scopes</th><th>Created</th><th>Last Used</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {apiKeys.map(key => (
                    <tr key={key.id}>
                      <td>{key.name}</td>
                      <td><code>{key.key_prefix}••••••••</code></td>
                      <td>
                        <div style={styles.scopes}>
                          {key.scopes.map(s => (
                            <span key={s} style={styles.scopeTag}>{SCOPE_LABELS[s] || s}</span>
                          ))}
                        </div>
                      </td>
                      <td>{formatDate(key.created_at)}</td>
                      <td>{key.last_used_at ? formatDate(key.last_used_at) : 'Never'}</td>
                      <td>
                        {key.key_full && (
                          <button onClick={() => copyToClipboard(key.key_full!)} style={styles.btnGhost}>
                            <Copy size={14} />
                          </button>
                        )}
                        <button onClick={() => handleRevokeKey(key.id)} style={styles.btnDanger}>
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {/* Billing Tab */}
        {activeTab === 'billing' && (
          <div style={styles.tabContent}>
            {subscription?.stripe?.subscription_id ? (
              <div style={styles.billingActive}>
                <div style={styles.currentPlan}>
                  <h3>Current Plan</h3>
                  <div style={styles.planCard}>
                    <div style={styles.planName}>
                      {pricing.find(p => p.tier === subscription.tier)?.name || subscription.tier}
                    </div>
                    <div style={styles.planStatus}>
                      Status: <strong>{subscription.status}</strong>
                    </div>
                    {subscription.current_period_end && (
                      <div style={styles.planPeriod}>
                        Renews: {formatDate(subscription.current_period_end)}
                      </div>
                    )}
                    <div style={styles.planActions}>
                      <button onClick={handlePortal} style={styles.btnSecondary}>
                        <CreditCard size={16} /> Manage in Stripe
                      </button>
                      <button onClick={handleCancelSub} style={styles.btnDanger}>
                        <X size={16} /> Cancel Subscription
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div style={styles.billingUpgrade}>
                <h3>Upgrade Your Plan</h3>
                <div style={styles.pricingCards}>
                  {pricing.filter(p => p.tier !== 'free' && p.tier !== 'enterprise').map(tier => (
                    <div key={tier.tier} style={{
                      ...styles.pricingCard,
                      ...(selectedTier === tier.tier ? styles.pricingCardSelected : {}),
                    }} onClick={() => setSelectedTier(tier.tier as any)}>
                      <div style={styles.pricingName}>{tier.name}</div>
                      <div style={styles.pricingPrice}>
                        ${(billingCycle === 'monthly' ? tier.monthly_cents : tier.annual_cents / 12).toFixed(0)}
                        <span>/mo</span>
                      </div>
                      <div style={styles.pricingPeriod}>
                        {billingCycle === 'annual' ? `Billed $${tier.annual_cents / 100}/yr` : 'Billed monthly'}
                      </div>
                      <ul style={styles.pricingFeatures}>
                        {tier.features.map(f => <li key={f}>{f}</li>)}
                      </ul>
                    </div>
                  ))}
                </div>
                <div style={styles.billingOptions}>
                  <label style={styles.cycleToggle}>
                    <input
                      type="radio"
                      checked={billingCycle === 'monthly'}
                      onChange={() => setBillingCycle('monthly')}
                    />
                    Monthly
                  </label>
                  <label style={styles.cycleToggle}>
                    <input
                      type="radio"
                      checked={billingCycle === 'annual'}
                      onChange={() => setBillingCycle('annual')}
                    />
                    Annual (save ~17%)
                  </label>
                </div>
                <button onClick={handleUpgrade} style={styles.btnPrimary} disabled={saving}>
                  {saving ? <Loader2 size={16} className="spin" /> : `Upgrade to ${pricing.find(p => p.tier === selectedTier)?.name}`}
                </button>
              </div>
            )}
          </div>
        )}

        {/* SSO Tab */}
        {activeTab === 'sso' && (
          <div style={styles.tabContent}>
            <h2>Single Sign-On (SSO)</h2>
            {ssoProviders.length === 0 ? (
              <div style={styles.emptyState}>
                <Globe size={48} />
                <p>No SSO providers configured</p>
                <p style={styles.muted}>Configure OIDC providers in server environment variables</p>
              </div>
            ) : (
              <div style={styles.ssoProviders}>
                {ssoProviders.map(p => (
                  <div key={p.name} style={styles.ssoCard}>
                    <div style={styles.ssoInfo}>
                      <span style={styles.ssoIcon}>
                        {p.name === 'google' && 'G'}
                        {p.name === 'microsoft' && 'M'}
                        {p.name === 'okta' && 'O'}
                        {!['google','microsoft','okta'].includes(p.name) && p.display_name[0]}
                      </span>
                      <div>
                        <strong>{p.display_name}</strong>
                        <div style={styles.muted}>OIDC Provider</div>
                      </div>
                    </div>
                    <a
                      href={`/v1/orgs/${orgId}/sso/login/${p.name}`}
                      style={styles.btnSecondary}
                    >
                      <LogOut size={16} /> Test Login
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Audit Logs Tab */}
        {activeTab === 'audit' && (
          <div style={styles.tabContent}>
            <h2>Audit Logs</h2>
            <p style={styles.muted}>Audit logs require Enterprise tier</p>
          </div>
        )}

      </main>

      {/* Modals */}
      {showCreateKeyModal && (
        <div className="modal-backdrop" onClick={() => setShowCreateKeyModal(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={styles.modal}>
            <h3>Create API Key</h3>
            <input
              placeholder="Key name (e.g., Production Server)"
              value={newKey.name}
              onChange={e => setNewKey({...newKey, name: e.target.value})}
              style={styles.modalInput}
              autoFocus
            />
            <div style={styles.modalSection}>
              <label>Scopes</label>
              {['chat', 'agents', 'memory', 'skills', 'admin'].map(scope => (
                <label key={scope} style={styles.scopeCheckbox}>
                  <input
                    type="checkbox"
                    checked={newKey.scopes.includes(scope)}
                    onChange={e => setNewKey({
                      ...newKey,
                      scopes: e.target.checked
                        ? [...newKey.scopes, scope]
                        : newKey.scopes.filter(s => s !== scope),
                    })}
                  />
                  {SCOPE_LABELS[scope]}
                </label>
              ))}
            </div>
            <div style={styles.modalSection}>
              <label>Expires in (days, optional)</label>
              <input
                type="number"
                min="1"
                max="365"
                placeholder="Never expires"
                value={newKey.expires_in_days || ''}
                onChange={e => setNewKey({...newKey, expires_in_days: parseInt(e.target.value) || undefined})}
                style={styles.modalInput}
              />
            </div>
            <div style={styles.modalActions}>
              <button onClick={() => setShowCreateKeyModal(false)} style={styles.btnSecondary}>Cancel</button>
              <button onClick={handleCreateApiKey} style={styles.btnPrimary} disabled={saving || !newKey.name.trim()}>
                {saving ? <Loader2 size={16} className="spin" /> : 'Create Key'}
              </button>
            </div>
          </div>
        </div>
      )}

      {showInviteModal && (
        <div className="modal-backdrop" onClick={() => setShowInviteModal(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={styles.modal}>
            <h3>Invite Member</h3>
            <input
              type="email"
              placeholder="Email address"
              value={inviteEmail}
              onChange={e => setInviteEmail(e.target.value)}
              style={styles.modalInput}
              autoFocus
            />
            <div style={styles.modalSection}>
              <label>Role</label>
              <select value={inviteRole} onChange={e => setInviteRole(e.target.value as any)} style={styles.modalInput}>
                <option value="admin">Admin</option>
                <option value="member">Member</option>
                <option value="viewer">Viewer</option>
              </select>
            </div>
            <div style={styles.modalActions}>
              <button onClick={() => setShowInviteModal(false)} style={styles.btnSecondary}>Cancel</button>
              <button onClick={handleInvite} style={styles.btnPrimary} disabled={saving || !inviteEmail.trim()}>
                {saving ? <Loader2 size={16} className="spin" /> : 'Send Invitation'}
              </button>
            </div>
          </div>
        </div>
      )}

      {showUpgradeModal && (
        <div className="modal-backdrop" onClick={() => setShowUpgradeModal(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={styles.modal}>
            <h3>Upgrade Plan</h3>
            <div style={styles.pricingCards}>
              {pricing.filter(p => p.tier !== 'free' && p.tier !== 'enterprise').map(tier => (
                <div key={tier.tier} style={{
                  ...styles.pricingCard,
                  ...(selectedTier === tier.tier ? styles.pricingCardSelected : {}),
                }} onClick={() => setSelectedTier(tier.tier as any)}>
                  <div style={styles.pricingName}>{tier.name}</div>
                  <div style={styles.pricingPrice}>
                    ${(billingCycle === 'monthly' ? tier.monthly_cents : tier.annual_cents / 12).toFixed(0)}
                    <span>/mo</span>
                  </div>
                  <ul style={styles.pricingFeatures}>
                    {tier.features.map(f => <li key={f}>{f}</li>)}
                  </ul>
                </div>
              ))}
            </div>
            <div style={styles.billingOptions}>
              <label style={styles.cycleToggle}>
                <input
                  type="radio"
                  checked={billingCycle === 'monthly'}
                  onChange={() => setBillingCycle('monthly')}
                />
                Monthly
              </label>
              <label style={styles.cycleToggle}>
                <input
                  type="radio"
                  checked={billingCycle === 'annual'}
                  onChange={() => setBillingCycle('annual')}
                />
                Annual (save ~17%)
              </label>
            </div>
            <div style={styles.modalActions}>
              <button onClick={() => setShowUpgradeModal(false)} style={styles.btnSecondary}>Cancel</button>
              <button onClick={handleUpgrade} style={styles.btnPrimary} disabled={saving}>
                {saving ? <Loader2 size={16} className="spin" /> : `Upgrade to ${pricing.find(p => p.tier === selectedTier)?.name}`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// Styles
const styles: Record<string, React.CSSProperties> = {
  container: {
    minHeight: '100vh',
    background: 'var(--color-bg)',
    color: 'var(--color-text)',
    fontFamily: 'system-ui, sans-serif',
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    gap: 16,
    padding: '16px 24px',
    borderBottom: '1px solid var(--color-border)',
    background: 'var(--color-bg-secondary)',
  },
  backBtn: {
    background: 'none',
    border: '1px solid var(--color-border)',
    borderRadius: 8,
    padding: 8,
    cursor: 'pointer',
    color: 'var(--color-text)',
  },
  headerInfo: {flex: 1},
  orgName: {margin: 0, fontSize: 24, fontWeight: 600},
  badges: {display: 'flex', gap: 8, marginTop: 4},
  badge: {
    padding: '2px 8px',
    borderRadius: 4,
    fontSize: 11,
    fontWeight: 600,
    textTransform: 'uppercase',
    color: '#000',
  },
  headerActions: {display: 'flex', gap: 12},
  btnPrimary: {
    background: 'var(--color-accent)',
    color: '#000',
    border: 'none',
    borderRadius: 8,
    padding: '10px 16px',
    fontWeight: 600,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: 8,
  },
  btnSecondary: {
    background: 'var(--color-bg-tertiary)',
    color: 'var(--color-text)',
    border: '1px solid var(--color-border)',
    borderRadius: 8,
    padding: '10px 16px',
    fontWeight: 600,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: 8,
  },
  btnDanger: {
    background: 'rgba(255, 60, 60, 0.1)',
    color: '#ff3c3c',
    border: '1px solid rgba(255, 60, 60, 0.3)',
    borderRadius: 8,
    padding: '8px 12px',
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: 6,
  },
  btnGhost: {
    background: 'none',
    border: 'none',
    color: 'var(--color-text-tertiary)',
    padding: 8,
    cursor: 'pointer',
    borderRadius: 4,
  },
  tabs: {
    display: 'flex',
    gap: 4,
    padding: '0 24px',
    borderBottom: '1px solid var(--color-border)',
    overflowX: 'auto',
  },
  tab: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    padding: '12px 16px',
    background: 'none',
    border: 'none',
    borderBottom: '2px solid transparent',
    color: 'var(--color-text-secondary)',
    fontSize: 14,
    fontWeight: 500,
    cursor: 'pointer',
    whiteSpace: 'nowrap',
  },
  tabActive: {
    color: 'var(--color-accent)',
    borderBottomColor: 'var(--color-accent)',
  },
  toast: {
    position: 'fixed',
    top: 80,
    right: 24,
    zIndex: 100,
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    background: 'rgba(255, 60, 60, 0.15)',
    border: '1px solid #ff3c3c',
    borderRadius: 8,
    padding: '12px 16px',
    color: '#ff3c3c',
    animation: 'slideIn 0.3s ease',
  },
  toastClose: {
    background: 'none',
    border: 'none',
    color: 'inherit',
    fontSize: 18,
    cursor: 'pointer',
    marginLeft: 8,
  },
  main: {flex: 1, padding: 24},
  tabContent: {animation: 'fadeIn 0.2s ease'},
  section: {marginBottom: 32},
  sectionHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  emptyState: {
    textAlign: 'center',
    padding: 48,
    color: 'var(--color-text-tertiary)',
  },
  muted: {color: 'var(--color-text-tertiary)', fontSize: 14},
  usageGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
    gap: 16,
  },
  usageCard: {
    background: 'var(--color-bg-secondary)',
    border: '1px solid var(--color-border)',
    borderRadius: 12,
    padding: 16,
  },
  usageLabel: {fontSize: 12, color: 'var(--color-text-tertiary)', textTransform: 'uppercase'},
  usageValue: {fontSize: 18, fontWeight: 600, marginTop: 4},
  progressBar: {
    height: 6,
    background: 'var(--color-bg-tertiary)',
    borderRadius: 3,
    marginTop: 8,
    overflow: 'hidden',
  },
  progressFill: {height: '100%', borderRadius: 3, transition: 'width 0.3s'},
  table: {width: '100%', borderCollapse: 'collapse', fontSize: 14},
  'table th': {textAlign: 'left', padding: '12px', borderBottom: '1px solid var(--color-border)', color: 'var(--color-text-secondary)', fontWeight: 600},
  'table td': {padding: '12px', borderBottom: '1px solid var(--color-border)'},
  memberCell: {display: 'flex', alignItems: 'center', gap: 12},
  avatar: {width: 32, height: 32, borderRadius: '50%', background: 'var(--color-accent)', color: '#000', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 600},
  memberName: {fontWeight: 500},
  memberEmail: {fontSize: 12, color: 'var(--color-text-tertiary)'},
  roleSelect: {padding: '6px 10px', borderRadius: 6, border: '1px solid var(--color-border)', background: 'var(--color-bg)', color: 'var(--color-text)'},
  scopes: {display: 'flex', flexWrap: 'wrap', gap: 4},
  scopeTag: {fontSize: 11, padding: '2px 8px', borderRadius: 4, background: 'var(--color-bg-tertiary)', color: 'var(--color-text-secondary)'},
  infoList: {display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16},
  'infoList dt': {fontSize: 12, color: 'var(--color-text-tertiary)', textTransform: 'uppercase'},
  'infoList dd': {margin: '4px 0 0', fontFamily: 'monospace', fontSize: 13, wordBreak: 'break-all'},
  billingActive: {maxWidth: 400},
  currentPlan: {background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)', borderRadius: 12, padding: 24},
  planCard: {},
  planName: {fontSize: 20, fontWeight: 600, marginBottom: 8},
  planStatus: {marginBottom: 8},
  planPeriod: {color: 'var(--color-text-secondary)', marginBottom: 16},
  planActions: {display: 'flex', gap: 12, flexWrap: 'wrap'},
  billingUpgrade: {maxWidth: 800},
  pricingCards: {display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 16, marginBottom: 24},
  pricingCard: {
    background: 'var(--color-bg-secondary)',
    border: '1px solid var(--color-border)',
    borderRadius: 12,
    padding: 24,
    cursor: 'pointer',
    transition: 'all 0.2s',
  },
  pricingCardSelected: {borderColor: 'var(--color-accent)', boxShadow: '0 0 0 2px var(--color-accent)'},
  pricingName: {fontSize: 18, fontWeight: 600, marginBottom: 8},
  pricingPrice: {fontSize: 32, fontWeight: 700, marginBottom: 4},
  pricingPriceSpan: {fontSize: 16, fontWeight: 400, color: 'var(--color-text-secondary)'},
  pricingPeriod: {color: 'var(--color-text-tertiary)', fontSize: 13, marginBottom: 16},
  pricingFeatures: {listStyle: 'none', padding: 0, margin: 0},
  pricingFeaturesLi: {padding: '8px 0', borderBottom: '1px solid var(--color-border)', display: 'flex', alignItems: 'center', gap: 8},
  billingOptions: {display: 'flex', gap: 24, marginBottom: 24},
  cycleToggle: {display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer'},
  ssoProviders: {display: 'flex', flexDirection: 'column', gap: 12, maxWidth: 600},
  ssoCard: {display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: 16, background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)', borderRadius: 12},
  ssoInfo: {display: 'flex', alignItems: 'center', gap: 12},
  ssoIcon: {width: 40, height: 40, borderRadius: 8, background: 'var(--color-accent)', color: '#000', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700},
  modalBackdrop: {position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: 24},
  modal: {background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)', borderRadius: 16, padding: 24, minWidth: 400, maxWidth: 500, maxHeight: '90vh', overflow: 'auto'},
  modalInput: {width: '100%', padding: '10px 12px', borderRadius: 8, border: '1px solid var(--color-border)', background: 'var(--color-bg)', color: 'var(--color-text)', fontSize: 14, marginTop: 8},
  modalSection: {marginTop: 16},
  scopeCheckbox: {display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8, cursor: 'pointer'},
  modalActions: {display: 'flex', justifyContent: 'flex-end', gap: 12, marginTop: 24},
};

const orgPageStyles = `
  @keyframes slideIn { from { opacity: 0; transform: translateX(20px); } to { opacity: 1; transform: none; } }
  @keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
  .spin { animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
`;