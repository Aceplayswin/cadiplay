// Money formatting for the player site.
//
// The whole platform runs on one currency, USDT: balances, bets, wins, bonuses
// and every amount the API sends or accepts. UPI / bank / e-wallet deposits and
// withdrawals still move rupees, so those screens also show the rupee figure,
// worked out at the rate GET /api/v1/currency returns (see useCurrency). The
// server stores that figure on the request; the one shown here is a preview.

export const CURRENCY = 'USDT';
export const FIAT_CURRENCY = 'INR';

// Used until /api/v1/currency answers (and if it never does). Mirrors the API's
// defaults in config/settings.py.
export const DEFAULT_CURRENCY_CONFIG = Object.freeze({
  currency: CURRENCY,
  fiatCurrency: FIAT_CURRENCY,
  rate: 100,
  minDeposit: 1,
  minWithdrawal: 5,
  upiDailyWithdrawalLimit: 50,
  quickAmounts: [5, 10, 25, 50, 100],
  minLaunchBalance: 1,
  fiatMethodTypes: ['bank', 'bank_transfer', 'card', 'upi', 'wallet'],
});

const num = (n) => {
  const v = Number(n ?? 0);
  return Number.isFinite(v) ? v : 0;
};

// "12.50 USDT". `trim` drops a whole number's ".00" ("5 USDT") for chips and
// labels; `symbol: false` leaves the currency off for a column already headed USDT.
export function formatMoney(n, { trim = false, symbol = true } = {}) {
  const text = num(n).toLocaleString('en-US', {
    minimumFractionDigits: trim && Number.isInteger(num(n)) ? 0 : 2,
    maximumFractionDigits: 2,
  });
  return symbol ? `${text} ${CURRENCY}` : text;
}

// A signed amount for ledgers: "+12.50 USDT" / "-3.00 USDT".
export function formatSignedMoney(n, opts) {
  const v = num(n);
  return `${v > 0 ? '+' : v < 0 ? '-' : ''}${formatMoney(Math.abs(v), opts)}`;
}

// "₹1,250.00" — the rupee side of a UPI / bank request.
export function formatFiat(n, { trim = false } = {}) {
  return `₹${num(n).toLocaleString('en-IN', {
    minimumFractionDigits: trim && Number.isInteger(num(n)) ? 0 : 2,
    maximumFractionDigits: 2,
  })}`;
}

// USDT → rupees at `rate`, rounded down to the paisa like the API does.
export function toFiat(amount, rate) {
  const r = num(rate) || DEFAULT_CURRENCY_CONFIG.rate;
  return Math.floor(num(amount) * r * 100 + 1e-6) / 100;
}

// Does this payment method move rupees (UPI, bank, e-wallet, card)?
export function isFiatMethod(methodType, config = DEFAULT_CURRENCY_CONFIG) {
  if (!methodType) return false;
  const types = config?.fiatMethodTypes || DEFAULT_CURRENCY_CONFIG.fiatMethodTypes;
  return types.includes(String(methodType).toLowerCase());
}
