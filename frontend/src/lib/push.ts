/**
 * Web Push Notifications for ULTRON Mobile Companion
 * Uses VAPID keys for server authentication
 */

import { useState, useEffect } from 'react';

export interface PushSubscriptionData {
  endpoint: string;
  keys: {
    p256dh: string;
    auth: string;
  };
}

export interface PushMessage {
  title: string;
  body: string;
  icon?: string;
  badge?: string;
  data?: Record<string, unknown>;
  actions?: Array<{ action: string; title: string; icon?: string }>;
  tag?: string;
  requireInteraction?: boolean;
  silent?: boolean;
}

const VAPID_PUBLIC_KEY = import.meta.env.VITE_VAPID_PUBLIC_KEY || '';
const PUSH_SERVER_URL = import.meta.env.VITE_PUSH_SERVER_URL || '/api/push';

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export async function isPushSupported(): Promise<boolean> {
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

export async function getNotificationPermission(): Promise<NotificationPermission> {
  if (!('Notification' in window)) return 'denied';
  return Notification.permission;
}

export async function requestNotificationPermission(): Promise<NotificationPermission> {
  if (!('Notification' in window)) return 'denied';
  return Notification.requestPermission();
}

export async function registerServiceWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator)) return null;

  try {
    const registration = await navigator.serviceWorker.register('/sw.js', {
      scope: '/',
    });
    console.log('[Push] Service worker registered:', registration.scope);
    return registration;
  } catch (error) {
    console.error('[Push] Service worker registration failed:', error);
    return null;
  }
}

export async function subscribeToPush(registration: ServiceWorkerRegistration): Promise<PushSubscriptionData | null> {
  if (!VAPID_PUBLIC_KEY) {
    console.warn('[Push] VAPID public key not configured');
    return null;
  }

  try {
    const applicationServerKey = urlBase64ToUint8Array(VAPID_PUBLIC_KEY) as BufferSource;
    const subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey,
    });

    const subData: PushSubscriptionData = {
      endpoint: subscription.endpoint,
      keys: {
        p256dh: btoa(String.fromCharCode(...new Uint8Array(subscription.getKey('p256dh')!))),
        auth: btoa(String.fromCharCode(...new Uint8Array(subscription.getKey('auth')!))),
      },
    };

    console.log('[Push] Subscribed:', subData.endpoint);
    return subData;
  } catch (error) {
    console.error('[Push] Subscription failed:', error);
    return null;
  }
}

export async function unsubscribeFromPush(registration: ServiceWorkerRegistration): Promise<boolean> {
  try {
    const subscription = await registration.pushManager.getSubscription();
    if (subscription) {
      await subscription.unsubscribe();
      console.log('[Push] Unsubscribed');
      return true;
    }
    return false;
  } catch (error) {
    console.error('[Push] Unsubscribe failed:', error);
    return false;
  }
}

export async function getPushSubscription(registration: ServiceWorkerRegistration): Promise<PushSubscriptionData | null> {
  try {
    const subscription = await registration.pushManager.getSubscription();
    if (!subscription) return null;

    return {
      endpoint: subscription.endpoint,
      keys: {
        p256dh: btoa(String.fromCharCode(...new Uint8Array(subscription.getKey('p256dh')!))),
        auth: btoa(String.fromCharCode(...new Uint8Array(subscription.getKey('auth')!))),
      },
    };
  } catch {
    return null;
  }
}

export async function sendSubscriptionToServer(subscription: PushSubscriptionData): Promise<boolean> {
  try {
    const response = await fetch(`${PUSH_SERVER_URL}/subscribe`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(subscription),
    });
    return response.ok;
  } catch (error) {
    console.error('[Push] Failed to send subscription to server:', error);
    return false;
  }
}

export async function removeSubscriptionFromServer(endpoint: string): Promise<boolean> {
  try {
    const response = await fetch(`${PUSH_SERVER_URL}/unsubscribe`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ endpoint }),
    });
    return response.ok;
  } catch (error) {
    console.error('[Push] Failed to remove subscription from server:', error);
    return false;
  }
}

export async function initializePush(): Promise<{ success: boolean; registration?: ServiceWorkerRegistration; subscription?: PushSubscriptionData | undefined }> {
  if (!(await isPushSupported())) {
    console.log('[Push] Not supported in this browser');
    return { success: false };
  }

  const permission = await getNotificationPermission();
  if (permission === 'denied') {
    console.log('[Push] Notification permission denied');
    return { success: false };
  }

  const registration = await registerServiceWorker();
  if (!registration) return { success: false };

  let subscription = await getPushSubscription(registration);

  if (!subscription && permission === 'granted') {
    subscription = await subscribeToPush(registration);
    if (subscription) {
      await sendSubscriptionToServer(subscription);
    }
  } else if (subscription) {
    // Re-send existing subscription to server in case it was lost
    await sendSubscriptionToServer(subscription);
  }

  return { success: !!subscription, registration, subscription: subscription ?? undefined };
}

export async function enablePushNotifications(): Promise<boolean> {
  const permission = await requestNotificationPermission();
  if (permission !== 'granted') return false;

  const registration = await registerServiceWorker();
  if (!registration) return false;

  const subscription = await subscribeToPush(registration);
  if (!subscription) return false;

  return sendSubscriptionToServer(subscription);
}

export async function disablePushNotifications(): Promise<boolean> {
  const registration = await navigator.serviceWorker.getRegistration();
  if (!registration) return false;

  const subscription = await getPushSubscription(registration);
  const unsubscribed = await unsubscribeFromPush(registration);

  if (subscription) {
    await removeSubscriptionFromServer(subscription.endpoint);
  }

  return unsubscribed;
}

// Hook for React components
export function usePushNotifications() {
  const [isSupported, setIsSupported] = useState(false);
  const [permission, setPermission] = useState<NotificationPermission>('default');
  const [isSubscribed, setIsSubscribed] = useState(false);
  const [subscription, setSubscription] = useState<PushSubscriptionData | null>(null);

  useEffect(() => {
    let mounted = true;

    async function check() {
      const supported = await isPushSupported();
      if (!mounted) return;
      setIsSupported(supported);

      if (supported) {
        const perm = await getNotificationPermission();
        setPermission(perm);

        const reg = await navigator.serviceWorker.getRegistration();
        if (reg) {
          const sub = await getPushSubscription(reg);
          setSubscription(sub);
          setIsSubscribed(!!sub);
        }
      }
    }

    check();
    return () => { mounted = false; };
  }, []);

  const enable = async () => {
    const success = await enablePushNotifications();
    if (success) {
      const reg = await navigator.serviceWorker.getRegistration();
      if (reg) {
        const sub = await getPushSubscription(reg);
        setSubscription(sub);
        setIsSubscribed(!!sub);
      }
      setPermission('granted');
    }
    return success;
  };

  const disable = async () => {
    const success = await disablePushNotifications();
    if (success) {
      setSubscription(null);
      setIsSubscribed(false);
    }
    return success;
  };

  return { isSupported, permission, isSubscribed, subscription, enable, disable };
}