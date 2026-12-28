# Platform currency: INR → USDT

> **Status: IMPLEMENTED in code (2026-12-24). Not yet deployed, and existing data is not
> converted yet** (the conversion is a separate command, §5).
> Background: [game.md](game.md) §6.1 (HUIDU API) and §7 (money flow),
> [USDT_USA_PAYMENTS.md](USDT_USA_PAYMENTS.md) (USDT research).

The whole platform now runs on **USDT**. That covers every balance, ledger row, bet, win,
bonus, limit, affiliate commission, agent credit and screen. The game server receives
`currency_code = USDT`. Inside the platform's core there is **no** currency conversion.

UPI and bank transfer stay available. They move rupees, so each UPI / bank / e-wallet / card
request also stores its **rupee figure and the rate used**, fixed when the player raises the
request.

---

## 1. Decisions (owner, 2026-12-24)

| # | Decision |
|---|---|
| D1 Existing INR data | **Convert** at 1 USDT = ₹100 with a one-time command (§5). Not run yet |
| D2 UPI / bank | **Kept**. The amount is always USDT; the rupee side is shown and stored at the rate |
| Rate | **1 USDT = ₹100** (`USDT_INR_RATE=100`). An admin can change it in Settings → Currency |
| D4 Decimals | Kept at 2 (`DECIMAL(18,2)`). Rate column `DECIMAL(18,6)` |
| D8 Display | `12.50 USDT`; rupees as `₹1,250.00` |
| D9 IST, +91, IFSC, UPI cap | Unchanged (only the currency changed) |
| Themes | **theme5 only** (rule in `cadiplay/web/CLAUDE.md`). Themes 1–4 still show ₹ |
| Still open | D6/D7: HUIDU must confirm USDT on the agency and on TADA Fish, and new player prefixes (§6) |

**How the rupee side works**
- The player always types **USDT**. A UPI / bank deposit shows "Pay ₹X". A UPI / bank
  withdrawal shows "You receive ₹X".
- The API stores `fiat_amount`, `fiat_currency='INR'` and `exchange_rate` on the
  `transactions` row (and on `affiliate_payouts` for bank / UPI payouts).
- Rupees are rounded **down** to the paisa.
- A later rate change never alters a request that is already pending: staff check or pay
  exactly the rupees on the row.
- Crypto rows have no rupee side (all three columns are NULL).

---

## 2. Values used (old ₹ ÷ 100)

| Setting | Old | Now (USDT) | Where it can be changed |
|---|---|---|---|
| Minimum deposit | — | **1** | env `MIN_DEPOSIT`, or Admin → Settings → Currency |
| Minimum withdrawal | ₹500 | **5** | env `MIN_WITHDRAWAL`, or Admin |
| UPI daily withdrawal cap | ₹5,000 | **50** (= ₹5,000) | env `UPI_DAILY_WITHDRAWAL_LIMIT`, or Admin |
| Deposit quick chips | 500/1000/2500/5000/10000 | **5/10/25/50/100** | env `DEPOSIT_QUICK_AMOUNTS`, or Admin |
| `GAME_MIN_LAUNCH_BALANCE` | 100 | **1** | env |
| Affiliate `default_cpa_amount` | 500 | **5** | Admin → Affiliates → Settings |
| Affiliate `cpa_min_deposit` | 500 | **5** | same |
| Affiliate `default_min_deposit` | 4,000 | **40** | same |
| Affiliate `min_payout_threshold` | 5,000 | **50** | same |
| AI fraud amount thresholds | 50,000 / 20,000 | **500 / 200** | `core/ai/services.py` |
| Demo player play money | 1,000 + 5,000 bonus | **10 + 50 bonus** | `services.create_demo_session` |
| Seed games min / max bet | 10 / 1,00,000 | **0.10 / 1,000** | `database/seed/03_games.sql` |
| Live ticker "big win" highlight | 10,000 | **100** | `web/src/components/LiveTicker.jsx` |

Runtime overrides are `platform_settings` keys: `usdt_inr_rate`, `min_deposit`,
`min_withdrawal`, `upi_daily_withdrawal_limit` and `deposit_quick_amounts`. Each falls back
to its env / settings value.

---

## 3. What changed

### 3.1 Backend (`cadiplay/api`)
| File | Change |
|---|---|
| `config/settings.py` | `PLATFORM_CURRENCY` (USDT), `FIAT_CURRENCY` (INR), `USDT_INR_RATE`, `MIN_DEPOSIT`, `MIN_WITHDRAWAL`, `UPI_DAILY_WITHDRAWAL_LIMIT`, `DEPOSIT_QUICK_AMOUNTS`. `GAME_PROVIDER['CURRENCY_CODE']` defaults to `PLATFORM_CURRENCY`. `GAME_MIN_LAUNCH_BALANCE` defaults to 1 |
| **new** `core/currency.py` | One place for the currency rules: `CURRENCY`, `rate()`, `limit()`, `quick_amounts()`, `to_fiat()` / `from_fiat()` (round down), `fiat_snapshot()`, `money()` / `fiat_money()`, `public_config()`, `save_config()` (validated admin save) |
| `core/models.py`, `affiliate_models.py`, `agent_models.py` | All 9 `currency` defaults changed to `'USDT'`. `Transaction` and `AffiliatePayout` gain `fiat_amount`, `fiat_currency` and `exchange_rate` |
| **new** `core/migrations/0003_platform_currency_usdt.py` | Schema only. Adds the 3 fiat columns, and sets the MySQL `currency` column default to USDT on the 9 tables. Idempotent. **Converts no money** |
| `database/init.sql`, `demo.sql` | USDT defaults and the fiat columns, for fresh databases |
| `core/services.py` | `create_deposit` enforces the USDT minimum and stores the fiat snapshot. `create_withdrawal` enforces the USDT minimum, applies the UPI cap from settings (message shows USDT and ₹), stores the fiat snapshot and returns the fiat fields. The currency preference is no longer player-editable (always USDT) |
| `core/views.py`, `core/urls.py` | New public `GET /api/v1/currency`. New admin `GET/PUT /api/v1/admin/currency`. The deposit view no longer defaults to INR. The player's `wallet/transactions` list returns the fiat fields |
| `core/admin_services.py` | Cashier rows (deposit / withdrawal queues, reports) include `fiat_amount`, `fiat_currency` and `exchange_rate` |
| `core/game_services.py` | Launch sends `GAME_PROVIDER['CURRENCY_CODE']` (USDT); TADA Fish still sends `TADA_FISHING_CURRENCY_CODE` (USD). **A callback in any other currency (e.g. INR) is refused** (code 1, logged as rejected), so an old INR round can never move a USDT balance |
| `core/affiliate_services.py` | Programme defaults ÷100. The `inr()` helper is renamed `money_label()` and prints `12.5 USDT`. Payout requests store the fiat snapshot for bank / UPI. `get_program_settings()` always reports `currency: USDT` |
| `core/affiliate_admin_services.py`, `affiliate_commission.py`, `affiliate_plus.py`, `affiliate_plus_admin.py`, `bonus_services.py` | Messages and notifications print USDT. Docstring examples updated |
| `core/agent_services.py` | `get_program_settings()` always reports `currency: USDT` |
| `core/admin_services.py`, `backoffice_services.py`, `graphql_schema.py`, `geo.py`, `affiliate_commission.py`, `affiliate_plus.py`, `bonus_services.py` | The remaining `'INR'` fallbacks now use `CURRENCY` |
| `core/ai/services.py` | Fraud thresholds and chatbot replies in USDT |
| **new** `core/management/commands/convert_currency_to_usdt.py` | One-time conversion of existing data (§5) |
| **new** `core/test_currency.py` | 19 tests: rate, rounding, snapshot, limits, endpoint, launch / callback currency |
| `README.md` | Currency section and the upgrade commands |

### 3.2 Env (`.env.example`, `.env`, `.env.production`)
Added `PLATFORM_CURRENCY=USDT`, `USDT_INR_RATE=100`, `MIN_DEPOSIT=1`,
`MIN_WITHDRAWAL=5`, `UPI_DAILY_WITHDRAWAL_LIMIT=50` and
`DEPOSIT_QUICK_AMOUNTS=5,10,25,50,100`. Changed `GAME_CURRENCY_CODE=INR` to `USDT` and
`GAME_MIN_LAUNCH_BALANCE=100` to `1`.
**Not changed:** the agency UID, AES keys, server URLs and player prefixes (§6).

### 3.3 Frontends
| App | Change |
|---|---|
| `web` (player): shared code | **New** `src/lib/money.js`: `formatMoney` gives `12.50 USDT`, `formatFiat` gives `₹1,250.00`; also `toFiat` and `isFiatMethod`. **New** `src/hooks/useCurrency.js` reads `/api/v1/currency`. Updated `BigWins`, `GamePlayView`, `LiveTicker`, `layout/Header`, `lib/paymentDestination` (method limits) and `useCouponRedeem` |
| `web`: **theme5** | **Deposit**: USDT input, chips from the server, the minimum, and "Pay ₹X" for UPI / bank / e-wallet. **Withdraw**: USDT input, minimum and UPI cap from the server, "You receive ₹X" for UPI / bank. **Wallet, TopBar, RightRail, BetHistory, Bonus, Transactions** (which also shows the ₹ of UPI / bank rows), **Home, Onboarding** texts |
| `web`: themes 1–4 | **Not changed** (theme5-only rule). They still print ₹, although the numbers are now USDT |
| `admin` | `AdminShell` `inr()` now prints USDT (`usdt` alias), plus a new `fiatInr()`. `CashierAmount` shows "₹X @ rate" under UPI / bank rows in the deposit and withdrawal queues and the player profile. All "(₹)" labels and units read USDT. **New Settings → Currency tab** (`CurrencySettings.jsx`): rate, minimums, UPI cap, quick chips |
| `affiliate` | `lib/format.js` `inr()` prints USDT (`usdt` alias), plus `fiatInr()`. The payout list shows ₹ for bank / UPI payouts. Chart axis, profile currency, invite and terms texts |
| `affiliate-manager` | `lib/format.js` prints USDT |
| `agent` | `lib/format.js`: `money()` uses en-US grouping, plus a new `moneyWithUnit()` |

Counts and dates keep their `en-IN` formatting.

---

## 4. Checks run

- `manage.py check`: no issues. `makemigrations core --check`: no changes.
- `manage.py test core`: 345 tests. 342 pass. The same 3 tests **also fail on the unchanged
  last commit**: two from Django's 404 page under Python 3.15, and one in the
  affiliate-manager invite link. None of them involve currency.
- `convert_currency_to_usdt --dry-run` against the local DB works and changed nothing.
- All changed JS/JSX files parse. `npm run build` was not run (team rule).

---

## 5. Go-live steps (in order)

1. **HUIDU first (§6).** Get USDT enabled on the live and demo agencies and get the new
   player prefixes.
2. Turn games off (Admin, `game_status`) and stop the cashier, so nothing is written during
   the switch.
3. Settle open rounds: `python manage.py settle_stale_rounds`.
4. **Back up**: `python manage.py db_backup create`.
5. Deploy the code and the env (with the new prefixes).
6. `python manage.py migrate core` adds the fiat columns. Every Transaction read needs them,
   so this step is required. The conversion command also adds them if they are missing.
7. `python manage.py convert_currency_to_usdt --dry-run`, then check the totals it prints.
8. `python manage.py convert_currency_to_usdt --yes` on the live DB, then
   `--database demo --yes`, then `python manage.py demo_db sync`.
9. Test on demo (deposit, UPI withdrawal, game launch, a bet / win callback, a bonus, an
   affiliate payout, an agent transfer), then turn games back on.

**What the conversion command does** (one DB transaction per database):
- It divides every money column by the rate, using `ROUND(x/100, 2)`. Rates, percentages,
  odds, RTP, multipliers, partnership and counts are not touched.
- It sets `currency='USDT'`. On tables that have a currency column, it converts only rows
  not already in USDT.
- Before dividing, it keeps the original rupees of every deposit / withdrawal and affiliate
  payout in `fiat_amount` (`fiat_currency='INR'`, `exchange_rate=100`).
- It converts the money keys of the `affiliate_program` / `agent_program` settings,
  including the tier CPA values.
- It refuses to run twice. The run is recorded in the live DB's `platform_settings`
  key `currency_conversion` for each database.
- It needs `--yes`. `--rate` overrides the default of 100.
- On demo it skips the tables that demo copies from live (games, bonuses, payment methods,
  settings); `demo_db sync` brings those over.

---

## 6. Still needed from outside / open items

- **HUIDU:** confirm USDT is enabled on both agencies (errors 10013, 10018 and 10020 point to
  a currency or line problem). Confirm the code is exactly `USDT`; if they use another code,
  set `GAME_CURRENCY_CODE` to it. Confirm whether TADA Fish can run in USDT (it stays USD for
  now).
- **Lines without USDT (2026-12-28):** Aviator (Spribe) was refused with error 10018. When a
  line refuses USDT (10013 / 10018 / 10020), the launch is now retried once in **USD at 1:1**,
  and USD callbacks settle into the USDT wallet unchanged. See `_request_launch` in
  `core/game_services.py`. INR is never used as a fallback.
- **Player accounts per currency (2026-12-28):** USDT and USD launches now use their own member
  account: prefix + user id + `usdt` / `usd` (e.g. `h72add2usd`). This gets past error 10011
  for players bound to INR **without changing the prefix**, so new prefixes are no longer
  required for that reason. The older note follows.
- **New player prefixes:** HUIDU binds each player account to one currency (error 10011).
  `GAME_PLAYER_PREFIX` and `GAME_DEMO_PLAYER_PREFIX` must be set to **new values supplied by
  the owner / HUIDU**. They were deliberately not changed. Note: `.env` has a typo,
  `GAME_DEMO_PLAYER_PREFIX==h72add`.
- **Themes 1–4:** these still show ₹. Update them if they are ever used.
- **Per-provider `currency_code`** (Admin → Providers): launches always send the platform
  currency, so this field does not take effect. That was already true before this change.
- **Compliance:** see [USDT_USA_PAYMENTS.md](USDT_USA_PAYMENTS.md). Add address screening and
  tx-hash checks for crypto deposits, and don't target US players.
- `super_admin` (control plane) has no player money and was not changed.

## 7. Risks

- **Between deploy and conversion** the code reads INR numbers as USDT. Keep that window
  closed (step 2) and convert straight away.
- **Rounding:** amounts under ₹0.50 become 0.00 USDT, and each row rounds on its own. The
  dry run prints totals before and after.
- **Old HUIDU sessions:** an INR callback that arrives after the switch is refused. Settle
  it by hand from the callback log.
- **Rate changes:** these only affect new requests. Pending UPI / bank rows keep their stored
  rupees.
