"""Platform currency USDT, and the rupee side of UPI / bank requests.

    python manage.py test core.test_currency
"""

import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase, override_settings

from core import currency as currency_lib
from core import game_services
from core.models import PlatformSetting, Transaction, User, UserSetting, Wallet
from core.services import create_deposit, create_withdrawal, hash_password, login_user
from services import game_provider

PASSWORD = 'currency-test-pass-1'


class HelperTests(TestCase):
    def test_rupees_are_rounded_down_at_the_rate(self):
        self.assertEqual(currency_lib.to_fiat('12.345', Decimal('100')), Decimal('1234.50'))
        self.assertEqual(currency_lib.to_fiat('0.019', Decimal('83.33')), Decimal('1.58'))
        self.assertEqual(currency_lib.from_fiat('999', Decimal('100')), Decimal('9.99'))

    def test_default_rate_is_100(self):
        self.assertEqual(currency_lib.rate(), Decimal('100'))

    def test_rate_can_be_overridden_in_platform_settings(self):
        PlatformSetting.objects.create(setting_key='usdt_inr_rate', setting_value='88.5')
        self.assertEqual(currency_lib.rate(), Decimal('88.5'))

    def test_a_bad_rate_setting_falls_back_to_the_default(self):
        PlatformSetting.objects.create(setting_key='usdt_inr_rate', setting_value='-3')
        self.assertEqual(currency_lib.rate(), Decimal('100'))

    def test_snapshot_only_for_rupee_rails(self):
        upi = currency_lib.fiat_snapshot('5', 'upi')
        self.assertEqual(upi, {'fiat_amount': Decimal('500.00'), 'fiat_currency': 'INR',
                               'exchange_rate': Decimal('100')})
        self.assertEqual(currency_lib.fiat_snapshot('5', 'crypto'),
                         {'fiat_amount': None, 'fiat_currency': None, 'exchange_rate': None})

    def test_money_labels(self):
        self.assertEqual(currency_lib.money(1234.5), '1,234.50 USDT')
        self.assertEqual(currency_lib.fiat_money('5000'), '₹5,000.00')

    def test_save_config_validates_and_applies(self):
        config = currency_lib.save_config({'rate': '90', 'minDeposit': 2, 'quickAmounts': '1,2,3'})
        self.assertEqual(config['rate'], 90.0)
        self.assertEqual(config['minDeposit'], 2.0)
        self.assertEqual(config['quickAmounts'], [1.0, 2.0, 3.0])
        for bad in ({'rate': 0}, {'rate': 'abc'}, {'minWithdrawal': -1}, {'quickAmounts': [0]}):
            with self.assertRaises(ValueError):
                currency_lib.save_config(bad)


class CashierTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            phone='9990002201', role=User.Role.USER, full_name='Asha Rao',
            password_hash=hash_password(PASSWORD),
        )
        UserSetting.objects.create(user=self.user)
        Wallet.objects.create(user=self.user, main_balance=Decimal('100.00'))
        self.token = login_user('9990002201', PASSWORD)['token']

    def test_upi_deposit_records_the_rupees_and_rate(self):
        result = create_deposit(self.user.id, 50.0, 'upi')
        tx = Transaction.objects.get(id=result['transactionId'])
        self.assertEqual(tx.amount, Decimal('50.00'))
        self.assertEqual(tx.currency, 'USDT')
        self.assertEqual(tx.fiat_amount, Decimal('5000.00'))
        self.assertEqual(tx.fiat_currency, 'INR')
        self.assertEqual(tx.exchange_rate, Decimal('100'))
        self.assertEqual(result['fiatAmount'], 5000.0)

    def test_crypto_deposit_has_no_rupee_side(self):
        result = create_deposit(self.user.id, 20.0, 'crypto')
        tx = Transaction.objects.get(id=result['transactionId'])
        self.assertIsNone(tx.fiat_amount)
        self.assertIsNone(tx.exchange_rate)

    def test_deposit_below_the_minimum_is_refused(self):
        with self.assertRaisesMessage(ValueError, 'Minimum deposit is 1.00 USDT'):
            create_deposit(self.user.id, 0.5, 'upi')

    def test_withdrawal_minimum_is_in_usdt(self):
        with self.assertRaisesMessage(ValueError, 'Minimum withdrawal is 5.00 USDT'):
            create_withdrawal(self.user.id, 4.0, 'upi', {'upiId': 'asha@okaxis'})

    def test_upi_daily_cap_is_in_usdt(self):
        with self.assertRaisesMessage(ValueError, 'Only 50.00 USDT (₹5,000.00)'):
            create_withdrawal(self.user.id, 60.0, 'upi', {'upiId': 'asha@okaxis'})

    def test_upi_withdrawal_freezes_the_rate(self):
        PlatformSetting.objects.create(setting_key='usdt_inr_rate', setting_value='90')
        result = create_withdrawal(self.user.id, 10.0, 'upi', {'upiId': 'asha@okaxis'})
        tx = Transaction.objects.get(id=result['transactionId'])
        self.assertEqual(tx.fiat_amount, Decimal('900.00'))
        self.assertEqual(tx.exchange_rate, Decimal('90'))
        # A later rate change does not move a request already raised.
        PlatformSetting.objects.filter(setting_key='usdt_inr_rate').update(setting_value='120')
        tx.refresh_from_db()
        self.assertEqual(tx.fiat_amount, Decimal('900.00'))

    def test_public_currency_endpoint(self):
        body = self.client.get('/api/v1/currency').json()
        self.assertEqual(body['currency'], 'USDT')
        self.assertEqual(body['fiatCurrency'], 'INR')
        self.assertEqual(body['rate'], 100.0)
        self.assertEqual(body['minWithdrawal'], 5.0)

    def test_transactions_list_shows_the_rupee_side(self):
        create_deposit(self.user.id, 3.0, 'upi')
        rows = self.client.get(
            '/api/v1/wallet/transactions', HTTP_AUTHORIZATION=f'Bearer {self.token}'
        ).json()
        self.assertEqual(rows[0]['currency'], 'USDT')
        self.assertEqual(rows[0]['fiat_amount'], 300.0)

    def test_currency_preference_is_not_editable(self):
        res = self.client.put(
            '/api/v1/settings', data=json.dumps({'currency': 'INR'}),
            content_type='application/json', HTTP_AUTHORIZATION=f'Bearer {self.token}',
        )
        self.assertIn(res.status_code, (200, 405))
        if res.status_code == 200:
            self.assertEqual(res.json()['currency'], 'USDT')


class GameCurrencyTests(TestCase):
    def _game(self, slug='huidu', game_type='slot'):
        return SimpleNamespace(provider=SimpleNamespace(slug=slug), game_type=game_type)

    @override_settings(GAME_PROVIDER={'CURRENCY_CODE': 'USDT'})
    def test_launch_sends_the_platform_currency(self):
        wallet = SimpleNamespace(currency='INR')  # an unconverted row still launches in USDT
        self.assertEqual(game_services._launch_currency(self._game(), wallet), 'USDT')

    @override_settings(GAME_PROVIDER={'CURRENCY_CODE': 'USDT'}, TADA_FISHING_CURRENCY_CODE='USD')
    def test_tada_fishing_keeps_its_own_currency(self):
        game = self._game('tada-gaming', 'Fish Game')
        self.assertEqual(game_services._launch_currency(game, SimpleNamespace(currency='USDT')), 'USD')

    @override_settings(GAME_PROVIDER={'CURRENCY_CODE': 'USDT'}, TADA_FISHING_CURRENCY_CODE='USD')
    def test_inr_callbacks_are_not_accepted(self):
        accepted = game_services._accepted_callback_currencies()
        self.assertIn('USDT', accepted)
        self.assertIn('USD', accepted)
        self.assertNotIn('INR', accepted)

    def test_line_without_usdt_is_retried_in_usd(self):
        refused = game_provider.ProviderError('no USDT', code='10018')
        with patch.object(game_provider, 'request_launch_url', side_effect=[refused, 'https://g']) as call:
            result = game_services._request_launch('USDT', user_id=1, credit_amount='5.00')
        self.assertEqual(result, ('https://g', 'USD'))
        self.assertEqual([c.kwargs['currency_code'] for c in call.call_args_list], ['USDT', 'USD'])
        self.assertEqual({c.kwargs['credit_amount'] for c in call.call_args_list}, {'5.00'})

    def test_each_currency_has_its_own_member_account(self):
        """A player's accounts differ per currency but all resolve to them."""
        accounts = {
            c: game_provider.build_member_account(27, {'player_prefix': 'h72add'}, c)
            for c in ('INR', 'USDT', 'USD')
        }
        self.assertEqual(
            accounts, {'INR': 'h72add27', 'USDT': 'h72add27usdt', 'USD': 'h72add27usd'})
        for account in accounts.values():
            self.assertEqual(
                game_provider.strip_member_account(account, ('h72add',)), '27')

    def test_other_launch_errors_are_not_retried(self):
        for currency, code in (('USDT', '10034'), ('USDT', None), ('USD', '10018'), ('INR', '10018')):
            error = game_provider.ProviderError('x', code=code)
            with patch.object(game_provider, 'request_launch_url', side_effect=error) as call:
                with self.assertRaises(game_provider.ProviderError):
                    game_services._request_launch(currency, user_id=1)
            self.assertEqual(call.call_count, 1)
