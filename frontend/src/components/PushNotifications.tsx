/**
 * Push Notifications Settings Component
 * Configure Web Push notifications for mobile companion
 */

import { useState, useEffect } from 'react';
import { Bell, BellOff, CheckCircle, AlertCircle, Loader2, Smartphone, Globe, Settings } from 'lucide-react';
import { usePushNotifications, isPushSupported, requestNotificationPermission, initializePush } from '../lib/push';

export function PushNotificationsSettings() {
  const { isSupported, permission, isSubscribed, subscription, enable, disable } = usePushNotifications();
  const [isEnabling, setIsEnabling] = useState(false);
  const [isDisabling, setIsDisabling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [serverConfigured, setServerConfigured] = useState(false);
  const [subscriptionDetails, setSubscriptionDetails] = useState<string | null>(null);

  // Check if push server is configured
  useEffect(() => {
    checkServerConfig();
    if (subscription) {
      setSubscriptionDetails(JSON.stringify(subscription, null, 2));
    }
  }, [subscription]);

  const checkServerConfig = async () => {
    try {
      const response = await fetch('/api/push/status');
      setServerConfigured(response.ok);
    } catch {
      setServerConfigured(false);
    }
  };

  const handleEnable = async () => {
    setIsEnabling(true);
    setError(null);
    try {
      const success = await enable();
      if (!success) {
        setError('Failed to enable push notifications. Please check permissions and server configuration.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setIsEnabling(false);
    }
  };

  const handleDisable = async () => {
    setIsDisabling(true);
    setError(null);
    try {
      await disable();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setIsDisabling(false);
    }
  };

  const handleRequestPermission = async () => {
    setError(null);
    const perm = await requestNotificationPermission();
    if (perm === 'denied') {
      setError('Notification permission denied. Please enable in browser settings.');
    }
  };

  const copySubscription = async () => {
    if (subscriptionDetails) {
      await navigator.clipboard.writeText(subscriptionDetails);
    }
  };

  if (!isSupported) {
    return (
      <div style={{ padding: 16, border: '1px solid var(--color-border)', borderRadius: 8, background: 'var(--color-bg-secondary)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: 'var(--color-text-tertiary)' }}>
          <AlertCircle size={20} />
          <div>
            <strong>Push Notifications Not Supported</strong>
            <p style={{ margin: '4px 0 0', fontSize: 13 }}>
              Your browser doesn't support Web Push API.
              Push notifications require a modern browser with Service Worker support.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Status Card */}
      <div style={{
        padding: 16, border: '1px solid var(--color-border)', borderRadius: 8,
        background: isSubscribed ? 'rgba(61,255,168,0.1)' : 'var(--color-bg-secondary)'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{
              width: 44, height: 44, borderRadius: '50%', display: 'flex',
              alignItems: 'center', justifyContent: 'center',
              background: isSubscribed ? 'rgba(61,255,168,0.2)' : 'rgba(255,107,53,0.1)'
            }}>
              {isSubscribed ? <Bell size={20} style={{ color: '#3dffa8' }} /> : <BellOff size={20} style={{ color: '#ff6b35' }} />}
            </div>
            <div>
              <strong style={{ fontSize: 15 }}>Push Notifications</strong>
              <p style={{ margin: '2px 0 0', fontSize: 12, color: 'var(--color-text-tertiary)' }}>
                {isSubscribed ? 'Active and receiving' : 'Not configured'}
              </p>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{
              padding: '4px 10px', borderRadius: 999, fontSize: 11, fontWeight: 600,
              background: isSubscribed ? 'rgba(61,255,168,0.2)' : 'rgba(255,107,53,0.1)',
              color: isSubscribed ? '#3dffa8' : '#ff6b35'
            }}>
              {isSubscribed ? 'ENABLED' : 'DISABLED'}
            </span>
          </div>
        </div>

        {/* Permission status */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 12, padding: 10, background: 'var(--color-bg)', borderRadius: 6 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: 1 }}>
            <Globe size={16} style={{ color: permission === 'granted' ? '#3dffa8' : permission === 'denied' ? '#ff6b35' : '#ffc247' }} />
            <span>Browser Permission: <strong style={{ textTransform: 'capitalize' }}>{permission}</strong></span>
          </div>
          {permission !== 'granted' && (
            <button onClick={handleRequestPermission} disabled={isEnabling} style={{
              padding: '6px 12px', fontSize: 12, background: 'var(--color-accent)', color: '#000',
              border: 'none', borderRadius: 6, cursor: 'pointer'
            }}>
              Grant Permission
            </button>
          )}
        </div>

        {/* Server status */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 12, padding: 10, background: 'var(--color-bg)', borderRadius: 6 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Settings size={16} style={{ color: serverConfigured ? '#3dffa8' : '#ff6b35' }} />
            <span>Push Server: <strong>{serverConfigured ? 'Configured' : 'Not Configured'}</strong></span>
          </div>
          {!serverConfigured && (
            <span style={{ fontSize: 11, color: 'var(--color-text-tertiary)' }}>
              Set VITE_PUSH_SERVER_URL and VITE_VAPID_PUBLIC_KEY env vars
            </span>
          )}
        </div>

        {/* Action buttons */}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {!isSubscribed ? (
            <button
              onClick={handleEnable}
              disabled={isEnabling || permission !== 'granted' || !serverConfigured}
              style={{
                padding: '10px 16px', fontSize: 13, fontWeight: 600,
                background: 'var(--color-accent)', color: '#000',
                border: 'none', borderRadius: 8, cursor: 'pointer',
                display: 'flex', alignItems: 'center', gap: 8,
                opacity: (isEnabling || permission !== 'granted' || !serverConfigured) ? 0.5 : 1
              }}
            >
              {isEnabling ? <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} /> : <Bell size={16} />}
              {isEnabling ? 'Enabling...' : 'Enable Push Notifications'}
            </button>
          ) : (
            <button
              onClick={handleDisable}
              disabled={isDisabling}
              style={{
                padding: '10px 16px', fontSize: 13, fontWeight: 600,
                background: 'rgba(255,107,53,0.2)', color: '#ff6b35',
                border: '1px solid #ff6b35', borderRadius: 8, cursor: 'pointer',
                display: 'flex', alignItems: 'center', gap: 8,
                opacity: isDisabling ? 0.5 : 1
              }}
            >
              {isDisabling ? <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} /> : <BellOff size={16} />}
              {isDisabling ? 'Disabling...' : 'Disable Push Notifications'}
            </button>
          )}
        </div>

        {error && (
          <div style={{ marginTop: 12, padding: 10, background: 'rgba(255,107,53,0.1)', border: '1px solid #ff6b35', borderRadius: 6, color: '#ff6b35', fontSize: 12 }}>
            <AlertCircle size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />
            {error}
          </div>
        )}
      </div>

      {/* Info Card */}
      <div style={{ padding: 16, border: '1px solid var(--color-border)', borderRadius: 8, background: 'var(--color-bg-secondary)' }}>
        <h4 style={{ margin: '0 0 12px', fontSize: 13, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6 }}>
          <Smartphone size={16} /> Mobile Companion
        </h4>
        <ul style={{ margin: 0, paddingLeft: 20, fontSize: 12, color: 'var(--color-text-secondary)', lineHeight: 1.8 }}>
          <li>Receive Ultron alerts on your phone when away from PC</li>
          <li>Get notified of completed tasks, reminders, and errors</li>
          <li>Works with PWA installed on mobile home screen</li>
          <li>End-to-end encrypted via VAPID keys</li>
          <li>No Firebase/Google dependency - self-hosted Web Push</li>
        </ul>
      </div>

      {/* Technical Details */}
      {subscriptionDetails && (
        <details style={{ border: '1px solid var(--color-border)', borderRadius: 8, background: 'var(--color-bg-secondary)' }}>
          <summary style={{ padding: 12, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 12, color: 'var(--color-text-secondary)' }}>
            <span>Subscription Details (for debugging)</span>
            <button onClick={copySubscription} style={{ padding: '4px 8px', fontSize: 11, background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 4, cursor: 'pointer' }}>
              Copy JSON
            </button>
          </summary>
          <pre style={{ margin: 0, padding: '0 12px 12px', fontSize: 10, overflow: 'auto', color: 'var(--color-text-tertiary)' }}>
            {subscriptionDetails}
          </pre>
        </details>
      )}

      {/* Setup Instructions */}
      <details style={{ border: '1px solid var(--color-border)', borderRadius: 8, background: 'var(--color-bg-secondary)' }}>
        <summary style={{ padding: 12, cursor: 'pointer', fontSize: 12, color: 'var(--color-text-secondary)' }}>
          Server Setup Instructions
        </summary>
        <div style={{ padding: '0 12px 12px', fontSize: 11, color: 'var(--color-text-tertiary)', lineHeight: 1.7 }}>
          <p><strong>Environment Variables (frontend):</strong></p>
          <pre style={{ background: 'var(--color-bg)', padding: 8, borderRadius: 4, overflow: 'auto', margin: '8px 0' }}>
{`VITE_VAPID_PUBLIC_KEY=your_vapid_public_key
VITE_PUSH_SERVER_URL=https://your-server.com/api/push`}
          </pre>

          <p><strong>Backend Requirements:</strong></p>
          <ul style={{ paddingLeft: 20 }}>
            <li>Generate VAPID keys: <code>npx web-push generate-vapid-keys</code></li>
            <li>POST <code>/api/push/subscribe</code> - Store subscription in database</li>
            <li>POST <code>/api/push/unsubscribe</code> - Remove subscription</li>
            <li>POST <code>/api/push/send</code> - Send notification to all subscriptions</li>
            <li>Use <code>web-push</code> npm package for encryption</li>
          </ul>

          <p><strong>Example Node.js handler:</strong></p>
          <pre style={{ background: 'var(--color-bg)', padding: 8, borderRadius: 4, overflow: 'auto', margin: '8px 0' }}>
{`const webpush = require('web-push');
webpush.setVapidDetails('mailto:you@domain.com', publicKey, privateKey);

app.post('/api/push/send', async (req, res) => {
  const { title, body, ...options } = req.body;
  const payload = JSON.stringify({ title, body, ...options });
  for (const sub of subscriptions) {
    await webpush.sendNotification(sub, payload);
  }
  res.json({ sent: subscriptions.length });
});`}
          </pre>
        </div>
      </details>
    </div>
  );
}