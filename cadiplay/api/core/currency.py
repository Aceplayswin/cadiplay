"""Platform currency: one currency end to end, plus the INR side of the cashier.

The whole platform holds money in ``settings.PLATFORM_CURRENCY`` (USDT): wallets,
the ledger, game rounds, bonuses, affiliate commission and agent credit. There is
no conversion anywhere in that core.

UPI, bank transfer and Indian e-wallets still move rupees, so a cashier request on
one of those rails also records the rupee figure and the rate it was worked out
at (``transactions.fiat_amount`` / ``fiat_currency`` / ``exchange_rate``; the same
three columns on ``affiliate_payouts``). The rate is taken when the request is
made and stored on the row, so a later rate change never moves money that is
already pending: staff check or pay exactly the rupees shown on the request.

Amounts sent to or received from the platform are always in the platform
currency. The rupee figure is derived from it, never the other way round, so a
player is told "pay ₹5,000" for a 50 USDT deposit rather than typing rupees.
"""

from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings

CURRENCY: str = settings.PLATFORM_CURRENCY
FIAT_CURRENCY: str = settings.FIAT_CURRENCY

CENT = Decimal('0.01')
ZERO = Decimal('0')

# Rate override, editable in Admin → Settings (platform_settings).
RATE_SETTING_KEY = 'usdt_inr_rate'

# Payment-method types that move rupees (backoffice PaymentMethod.method_type),
# and the withdrawal methods that do (services.WITHDRAWAL_DESTINATION_FIELDS).
FIAT_METHOD_TYPES = frozenset({'upi', 'bank', 'bank_transfer', 'wallet', 'card'})

# Cashier limits that can be overridden at runtime: platform_settings key → the
# settings.py default. All in the platform currency.
LIMIT_DEFAULTS = {
    'min_deposit': 'MIN_DEPOSIT',
    'min_withdrawal': 'MIN_WITHDRAWAL',
    'upi_daily_withdrawal_limit': 'UPI_DAILY_WITHDRAWAL_LIMIT',
}


def _decimal(value) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, dict):
        value = value.get('value')
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() else None


def _setting(key: str):
    # Imported lazily: this module is imported by models-adjacent code at start-up.
    from core.models import PlatformSetting

    try:
        row = PlatformSetting.objects.filter(setting_key=key).only('setting_value').first()
    except Exception:  # a missing table or a DB blip must not break the cashier
        return None
    return row.setting_value if row else None


def rate() -> Decimal:
    """Rupees per one unit of the platform currency (default 100)."""
    value = _decimal(_setting(RATE_SETTING_KEY))
    if value is None or value <= 0:
        value = _decimal(settings.USDT_INR_RATE)
    if value is None or value <= 0:
        value = Decimal('100')
    return value


def limit(key: str) -> Decimal:
    """A cashier limit in the platform currency (see LIMIT_DEFAULTS)."""
    value = _decimal(_setting(key))
    if value is None or value < 0:
        value = _decimal(getattr(settings, LIMIT_DEFAULTS[key]))
    return (value or ZERO).quantize(CENT)


def quick_amounts() -> list[float]:
    raw = _setting('deposit_quick_amounts')
    if isinstance(raw, dict):
        raw = raw.get('value')
    if isinstance(raw, str):
        raw = raw.split(',')
    if not isinstance(raw, (list, tuple)):
        raw = str(settings.DEPOSIT_QUICK_AMOUNTS).split(',')
    amounts = [_decimal(item) for item in raw]
    return [float(a) for a in amounts if a is not None and a > 0]


def is_fiat_method(method_type: str | None) -> bool:
    return (method_type or '').strip().lower() in FIAT_METHOD_TYPES


def to_fiat(amount, at_rate: Decimal | None = None) -> Decimal:
    """Platform-currency amount → rupees, rounded down to the paisa.

    Rounding down means the platform never quotes or pays out more rupees than
    the platform-currency amount is worth.
    """
    value = _decimal(amount) or ZERO
    return (value * (at_rate or rate())).quantize(CENT, rounding=ROUND_DOWN)


def from_fiat(amount, at_rate: Decimal | None = None) -> Decimal:
    """Rupees → platform currency, rounded down to the cent (never over-credits)."""
    value = _decimal(amount) or ZERO
    return (value / (at_rate or rate())).quantize(CENT, rounding=ROUND_DOWN)


def fiat_snapshot(amount, method_type: str | None) -> dict:
    """The rupee columns for a cashier row, or all None for a crypto row."""
    if not is_fiat_method(method_type):
        return {'fiat_amount': None, 'fiat_currency': None, 'exchange_rate': None}
    current = rate()
    return {
        'fiat_amount': to_fiat(amount, current),
        'fiat_currency': FIAT_CURRENCY,
        'exchange_rate': current,
    }


def money(value) -> str:
    """'1,234.50 USDT' — for messages, notifications and exports."""
    amount = (_decimal(value) or ZERO).quantize(CENT, rounding=ROUND_HALF_UP)
    return f'{amount:,.2f} {CURRENCY}'


def fiat_money(value) -> str:
    """'₹1,234.50' — the rupee side of a UPI/bank request."""
    amount = (_decimal(value) or ZERO).quantize(CENT, rounding=ROUND_HALF_UP)
    return f'₹{amount:,.2f}'


# Admin → Settings → Currency: what may be edited, as platform_settings keys.
EDITABLE_KEYS = (RATE_SETTING_KEY, 'min_deposit', 'min_withdrawal',
                 'upi_daily_withdrawal_limit', 'deposit_quick_amounts')


def save_config(values: dict) -> dict:
    """Validate and store the rate / cashier limits an admin edited.

    Only keys present in ``values`` change. A new rate applies to requests made
    from now on: rows already raised keep the rate stored on them.
    """
    from core.models import PlatformSetting

    if not isinstance(values, dict):
        raise ValueError('Send an object of settings.')
    aliases = {'rate': RATE_SETTING_KEY, 'minDeposit': 'min_deposit',
               'minWithdrawal': 'min_withdrawal',
               'upiDailyWithdrawalLimit': 'upi_daily_withdrawal_limit',
               'quickAmounts': 'deposit_quick_amounts'}
    clean = {}
    for raw_key, raw_value in values.items():
        key = aliases.get(raw_key, raw_key)
        if key not in EDITABLE_KEYS or raw_value is None or raw_value == '':
            continue
        if key == 'deposit_quick_amounts':
            items = raw_value.split(',') if isinstance(raw_value, str) else raw_value
            if not isinstance(items, (list, tuple)):
                raise ValueError('Quick amounts must be a list of numbers.')
            amounts = [_decimal(item) for item in items]
            if not amounts or any(a is None or a <= 0 for a in amounts) or len(amounts) > 8:
                raise ValueError('Quick amounts must be 1–8 numbers greater than 0.')
            clean[key] = [float(a.quantize(CENT)) for a in amounts]
            continue
        amount = _decimal(raw_value)
        if amount is None or amount <= 0 or amount > Decimal('1000000'):
            raise ValueError(f'{raw_key} must be a number greater than 0.')
        clean[key] = str(amount.quantize(Decimal('0.000001') if key == RATE_SETTING_KEY else CENT))
    for key, value in clean.items():
        PlatformSetting.objects.update_or_create(setting_key=key, defaults={'setting_value': value})
    return public_config()


def public_config() -> dict:
    """What the frontends need to show and validate amounts."""
    return {
        'currency': CURRENCY,
        'fiatCurrency': FIAT_CURRENCY,
        'rate': float(rate()),
        'minDeposit': float(limit('min_deposit')),
        'minWithdrawal': float(limit('min_withdrawal')),
        'upiDailyWithdrawalLimit': float(limit('upi_daily_withdrawal_limit')),
        'quickAmounts': quick_amounts(),
        'minLaunchBalance': float(_decimal(settings.GAME_MIN_LAUNCH_BALANCE) or ZERO),
        'fiatMethodTypes': sorted(FIAT_METHOD_TYPES),
    }
