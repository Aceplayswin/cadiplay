'use client';

// Platform currency (USDT), the USDT→INR rate for UPI / bank, and the cashier
// limits, from the public GET /api/v1/currency. Serves defaults (or the cached
// answer) at once and revalidates in the background, so an admin's rate change
// in Admin → Settings reaches the deposit and withdraw pages.

import { useEffect, useState } from 'react';
import { api } from '@/services/api';
import { DEFAULT_CURRENCY_CONFIG } from '@/lib/money';

const STORAGE_KEY = 'currency-config:v1';

let memoryCache = null;
let inflight = null;
const subscribers = new Set();

function normalize(data) {
  const d = data && typeof data === 'object' ? data : {};
  const n = (v, fallback) => (Number.isFinite(Number(v)) && Number(v) > 0 ? Number(v) : fallback);
  const quick = Array.isArray(d.quickAmounts)
    ? d.quickAmounts.map(Number).filter((v) => Number.isFinite(v) && v > 0)
    : [];
  return {
    currency: d.currency || DEFAULT_CURRENCY_CONFIG.currency,
    fiatCurrency: d.fiatCurrency || DEFAULT_CURRENCY_CONFIG.fiatCurrency,
    rate: n(d.rate, DEFAULT_CURRENCY_CONFIG.rate),
    minDeposit: n(d.minDeposit, DEFAULT_CURRENCY_CONFIG.minDeposit),
    minWithdrawal: n(d.minWithdrawal, DEFAULT_CURRENCY_CONFIG.minWithdrawal),
    upiDailyWithdrawalLimit: n(d.upiDailyWithdrawalLimit, DEFAULT_CURRENCY_CONFIG.upiDailyWithdrawalLimit),
    quickAmounts: quick.length ? quick : DEFAULT_CURRENCY_CONFIG.quickAmounts,
    minLaunchBalance: n(d.minLaunchBalance, DEFAULT_CURRENCY_CONFIG.minLaunchBalance),
    fiatMethodTypes: Array.isArray(d.fiatMethodTypes) && d.fiatMethodTypes.length
      ? d.fiatMethodTypes
      : DEFAULT_CURRENCY_CONFIG.fiatMethodTypes,
  };
}

function getCached() {
  if (memoryCache) return memoryCache;
  if (typeof window === 'undefined') return null;
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (raw) memoryCache = normalize(JSON.parse(raw));
  } catch {
    // ignore private mode / bad JSON
  }
  return memoryCache;
}

function publish(config) {
  const changed = JSON.stringify(memoryCache) !== JSON.stringify(config);
  memoryCache = config;
  try {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(config));
  } catch {
    // ignore quota / private mode
  }
  if (changed) subscribers.forEach((fn) => fn(config));
}

function fetchCurrency() {
  if (inflight) return inflight;
  inflight = api('/api/v1/currency')
    .then((data) => {
      const config = normalize(data);
      publish(config);
      return config;
    })
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

export function useCurrency() {
  const [config, setConfig] = useState(() => getCached() ?? normalize(null));

  useEffect(() => {
    let active = true;
    const onChange = (next) => {
      if (active) setConfig(next);
    };
    subscribers.add(onChange);
    fetchCurrency().catch(() => {});
    return () => {
      active = false;
      subscribers.delete(onChange);
    };
  }, []);

  return config;
}
