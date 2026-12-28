"""One-time conversion of existing INR money to USDT (see currency.md).

The code runs on one currency, settings.PLATFORM_CURRENCY (USDT). Rows written
before the switch hold rupees, so after the deploy every stored amount has to be
divided by the rate once:

    python manage.py db_backup create                           # first, always
    python manage.py convert_currency_to_usdt --dry-run         # what would change
    python manage.py convert_currency_to_usdt --yes             # live (default) DB
    python manage.py convert_currency_to_usdt --database demo --yes
    python manage.py demo_db sync                               # re-copy catalog to demo

What it does, per database, in ONE database transaction:

* adds the fiat_amount / fiat_currency / exchange_rate columns if migration
  0003 has not been applied there (same idempotent DDL);
* keeps the original rupee figure of every deposit / withdrawal and affiliate
  payout in fiat_amount, with fiat_currency='INR' and the rate used;
* divides every money column listed in MONEY_COLUMNS by the rate,
  ROUND(x / rate, 2). Rates, percentages, odds, multipliers, RTP, partnership
  and counts are not money and are left alone;
* sets currency='USDT' on every table that has a currency column. On those
  tables only rows not already in USDT are converted, so a row written in USDT
  after the deploy is not divided again;
* converts the money keys of the affiliate_program / agent_program settings.

It refuses to run twice: the run is recorded in the live database's
platform_settings row ``currency_conversion`` (kept on live for both
databases, because demo's platform_settings is overwritten by every
``demo_db sync``). On the demo database the tables demo copies from live
(games, bonuses, payment methods, settings) are skipped; ``demo_db sync``
brings the converted copies over.

Run it straight after the deploy with games and the cashier quiet: tables with
no currency column (bets, bonuses, user bonuses, adjustments, transfers…) cannot
tell an old rupee row from a new USDT one.
"""

from __future__ import annotations

import importlib
import json
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from types import SimpleNamespace

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.utils import timezone

TARGET = 'USDT'
MARKER_KEY = 'currency_conversion'

# table → money columns (DECIMAL) divided by the rate.
MONEY_COLUMNS = {
    'wallets': ('main_balance', 'bonus_balance', 'sports_bonus_balance',
                'exposure_balance', 'locked_balance', 'wagering_balance'),
    'transactions': ('amount',),
    'manual_wallet_adjustments': ('amount', 'balance_before', 'balance_after'),
    'games': ('min_bet', 'max_bet'),
    'game_sessions': ('total_bet', 'total_win', 'profit_loss', 'last_balance'),
    'game_rounds': ('bet_amount', 'win_amount', 'balance_before', 'balance_after'),
    'bets': ('bet_amount', 'payout'),
    'bonuses': ('value_amount', 'redemption_amount', 'max_redeemable_value', 'min_deposit',
                'max_bonus_cap', 'referrer_reward', 'total_budget', 'total_awarded',
                'claim_min_balance', 'claim_min_wagering', 'claim_min_deposit_total'),
    'user_bonuses': ('amount', 'wagering_required', 'wagering_completed'),
    'payment_methods': ('min_amount', 'max_amount'),
    'payment_frontend_rules': ('min_amount', 'max_amount'),
    'affiliates': ('cpa_amount', 'total_commission', 'payout_threshold', 'min_deposit',
                   'pending_commission', 'approved_commission', 'paid_commission',
                   'ngr_carry_forward'),
    'affiliate_referrals': ('first_deposit_amount', 'lifetime_deposits', 'lifetime_ngr',
                            'lifetime_commission'),
    'affiliate_commission_ledger': ('base_amount', 'amount'),
    'affiliate_payouts': ('amount',),
    'affiliate_commission_runs': ('total_amount',),
    'affiliate_commission_statements': ('stakes', 'wins', 'ggr', 'bonus_cost',
                                        'provider_fees', 'payment_costs', 'deposits',
                                        'withdrawals', 'ngr', 'commission',
                                        'settled_amount', 'posted_amount',
                                        'override_amount'),
    'agents': ('credit_reference', 'balance', 'exposure', 'total_commission', 'settled_pl',
               'unsettled_pl', 'pending_commission'),
    'agent_transfers': ('amount', 'agent_balance_after', 'counterparty_balance_after'),
    'agent_settlements': ('amount', 'pl_before', 'pl_after'),
}

# Tables with a currency column but no money to divide.
CURRENCY_ONLY_TABLES = ('user_settings',)

# Rows whose original rupee figure is kept in fiat_amount before dividing.
FIAT_KEEP = {
    'transactions': "type IN ('deposit', 'withdrawal')",
    'affiliate_payouts': '1=1',
}

# platform_settings JSON money keys (top level), and the tier ladder's CPA.
PROGRAM_MONEY_KEYS = {
    'affiliate_program': ('default_cpa_amount', 'cpa_min_deposit', 'default_min_deposit',
                          'min_payout_threshold'),
    'agent_program': ('default_opening_credit',),
}


def _migration_0003():
    return importlib.import_module('core.migrations.0003_platform_currency_usdt')


def _columns(connection, table) -> set[str] | None:
    with connection.cursor() as cursor:
        try:
            return {c.name for c in connection.introspection.get_table_description(cursor, table)}
        except Exception:
            return None


def _json(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        value = bytes(value).decode('utf-8')
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def _divide(value, rate: Decimal):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return value
    if not amount.is_finite():
        return value
    # Half away from zero, like MySQL's ROUND() on the columns.
    result = (amount / rate).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    # Keep ints as ints where the result is whole, so the JSON stays tidy.
    return int(result) if result == result.to_integral_value() else float(result)


class Command(BaseCommand):
    help = 'Convert existing INR amounts to USDT once (divide by the rate). Back up first.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--rate', default=None,
            help='Rupees per 1 USDT. Default: settings.USDT_INR_RATE (100).',
        )
        parser.add_argument(
            '--database', choices=['default', 'demo', 'all'], default='default',
            help='Which database to convert (default: the live database).',
        )
        parser.add_argument('--dry-run', action='store_true',
                            help='Report what would change and change nothing.')
        parser.add_argument('--yes', action='store_true',
                            help='Confirm the conversion. Required unless --dry-run.')

    # ------------------------------------------------------------------ #

    def handle(self, *args, **options):
        try:
            rate = Decimal(str(options['rate'] or settings.USDT_INR_RATE or '100'))
        except InvalidOperation as exc:
            raise CommandError('--rate must be a number, e.g. 100') from exc
        if not rate.is_finite() or rate <= 0:
            raise CommandError('--rate must be greater than 0')
        dry_run = options['dry_run']
        if not dry_run and not options['yes']:
            raise CommandError(
                'This divides every stored amount by the rate and cannot be undone '
                'except from a backup. Run with --dry-run first, then --yes.'
            )
        if settings.PLATFORM_CURRENCY != TARGET:
            raise CommandError(
                f'PLATFORM_CURRENCY is {settings.PLATFORM_CURRENCY}; set it to {TARGET} first.'
            )

        aliases = ['default', 'demo'] if options['database'] == 'all' else [options['database']]
        for alias in aliases:
            if alias not in settings.DATABASES:
                raise CommandError(f'Database alias {alias!r} is not configured.')
            self._convert(alias, rate, dry_run)

    # ------------------------------------------------------------------ #

    def _marker(self) -> dict:
        live = connections['default']
        with live.cursor() as cursor:
            cursor.execute(
                'SELECT setting_value FROM platform_settings WHERE setting_key = %s',
                [MARKER_KEY],
            )
            row = cursor.fetchone()
        value = _json(row[0]) if row else None
        return value if isinstance(value, dict) else {}

    def _write_marker(self, alias: str, record: dict) -> None:
        marker = self._marker()
        marker[alias] = record
        live = connections['default']
        payload = json.dumps(marker, default=str)
        with live.cursor() as cursor:
            cursor.execute(
                'UPDATE platform_settings SET setting_value = %s WHERE setting_key = %s',
                [payload, MARKER_KEY],
            )
            if cursor.rowcount == 0:
                cursor.execute(
                    'INSERT INTO platform_settings (setting_key, setting_value) VALUES (%s, %s)',
                    [MARKER_KEY, payload],
                )

    def _convert(self, alias: str, rate: Decimal, dry_run: bool) -> None:
        connection = connections[alias]
        qn = connection.ops.quote_name
        self.stdout.write(self.style.MIGRATE_HEADING(
            f'\n[{alias}] {connection.settings_dict.get("NAME")} — INR → {TARGET} at {rate} INR = 1 {TARGET}'
        ))

        done = self._marker().get(alias)
        if done:
            raise CommandError(
                f'[{alias}] was already converted on {done.get("at")} at rate '
                f'{done.get("rate")}. Refusing to divide the amounts a second time.'
            )

        skip = set()
        if alias != 'default':
            from core.demo_environment import EXCLUDED_TABLES, MIRROR_TABLES
            # Copied from live by `demo_db sync`, or not present in demo at all.
            skip = set(MIRROR_TABLES) | set(EXCLUDED_TABLES)

        # Plan: which tables and columns exist here, and how many rows each touches.
        plan = []
        for table in list(MONEY_COLUMNS) + list(CURRENCY_ONLY_TABLES):
            if table in skip:
                continue
            present = _columns(connection, table)
            if present is None:
                self.stdout.write(f'  - {table}: table not in this database, skipped')
                continue
            money = [c for c in MONEY_COLUMNS.get(table, ()) if c in present]
            missing = [c for c in MONEY_COLUMNS.get(table, ()) if c not in present]
            has_currency = 'currency' in present
            where = (f"({qn('currency')} IS NULL OR {qn('currency')} <> %s)"
                     if has_currency else '1=1')
            params = [TARGET] if has_currency else []
            with connection.cursor() as cursor:
                cursor.execute(f'SELECT COUNT(*) FROM {qn(table)} WHERE {where}', params)
                count = cursor.fetchone()[0]
                total = None
                if money:
                    cursor.execute(
                        f'SELECT SUM({qn(money[0])}) FROM {qn(table)} WHERE {where}', params)
                    total = cursor.fetchone()[0]
            plan.append((table, money, has_currency, where, params, count, total))
            note = f' (missing columns: {", ".join(missing)})' if missing else ''
            first = (f'; {money[0]} {total or 0} → {_divide(total or 0, rate)}'
                     if money else '')
            self.stdout.write(f'  - {table}: {count} row(s){first}{note}')

        program_changes = {}
        if 'platform_settings' not in skip:
            program_changes = self._program_settings(connection, rate)
            for key, (before, after) in program_changes.items():
                self.stdout.write(f'  - platform_settings.{key}: {before} → {after}')

        if dry_run:
            self.stdout.write(self.style.WARNING(f'[{alias}] dry run: nothing changed.'))
            return

        rows_changed = {}
        with transaction.atomic(using=alias):
            # Columns first (no-op when migration 0003 already ran here).
            _migration_0003().forwards(None, SimpleNamespace(connection=connection))
            with connection.cursor() as cursor:
                for table, money, has_currency, where, params, _count, _total in plan:
                    keep = FIAT_KEEP.get(table)
                    if keep:
                        cursor.execute(
                            f"UPDATE {qn(table)} SET {qn('fiat_amount')} = {qn('amount')}, "
                            f"{qn('fiat_currency')} = 'INR', {qn('exchange_rate')} = %s "
                            f"WHERE {where} AND {qn('fiat_amount')} IS NULL AND {keep}",
                            [rate, *params],
                        )
                    sets = [f'{qn(c)} = ROUND({qn(c)} / %s, 2)' for c in money]
                    set_params = [rate] * len(money)
                    if has_currency:
                        sets.append(f"{qn('currency')} = %s")
                        set_params.append(TARGET)
                    if not sets:
                        continue
                    cursor.execute(
                        f'UPDATE {qn(table)} SET {", ".join(sets)} WHERE {where}',
                        [*set_params, *params],
                    )
                    rows_changed[table] = cursor.rowcount
                for key, (_before, after) in program_changes.items():
                    cursor.execute(
                        'UPDATE platform_settings SET setting_value = %s WHERE setting_key = %s',
                        [json.dumps(after), key],
                    )
            record = {'rate': str(rate), 'at': timezone.now().isoformat(),
                      'from': 'INR', 'to': TARGET, 'rows': rows_changed}
            if alias == 'default':
                # Same transaction as the conversion: both commit or neither does.
                self._write_marker(alias, record)

        if alias != 'default':
            try:
                self._write_marker(alias, record)
            except Exception as exc:  # the conversion itself has committed
                self.stderr.write(self.style.ERROR(
                    f'[{alias}] converted, but recording that on the live database failed '
                    f'({exc}). Do NOT run this again for {alias}; add the '
                    f'{MARKER_KEY!r} platform setting by hand: {json.dumps({alias: record})}'
                ))
                return
        for table, n in rows_changed.items():
            self.stdout.write(f'  ✓ {table}: {n} row(s)')
        self.stdout.write(self.style.SUCCESS(f'[{alias}] converted to {TARGET}.'))
        if alias != 'default':
            self.stdout.write('  Now run: python manage.py demo_db sync')

    def _program_settings(self, connection, rate: Decimal) -> dict:
        """{setting_key: (before, after)} for the programme settings that hold money."""
        changes = {}
        with connection.cursor() as cursor:
            for key, money_keys in PROGRAM_MONEY_KEYS.items():
                cursor.execute(
                    'SELECT setting_value FROM platform_settings WHERE setting_key = %s', [key])
                row = cursor.fetchone()
                value = _json(row[0]) if row else None
                if not isinstance(value, dict):
                    continue
                after = dict(value)
                for money_key in money_keys:
                    if money_key in after and after[money_key] is not None:
                        after[money_key] = _divide(after[money_key], rate)
                if isinstance(after.get('tier_ladder'), list):
                    after['tier_ladder'] = [
                        {**tier, 'cpa': _divide(tier.get('cpa') or 0, rate)}
                        if isinstance(tier, dict) else tier
                        for tier in after['tier_ladder']
                    ]
                if 'currency' in after:
                    after['currency'] = TARGET
                if after != value:
                    changes[key] = (value, after)
        return changes
