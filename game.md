# Cadiplay — Project Overview

> A white-label, multi-tenant online gaming platform (casino, live casino, slots, sports,
> lottery, crash/instant games). One central **Super Admin** control plane onboards and
> brands many isolated **products**. `cadiplay/` is the reference product.
>
> Compiled 2026-12-24 from the code in this repository. The root [README.md](README.md)
> goes deeper but is partly out of date. It still describes a `cadiplay/mobile` app
> (no longer in the repo), PyTorch (now heuristics only), Daphne (now uvicorn) and older
> ports, and it predates the admin, affiliate, affiliate-manager and agent apps and
> themes 3 to 5. Where the README and this file disagree, this file reflects the current code.

Internal names you will see in code and docs: **Cadiplay** (repo, deploy domain
`cadiplay.online`), **Dollara** (package names, API README, default DB `dollara`) and
**Mahakal** (CI database names, pm2 process names). They all refer to the same product codebase.

---

## 1. Repository layout

```
cadiplay/                      ← git root
├── README.md                  ← long-form technical documentation (partly stale)
├── game.md                    ← this file
├── super_admin/               ← CONTROL PLANE (one per platform)
│   ├── api/                   ← Django control-plane API        (port 9000)
│   └── web/                   ← Next.js Super Admin console     (port 4010)
└── cadiplay/                  ← REFERENCE PRODUCT (one deployment = one product)
    ├── api/                   ← Django product API (REST + GraphQL + WS)  (port 5000)
    ├── web/                   ← Next.js player site, 5 swappable themes   (port 3000)
    ├── admin/                 ← Next.js staff back-office                 (port 3002)
    ├── affiliate/             ← Next.js affiliate partner portal          (port 3003)
    ├── agent/                 ← Next.js agent / downline panel            (port 3004)
    ├── affiliate-manager/     ← Next.js affiliate-manager panel           (port 3005)
    └── .github/               ← CI/CD workflow + nginx templates
```

| App | Users | Auth |
|---|---|---|
| `super_admin/web` | Platform operator | Super-admin JWT (master DB `users`), single active session |
| `cadiplay/web` | Players | Player JWT; registration, login, demo login |
| `cadiplay/admin` | Internal staff | Admin JWT, staff groups + per-page permissions |
| `cadiplay/affiliate` | External marketing partners | Email + password + optional 2FA (TOTP) |
| `cadiplay/agent` | Downline operators (agent tree) | Username + password, no 2FA |
| `cadiplay/affiliate-manager` | Staff who look after a set of affiliates | Login ID + password, read-only on assigned affiliates |

---

## 2. Technology stack

**Backend (both APIs)**: Python 3.12, Django 5.1, Django REST framework, MySQL 8
(`mysqlclient`), PyJWT (HS256), bcrypt, `cryptography` (AES-256-ECB for the game
aggregator; RSA-2048 / RSA-PSS-SHA256 for the Super Admin webhook), `requests`,
`python-dotenv`, `django-cors-headers`, `openpyxl` (Excel exports), NumPy.
Product API only: Strawberry GraphQL (pinned `graphql-core<3.3`), Django Channels and
**uvicorn + websockets** as the ASGI server (Daphne was removed). Gunicorn is still listed.

**Frontend (all six Next.js apps)**: Next.js 14 (App Router), React 18, Tailwind CSS 3,
lucide-react, SweetAlert2. Player web also uses Zustand (auth + light/dark theme),
`graphql-request` and `clsx`. Affiliate portal uses `qrcode`. Player web ships a PWA
service worker (`public/sw.js`, `offline.html`, `manifest.js`).

**Infra**: GitHub Actions → AWS EC2 over SSH; Nginx reverse proxy + TLS; PM2 for Node
processes; MySQL 8.

---

## 3. Architecture

```
   super_admin/web ──JWT──► super_admin/api ──► Master MySQL DB
                                 ▲   │          (products, urls, branding, databases,
         config pull (HTTP,      │   │           product_themes, product_credentials,
         X-Product-Token, cached)│   │           webhook_deliveries, users)
                                 │   ▼ signed data webhook (RSA-PSS)
 web/admin/affiliate/agent/ ──► cadiplay/api ──► Product MySQL DB (+ optional demo DB)
 affiliate-manager (REST/GQL/WS)     │
                                     └──AES launch / callbacks──► External game aggregator
```

- **Hard isolation.** Each product deployment owns its own MySQL database. Super Admin
  never connects to a product DB at runtime, and a product never touches the master DB.
  They talk only over HTTP.
- **Config pull.** `cadiplay/api/services/control_plane.py` fetches the product's identity,
  branding, live theme and webhook public keys from Super Admin, identified by the
  product's own API key (`PRODUCT_CONFIG_TOKEN`, `pk_…`). The result is cached for
  `CONTROL_PLANE_CACHE_TTL` (60 s), with a 24 h last-known-good copy and a 10 s cooldown
  after a failure. Branding, theme and key changes reach the product without a redeploy.
- **Signed data webhook.** Super Admin reads and acts on product data by signing HTTP
  calls to `/api/v1/webhooks/super-admin/data/<resource>` (plus `/<dataset>/<pk>` and
  `/<dataset>/<pk>/actions/<action>`). The product verifies the signature against the
  public key named by `X-SA-Key-Id`, rejects requests older than 300 s, records each
  nonce in `super_admin_webhook_nonces`, and returns only whitelisted columns. Contract:
  [super_admin/api/WEBHOOK_DATA_CHANNEL.md](super_admin/api/WEBHOOK_DATA_CHANNEL.md).
- **Clean layering in the product API.** Views do HTTP only, `*_services.py` hold the
  business logic, `repositories.py` does data access, and `services/game_provider.py` is
  the only code that speaks the aggregator's wire protocol.
- **Tenant resolution.** A deployment serves a single product, resolved from its API key
  via the config pull. It is exposed as `request.tenant` by `TenantResolverMiddleware`.
  All data lives on the Django `default` connection; `TenantRouter` is effectively inert.

---

## 4. Super Admin (control plane)

**`super_admin/api`** (Django, master DB `cadiplay_master`):
- Models: `Product`, `ProductTheme`, `Branding`, `Url`, `Database`, `ProductCredential`,
  `WebhookDelivery`, `User`, `UserSession`.
- Provisioning (`services/tenant_provisioning.py`) creates the product DB, applies
  `cadiplay/api/database/init.sql`, issues an RSA key pair and seeds theme rows.
- Endpoints under `/api/v1/`:
  - `super-admin/auth/login`.
  - Products: CRUD, disable, delete, generate API key, database, URLs, branding (plus
    upload).
  - Themes: catalog, per-product list, activate, enable/disable.
  - `test-connection`.
  - Credentials: view, generate, rotate, mark delivered.
  - Product data: `users`, `data/summary`, `data/<dataset>`, toggle a game's `active`
    flag, and `data-webhook/{summary,deliveries,<dataset>}`.
  - Public: `public/products/<id>/branding`, `public/products/<id>/theme`.
  - `product/config`, the product's config pull.
- Commands: `seed_master` and `seed`. Default login after seeding: `superadmin` / `Admin@123`.

**`super_admin/web`** (Next.js, port 4010): login, overview, products (CRUD, branding,
themes modal, credentials) and a per-product data viewer (`products/[id]/data`).

**Theme catalog** ([super_admin/api/tenants/themes.py](super_admin/api/tenants/themes.py)):
exactly one active theme per product, stored in the `product_themes` table.

| Key | Name |
|---|---|
| `theme1` | Classic (original Cadiplay look) |
| `theme2` | Aurora (dark navy, hover-expanding icon sidebar) |
| `theme3` | Velocity |
| `theme4` | Exchange (teal sports-exchange skin, back/lay odds boards) |
| `theme5` | Velplay (**frontend platform default**, and the theme currently being worked on) |

---

## 5. Product API (`cadiplay/api`)

### Module map (`core/`)
| Area | Files |
|---|---|
| Player auth, wallet, games, admin | `views.py`, `services.py`, `admin_services.py`, `auth_jwt.py`, `login_protection.py` |
| Gaming module | `game_services.py`, `game_admin_services.py`, `game_schemas.py`, `game_logging.py`, `repositories.py`, `services/game_provider.py` |
| Bonuses / wallet | `bonus_services.py`, `wallet_adjustments.py`, `bank_accounts.py` |
| Back-office parity | `backoffice_models.py`, `backoffice_services.py`, `backoffice_reports.py`, `backoffice_views.py` |
| Affiliates | `affiliate_*.py` (models, auth, services, views, urls, commission, NGR, verification, assignment, transactions, "plus" extras, admin) |
| Affiliate managers | `affiliate_manager_*.py` |
| Agents | `agent_*.py` |
| Data tools | `data_edit*.py`, `data_export.py`, `data_relations.py`, `db_backups.py`, `db_backup_views.py` |
| Demo environment | `demo_environment.py`, `demo_middleware.py`, `demo_views.py` |
| Realtime / GraphQL | `consumers.py`, `routing.py` (WS `/ws`), `graphql_schema.py`, `graphql_rate_limit.py` |
| Super Admin channel | `webhook_views.py`, `super_admin_data.py`, `services/webhook_verify.py`, `services/super_admin_keys.py` |
| Misc | `geo.py`, `ip_tracking.py`, `admin_notifications.py`, `file_log_store.py`, `ai/services.py` |

### Database tables (product DB)
- **Players & money**: `users`, `user_settings`, `wallets` (main, locked, bonus and
  `wagering_balance`), `transactions`, `manual_wallet_adjustments`,
  `player_bank_accounts`, `withdrawal_stages`, `login_attempts`, `login_alerts`.
- **Games**: `game_providers` (per-provider aggregator credentials), `game_categories`,
  `games` (`game_uid`, `game_type`, `is_active`, `sort_order`), `game_sessions`,
  `game_rounds` (unique `serial_number`), `game_callback_logs`, `bets`.
- **Bonuses & content**: `bonuses`, `user_bonuses`, `bonus_providers`,
  `bonus_excluded_affiliates`, `bonus_translations`, `banners`, `promotion_posters`,
  `faqs`, `platform_settings`.
- **Back-office**: `staff_groups`, `staff_group_permissions`, `payment_methods`,
  `payment_providers`, `payment_bin_rules`, `payment_frontend_rules`, `blocked_ips`,
  `login_history`.
- **Affiliates**:
  - Core: `affiliates`, `affiliate_links`, `affiliate_clicks`, `affiliate_referrals`.
  - Money: `affiliate_commission_ledger`, `affiliate_commission_runs`,
    `affiliate_commission_statements`, `affiliate_payouts`, `affiliate_payout_methods`.
  - Compliance and admin: `affiliate_creatives`, `affiliate_kyc_documents`,
    `affiliate_fraud_flags`, `affiliate_audit_logs`, `affiliate_login_challenges`,
    `affiliate_extras`, `affiliate_player_assignments`, `notifications`.
  - Managers: `affiliate_managers`, `affiliate_manager_assignments`.
- **Agents**: `agents` (tree via `tree_path`), `agent_transfers`, `agent_settlements`,
  `agent_audit_logs`.
- **Security**: `super_admin_webhook_nonces`.

Schema: `database/init.sql` (schema only). Seeds in `database/seed/`, loaded in order:
`01_game_providers` (32 providers), `02_game_categories` (8 categories),
`03_games` (~549 games) and `04_admin_user`. A demo dump is in `database/demo.sql`.

**Game categories**: `all_games`, `slots`, `live_casino`, `ai_games`, `sports`,
`virtual_sports`, `lottery`, `fantasy`.

**Seeded providers include**: Arcade, Esports, Instant Games, Live Casino, Poker, Slots,
Sportsbook, India Lotto, Odin Cockfighting, Smartsoft, Spribe, PG Soft, Galaxsys, MAC88,
Veliplay, turbogamesasia, 18 Peaches, Aura Gaming, CasinoLive, Evolution Live,
TADAgaming, GILIgaming, India Poker Game, IN OUT MINI GAMES, Fish Game, iDeal, PgsGaming,
LuckSportsGame, Slot Game, SportsGame, aviatrix and jilli. They are seeded with no
credentials; set those in the admin console.

### Migrations
Django migrations are now used for `core` (`0001_existing_schema` as the baseline,
`0002_login_protection`). A custom `migrate` command and `rehearse_migrations` (which
dry-runs pending migrations on a copy of the DB) wrap them. Many idempotent `ensure_*`
management commands add columns and tables to older databases.

### Management commands
`archive_database_logs`, `backfill_opening_credit_deposits`, `db_backup`, `demo_db`,
`ensure_*` (affiliate extras, managers, player assignments, qualification columns, bonus
rules, card layout, manual wallet adjustments, payment method columns, player bank
accounts, staff login column), `login_failure_report`, `merge_orphan_payouts`,
`repair_incomplete_signups`, `replay_sports_settlements`, `run_affiliate_commissions`,
`settle_stale_rounds`.

### File-based audit logs
JSON-lines files under `api/logs/`: `admin_audit.log`, `affiliate_audit.log`,
`agent_audit.log`, `game_callbacks.log` and `login_history.log`. Each rotates at 50 MB
and keeps 20 backups. The old MySQL log tables are archived and dropped by
`archive_database_logs`.

---

## 6. The gaming module (aggregator integration)

Games run in an **iframe** served by an external aggregator. Bets and wins settle back
into the player's wallet through an encrypted callback. Full doc:
[cadiplay/api/docs/GAMES.md](cadiplay/api/docs/GAMES.md); raw log format:
[GAME_RAW_LOGS.md](cadiplay/api/docs/GAME_RAW_LOGS.md).

**Launch** (`POST /api/v1/games/launch`, player JWT, body `{gameUid, gameName}` or the
legacy `GAME_UID`/`GAME_NAME`):
1. The global switch (`platform_settings.game_status`) and the game's own `is_active` must
   both be on.
2. The main balance must be at least `GAME_MIN_LAUNCH_BALANCE` (default 1 USDT).
3. A `game_session` is opened, and an AES-256-ECB payload is sent to the aggregator.
4. The response is `{game_url, session_uid}`, and the frontend loads `game_url` in an iframe.

Error codes: `auth_error` 401, `account_error` 403, `game_off` 403, `invalid_params` 400,
`game_not_found` 404, `balance_error` 402, `server_error` 502.

**Callback** (`POST /api/v1/games/callback`, also `/game/` for legacy shared agency
accounts). It has no JWT; authentication is the AES payload. Steps:
1. Decrypt the payload.
2. Validate it.
3. Resolve the user from `member_account` minus the player prefix.
4. Handle a heartbeat: if `bet == win == 0`, return the balance and write nothing. A
   sportsbook bet-slip result is the exception and is settled.
5. Idempotency pre-check on `serial_number`.
6. Settle under `SELECT … FOR UPDATE` in an atomic block:
   - insert the `game_round` first (the unique `serial_number` stops a racing duplicate);
   - apply `net = win − bet` to `main_balance` and reduce `wagering_balance`;
   - update the session totals;
   - write a `bet_settlement` transaction.
7. Write an audit line to `logs/game_callbacks.log`.

Duplicates can never double-settle: idempotency is enforced by the pre-check, the unique
constraint and race-loss handling.

**Demo players** use a separate agency account (`GAME_DEMO_*`) and never fall back to
the real one. A callback that uses demo credentials for a non-demo player is rejected.
`GAME_MOCK_LAUNCH=1` serves a local mock game frame (`games/mock-launch`).

**Admin gaming**: catalog CRUD, master switch, statistics (24 h and all-time GGR, active
sessions), P&L series, top games, round search, bet history with round results, and
"settle stale rounds".

### 6.1 HUIDU aggregator API (from `GameApi Doc EN.docx`)

The aggregator is **HUIDU**. Its API guide is [GameApi Doc EN.docx](GameApi%20Doc%20EN.docx)
in the repo root. The code speaks this protocol in `services/game_provider.py`, and the
legacy callback path `/game/` exists for "Winco/Huidu" shared agency accounts.

**Credentials in the document** (kept exactly as given, not changed):

```
"agency_uid" : "8dee1e401b87408cca3ca813c2250cb4",
"aes_key"    : "68b074393ec7c5a975856a90bd6fdf47",
"server_url" : "https://jsgame.live"
```

**Credentials the project actually uses** (your own, left unchanged; values live only in
the env files):

| File | `GAME_SERVER_URL` | Agency UID | Prefix | Demo agency |
|---|---|---|---|---|
| `cadiplay/api/.env` (local) | `https://cm2izx.hdonegame.com` | `d28a…5239` | `h72add` | same account and server as live |
| `cadiplay/api/.env.production` | `https://huidu.bet` | `2cb9…b4ec` | `h388d8` | `f1c9…3cc5` on `https://jsgame.live`, prefix `hc4d11` |

The document's `agency_uid` (`8dee…`) matches neither file. To use it, put it in
`GAME_AGENCY_UID` / `GAME_AES_SECRET_KEY` / `GAME_SERVER_URL`, or in the
`GAME_DEMO_*` vars, or on a provider row in Admin → Providers (per-provider
`agency_uid`, `aes_secret_key`, `server_url`, `player_prefix`, `currency_code`).

**Encryption**:
- AES-256-ECB with PKCS7 padding, Base64-encoded.
- The key is the 32-character `aes_key` string, used as UTF-8 bytes.
- Every request is the envelope `{agency_uid, timestamp (ms), payload: AES(JSON)}`.

**Endpoints in the document**:

| # | Endpoint | Purpose | Used by this project? |
|---|---|---|---|
| 1 | `POST {SERVER}/game/v1` | **Seamless** launch. Payload: `agency_uid, member_account, game_uid, credit_amount, currency_code, language, timestamp`, plus optional `home_url`, `platform` (1 = web, 2 = H5), `callback_url`. It returns `game_launch_url` | ✅ `request_launch_url` (`GAME_LAUNCH_PATH=/game/v1`) |
| 2 | `POST {callback_url}` (inbound) | **Seamless** bet/win callback. Payload: `serial_number` (UUID; a retry repeats it, so answer with code 0 and the balance), `currency_code, game_uid, member_account, bet_amount, win_amount` (a negative amount means a refund), `game_round, data` (sports detail), `timestamp`. The reply is `{code:0, msg:"", payload: AES({credit_amount, timestamp})}`, where `credit_amount = balance − bet + win`. On code 1 the provider **retries**, and the balance must always be returned | ✅ `POST /api/v1/games/callback` and `/game/` |
| 3 | `POST {SERVER}/game/v2` | **Transfer** wallet mode: launch plus deposit or withdraw into the provider wallet. `credit_amount` > 0 deposits, < 0 withdraws, 0 queries, and a unique `transfer_id` is required. It returns `before_amount`, `after_amount`, `transaction_id` and `transfer_status` (1 ok, 2 failed) | ❌ not implemented (the project is seamless-only) |
| 4 | `POST {SERVER}/game/transaction/list` | Bet records for a period: `from_date`/`to_date` (UTC ms, same day, within the last 60 days), `page_no`, `page_size` (1–5000) | ❌ not implemented (it could be used for reconciliation) |
| 5 | `GET {SERVER}/game/providers?agency_uid=&currency=&lang=&code=` | Supplier list: `code, name, currency, lang, status` | ❌ not implemented (providers are seeded) |
| 6 | `GET {SERVER}/game/list?agency_uid=&code=&currency=&lang=` | Game list per supplier: `game_uid, game_name, game_type, lang, status, currency` | ❌ not implemented (catalog is seeded in `03_games.sql`) |

Amounts are in "Yuan", which simply means major currency units (USDT here; see [currency.md](currency.md)).
`member_account` is the prefix plus the user id. It must be a–z and 0–9 only, at least 3
characters, and 4 to 20 is recommended.

**Aggregator response codes**:

| Code | Meaning |
|---|---|
| 0 | Success |
| 10002 | Agency does not exist |
| 10004 | Payload error |
| 10005 | System error |
| 10008 | Game does not exist |
| 10011 | Player currencies do not match |
| 10012 | Player name already exists |
| 10013 | Currency not supported |
| 10014 | PlayerName is incorrect |
| 10015 | Account must be a–z / 0–9 |
| 10016 | Account frozen |
| 10017 | Manufacturer does not exist |
| 10018 | Line doesn't support the currency |
| 10020 | Carrier has no currency configured |
| 10022 | Incorrect parameters |
| 10023 | Player name must be at least 3 characters |
| 10024 | Wallet mode mismatch |
| 10025 | Insufficient wallet balance |
| 10026 | Transfer failed |
| 10027 | Transfer order already exists |
| 10028 | Start/end date required |
| 10029 | Dates must be the same day |
| 10030 | Too many requests |
| 10031 | Only the last 60 days can be queried |
| 10032 | End date must be after the start date |
| 10033 | `home_url` cannot contain `?` |
| 10034 | Scheduled maintenance |

The code doesn't map these individually. Any non-zero code becomes a `ProviderError`
showing `code=… msg=…`, which reaches the player as a `server_error` (502).

**Differences between the document and the code**:
- `platform`: the document expects an **int** (1 = web, 2 = H5), but the code sends the
  string `'web'`.
- `credit_amount` at launch is the player's **playable** balance (main + bonus − locked).
- The callback ack returns the playable balance as well.
- In `.env`, `GAME_CALLBACK_BASE_URL=http://localhost:8000` doesn't match the API port
  (5000). Neither address can be reached by HUIDU anyway: a real callback needs a public
  URL, such as `https://api.cadiplay.online` in production.
- In `.env`, `GAME_DEMO_PLAYER_PREFIX==h72add` has an extra `=`, so the prefix is read as
  `=h72add`, which breaks the a–z/0–9 rule. Production is fine (`hc4d11`).

---

## 7. Money flow & currency

### 7.1 Currency

> **Changed 2026-12-24: the platform currency is now USDT.** Full details, the values
> used and the go-live steps are in [currency.md](currency.md). The existing data is
> converted by `convert_currency_to_usdt`, which **has not been run yet**.

- **The platform runs in USDT** (`settings.PLATFORM_CURRENCY`, one source in
  `core/currency.py`). Every `currency` column defaults to `'USDT'`. Every API amount
  is USDT.
- **Amounts** are `DECIMAL(18,2)`. Manual adjustments reject more than 2 decimal places.
- **UPI / bank / e-wallet are kept.** The player enters USDT, and the rupee figure at the rate
  (`USDT_INR_RATE`, default **1 USDT = ₹100**) is shown and stored on the row
  (`fiat_amount`, `fiat_currency='INR'`, `exchange_rate`), fixed at request time and
  rounded down. Admins change the rate and limits in Settings → Currency
  (`/api/v1/admin/currency`). Frontends read `GET /api/v1/currency`.
- **Display**: `12.50 USDT` (en-US grouping). Rupees appear as `₹1,250.00` only beside a
  UPI or bank request. theme5 and every console are updated. Themes 1–4 still print ₹.
- **Game server**: launches send `currency_code=USDT` (`GAME_CURRENCY_CODE`) and the USDT
  balance. A callback in any other currency is refused.
  - **Exception:** Fish Game titles still launch with `TADA_FISHING_CURRENCY_CODE` (`USD`).
  - HUIDU must enable USDT, and **new player prefixes** are needed (error 10011).
- **Crypto rail**: USDT TRC20 / ERC20 / BEP20 withdrawals and crypto deposit methods have no
  rupee side.

### 7.2 Player wallet (`wallets` row, one per player)

| Field | Meaning |
|---|---|
| `main_balance` | **Real money**. The only balance that can be withdrawn. |
| `bonus_balance` (+ `sports_bonus_balance`) | Bonus credit. It can be staked but not withdrawn until its wagering is met. |
| `locked_balance` | A hold placed by a pending withdrawal. The money hasn't left `main_balance` yet. |
| `exposure_balance` | Money tied up in open sports and exchange bets. |
| `wagering_balance` | Remaining turnover requirement. Each settled bet reduces it, down to 0. |

The wallet API (`GET /api/v1/wallet`) returns these figures:
- `available` and `withdrawable` = `main − locked`;
- `playable` = `main + bonus − locked`;
- `total` = `main + bonus`;
- the `hasPendingDeposit` and `hasPendingWithdrawal` flags.

`GET /wallet/breakdown` adds bonuses still being wagered, grouped by source (joining,
deposit, referral, game, cashback, promo, manual), lifetime deposits and withdrawals, and
game totals (staked, won, net).

**Ledger**: every money movement is a `transactions` row.
- `type`: `deposit`, `withdrawal`, `bonus_credit`, `bet_settlement`, `refund` or
  `adjustment`.
- `status`: `pending`, `processing`, `completed`, `failed`, `rejected` or `cancelled`.
- Plus `payment_method`, `reference_number` (UTR or payout destination),
  `payment_proof_url`, `provider_id` / `provider_payment_id` and `notes`.

### 7.3 Deposits (player → platform): manual, admin-confirmed

There is **no automatic payment-gateway integration**. Deposits are offline transfers
that a staff member checks by hand (`core/services.py`).

1. **Methods.** `GET /wallet/deposit/methods` lists the active, deposit-capable
   `payment_methods` that staff set up in Admin → Cashier → Payment methods. Each has a
   `method_type`, min/max amount, logo and the **account to pay into**:

   | `method_type` | Destination fields shown to the player |
   |---|---|
   | `upi` | UPI ID (required), QR image, account name |
   | `bank` | account name, account number, IFSC (required); bank name, branch |
   | `crypto` | wallet address (required); network (e.g. TRC20), QR image |
   | `wallet` (e-wallet) | account number (required); name, QR image |
   | `card`, `other` | none |

2. **Request.** The player pays outside the site, then calls `POST /wallet/deposit` with
   the amount, the method and, optionally, the **UTR / reference number**.
   - They can upload a **payment screenshot** (`/wallet/deposit/proof`): PNG, JPG or WEBP,
     5 MB at most, checked by its file header. It is stored under
     `uploads/<tenant>/deposits/`.
   - The new transaction is `pending`, and **no balance changes**.
   - A UTR can be used only once across all deposits.
   - A player can have only **one open deposit** at a time, checked under a wallet row
     lock.
   - Affiliate tracking params (if present) tie the deposit to the referring affiliate.
3. **Staff review** (Admin → Deposits, `admin/deposits/<id>/confirm` or `/reject`).
   - **Confirm**: sets the deposit to `completed` and **credits `main_balance`**. It can
     never credit twice: anything not `pending` is refused. It then triggers:
     - the deposit-match bonus;
     - any referral bonus that pays on deposit;
     - the affiliate FTD and lifetime-deposit tracking. Commission itself comes from the
       nightly run.
   - **Reject**: sets `rejected` with a reason, and nothing is credited.

### 7.4 Withdrawals (platform → player): hold, then admin payout

1. **Request** (`POST /wallet/withdraw`) with a method and payout destination:

   | Method | Required details |
   |---|---|
   | `upi` | UPI ID (must contain `@`) |
   | `bank_transfer` | account holder name, account number (digits only), IFSC, bank name. Players can pick a **saved bank account** (`/wallet/bank-accounts`, table `player_bank_accounts`) instead |
   | `crypto` | network + wallet address (USDT TRC20 / ERC20 / BEP20 in the UI) |

   The destination is flattened into `reference_number`, e.g.
   `UPI: name@bank` or `Name: … | A/C: … | IFSC: …`, so staff know where to send the money.
2. **Rules**:
   - only `main − locked` can be withdrawn, so **bonus money can't be withdrawn**;
   - the **minimum is 5 USDT** (`min_withdrawal`);
   - **UPI is capped at 50 USDT (₹5,000) per IST calendar day**
     (`upi_daily_withdrawal_limit`), counting pending and paid requests, so splitting a
     payout doesn't get around the cap;
   - UPI and bank requests store the rupees to pay at the rate of the day;
   - only **one open withdrawal** at a time.
3. **Hold.** The amount is added to `locked_balance`, and `main_balance` is unchanged.
   Five `withdrawal_stages` rows are created, all `pending`: account verification,
   duplicate check, wagering compliance, final approval and payment processing.
4. **Staff action** (Admin → Withdrawals):
   - **Approve**: staff send the money outside the system. Approval then debits
     `main_balance`, releases the hold and marks the stages `passed`. The balance must
     still cover the amount.
   - **Reject**: releases the hold only, since nothing was debited, and marks the
     stages `failed`.

### 7.5 Other ways money moves

- **Game play.** Each aggregator callback moves `net = win − bet` into `main_balance` as
  a `bet_settlement` row (see §6). Stakes count toward wagering.
- **Bonuses** (`core/bonus_services.py`):
  1. A bonus (joining on registration, deposit match, referral, cashback, promo code or
     manual) is credited to `bonus_balance`, with `wagering_required = amount ×
     multiplier`.
  2. Each settled stake adds to `wagering_completed`.
  3. When the target is reached, the bonus **converts**: it moves from `bonus_balance`
     into withdrawable `main_balance`.
- **Manual adjustments by staff** (Admin → Users → Adjust,
  `admin/users/<id>/wallet/adjust`). Staff must pick a wallet:
  - **Real Money** moves `main_balance` as an `adjustment` row (marker
    `manual_real_money`);
  - **Bonus Money** moves `bonus_balance` as a `bonus_credit` row (marker
    `manual_bonus_money`).

  The amount is signed (positive adds, negative deducts) and can't take a balance below
  0. The responsible admin is stored in `manual_wallet_adjustments` and written to
  `admin_audit.log`.
- **Agent credit chain** (`core/agent_services.py`, `agent_admin_services.py`). It works
  like a bookmaker's credit line:
  - **Staff → agent**: `admin/agents/<id>/credit` adds or removes platform credit on
    `agents.balance`. A clawback is capped at the agent's available credit.
  - **Agent ↔ the agent directly below**: `agent/transfer` with direction `down` (give)
    or `up` (pull back). Both balances move in one locked transaction, and the child's
    `credit_reference` tracks how much has been extended to it.
  - **Agent ↔ their own player**:
    - `down` debits the agent and credits the player's `main_balance`;
    - `up` pulls back only the player's unencumbered money (`main − exposure − locked`).
    - Both also write the player's cash ledger.
  - Every transfer records the post-balances of both sides in `agent_transfers`, which
    is the source for the transfer statement report.
  - **Settlement** (`agent/settle`): records a signed P&L settlement and moves the
    downline's `unsettled_pl` into `settled_pl`. Cash changes hands outside the system,
    so this is a record, not a wallet movement.
- **Affiliate commission & payouts** (`core/affiliate_commission.py`,
  `affiliate_services.py`):
  1. The nightly `run_affiliate_commissions` writes `affiliate_commission_ledger` rows:
     revenue share on NGR (e.g. 100 USDT NGR at 30% = 30 USDT), CPA on the first deposit
     (default 5 USDT), and overrides to parent affiliates (e.g. 5%).
     - Tiers by FTD count: Bronze 0, Silver 11, Gold 31, Platinum 81.
     - Entries go `pending` → `approved` after the settlement period. They can also be
       `rejected` or `clawed_back`.
  2. Once approved commission reaches the **payout threshold** (default **50 USDT**, set
     per affiliate or for the programme), the affiliate requests a payout to a saved
     payout method (`bank`, `upi` or `crypto`, details masked).
     - Only one payout can be in progress.
     - The claimed ledger rows are stamped so they can't be claimed twice.
  3. Staff move the payout `requested` → `approved` → `paid`, with a transfer reference,
     or `rejected`. This can be done in bulk. The money is sent outside the system.

---

## 8. Player web app (`cadiplay/web`)

**Routes**: `/` home, `/login`, `/register`, `/onboarding`, `/games/[category]`,
`/play/[slug]`, `/providers`, `/promotions`, `/bonus`, `/deposit`, `/withdraw`, `/wallet`,
`/transactions`, `/bet-history`, `/profile`, `/change-password`, `/support/chat`, `/app`
(app/APK download).

**Theme system**: every route file is a thin `<ThemePage routeKey="…">` dispatcher.
- A theme is a **complete UI**, meaning its own shell (header, sidebar, footer) plus its
  own version of every page, under `src/themes/<key>/`.
- Themes are **auto-discovered** at build time with `require.context`. Add a theme by
  adding a folder; ship one theme with `npm run extract-theme -- <key> <dest>`.
- The live theme comes from the API (`GET /api/v1/theme`, ultimately from Super Admin).
- `DEFAULT_THEME` is `theme5`, so the first paint matches what ships.

**Shared layers** (used by every theme): `services/` (`api.js`, `graphql.js`,
`tenant.js`), `store/` (Zustand `auth`, `theme`), and hooks for branding, game catalog,
search and play, wallet sync, deposit methods, coupons, demo login, banners, promotions,
FAQs, social links, the install prompt and unified login. Components include
`GamePlayView`, `GameCard`, `BannerCarousel`, `BigWins`, `LiveTicker` (WebSocket),
`WhatsAppButton` and `SplashScreen`.

> Team rule ([cadiplay/web/claude.md](cadiplay/web/claude.md)): **only work on theme5**,
> and **do not run `npm run build`**.

---

## 9. Staff admin (`cadiplay/admin`)

Back-office console with a dark slate sidebar (`AdminShell`). Screens:
- **Dashboard and people**: dashboard (charts, tables, notifications bell), users and
  online players, blocked IPs, staff and staff groups (`config/groups`) with per-page
  access control.
- **Money**: deposits and withdrawals approval queues, transactions, and the cashier
  (payment methods, providers, BIN rules, frontend rules).
- **Games**: games, sort order, categories, providers, bet history (round result modal).
- **Promotions and content**: bonus wizard (`bonus/create`, `list`, `exchange`),
  bonuses, promotions, banners, FAQs, social links, app download.
- **Partners**: the affiliates suite (list and detail with performance and statements,
  applications, verification and KYC, commissions, payouts, player assignment, managers,
  audit, settings including NGR deductions) and the agents suite (list and detail,
  applications, credit, audit, settings).
- **Data and operations**: reports with Excel/CSV export, database (table viewer and
  editor with references), DB backups (create, upload, check, restore, download), settings
  and the demo environment controls (`/demo/*` mirrors of the main screens).

The field layout follows a reference back-office; see
[cadiplay/admin/plan.md](cadiplay/admin/plan.md) for the parity checklist.

---

## 10. Partner portals

**Affiliate portal** (`cadiplay/affiliate`, port 3003). Public pages: landing, a
3-step `/apply` and `/apply/status`. Login supports 2FA, forgot and reset password.
After approval, a 4-step onboarding covers terms, payout method (UPI, crypto or bank),
KYC upload and the tracking link. The dashboard covers:
- tracking links, deep-link builder, creatives and QR codes;
- referrals, sub-affiliate network and overrides;
- earnings and commission statements, payouts and payout methods;
- reports, transactions, player activity, notifications, and profile with 2FA.

Tracking links resolve at the short URL `/r/<link_code>` on the API. Commission runs
(`run_affiliate_commissions`) are based on NGR, with configurable deductions and tiers.
See [cadiplay/affiliate/README.md](cadiplay/affiliate/README.md) and
`VELPLAY_FEATURE_GAP.md`.

**Agent panel** (`cadiplay/agent`, port 3004). The agents form a tree (`tree_path`
`/1/5/9/`), and the panel offers:
- dashboard (casino and sports breakdown), direct client agents and every player in the
  subtree;
- moving credit up and down the tree, and settling P&L;
- reports: transfer statement, settlement, transactions and real revenue;
- an applications queue.

The rules:
- every query is scoped by `downline_ids()`;
- player P/L is `win − bet` from `game_rounds`;
- a pending application is an agent row with no `tree_path`;
- the **first (root) agent must be inserted by hand**.

**Affiliate-manager panel** (`cadiplay/affiliate-manager`, port 3005). It is read-only
over the affiliates assigned to the manager, with a dashboard, affiliate list and detail
with performance, a share/invite link and the profile. Each staff user is created and
assigned in the admin console. An affiliate that isn't assigned answers like one that
doesn't exist, and responses are built from allow-lists.

---

## 11. API surface (prefix `/api/v1/` unless noted)

| Group | Examples |
|---|---|
| Root | `/` landing/status, `/health`, `/r/<code>`, `/game/`, `/graphql`, `/media/<path>`, WS `/ws` |
| Public | `branding`, `theme`, `settings`, `social-links`, `banners`, `promotion-posters`, `faqs`, `promotions`, `geo/detect`, `app/download`, `app/apk` |
| Player auth | `auth/register`, `auth/login`, `auth/demo`, `auth/change-password` |
| Wallet | `wallet`, `wallet/breakdown`, `wallet/deposit` (+ `methods`, `proof`, `<id>/confirm`), `wallet/withdraw`, `wallet/bank-accounts`, `wallet/transactions` |
| Bonus / referral | `bonuses/mine`, `bonuses/claim` (+ `preview`), `referral` |
| Games | `games`, `games/categories`, `games/detail/<slug>`, `games/trending`, `games/launch`, `games/bet`, `games/history`, `games/pnl`, `games/big-wins`, `games/callback` |
| Admin (`admin/…`) | ~150 endpoints: dashboard, users, wallet adjust, deposits, withdrawals, games, categories, providers, bonuses, banners, settings, bet history, demo, backups, staff, reports, data editor, notifications, `bo/*` back-office |
| Affiliate (`affiliate/…`, `admin/affiliates/…`) | ~97 endpoints |
| Agent (`agent/…`, `admin/agents/…`) | ~30 endpoints |
| Affiliate manager | `affiliate-manager/…`, `admin/affiliate-managers/…` |
| AI | `ai/fraud-score`, `ai/trigger-welcome-call`, `ai/chat` |
| Super Admin webhook | `webhooks/super-admin/data/<resource>`, `…/<dataset>/<pk>`, `…/<dataset>/<pk>/actions/<action>` |

---

## 12. Business rules worth knowing

- One product means one isolated DB. Super Admin reaches product data only through the
  signed webhook.
- Signed requests older than 300 s are rejected, and each nonce is stored.
- Exactly one active theme per product. A disabled product has no theme, so the frontend
  can show a maintenance page.
- A withdrawal locks its funds immediately, and rejecting it unlocks them.
  Available balance = main − locked.
- There is a welcome bonus on registration. Wagering requirements (`wagering_balance`)
  must be cleared before withdrawing.
- Demo environment: a separate demo DB (`MYSQL_DEMO_DATABASE`, which must differ from the
  live DB), demo IDs offset by `DEMO_ID_OFFSET` (900000000), 30-minute demo sessions and
  a separate demo game agency.
- Game launches are gated by the master switch, the per-game `is_active` flag and the
  minimum balance.
- Login protection: attempt tracking and alerts, optional captcha verifier
  (`LOGIN_CAPTCHA_VERIFIER`), and GraphQL rate limiting (`GRAPHQL_REQUESTS_PER_MINUTE`, 60).
- AI fraud score (`core/ai/services.py`) is a heuristic. It adds points for VPN, shared
  IP, a high amount, incomplete wagering, a new account and similar signals.
- Currency is **USDT** throughout (since 2026-12-24, see [currency.md](currency.md)).
  UPI and bank requests also record the rupees at 1 USDT = ₹100, fixed at request time.
  TADA Fish Game launches use `USD`. Full money flow is in §7.

---

## 13. Configuration

**`cadiplay/api/.env`** (see `.env.example`):
- Runtime: `PORT`, `API_URL`, `WEB_URL`, `AFFILIATE_URL`, `ALLOWED_HOSTS`.
- Secrets: `DJANGO_SECRET_KEY`, `JWT_SECRET`, `JWT_REFRESH_SECRET`.
- Login and rate limits: `LOGIN_CAPTCHA_VERIFIER`, `GRAPHQL_REQUESTS_PER_MINUTE`,
  `GRAPHQL_TRUSTED_PROXIES`.
- Databases: `MYSQL_*` (live), `MYSQL_DEMO_*` plus `DEMO_ENVIRONMENT`, `DEMO_AUTO_SETUP`,
  `DEMO_CATALOG_MAX_AGE`, `DEMO_ID_OFFSET`; `DB_BACKUP_DIR`.
- Control plane: `SUPER_ADMIN_URL`, `PRODUCT_CONFIG_TOKEN`, `CONTROL_PLANE_CACHE_TTL`,
  `SUPER_ADMIN_WEBHOOK_KEY_ID`, `SUPER_ADMIN_WEBHOOK_PUBLIC_KEY`.
- Game aggregator: `GAME_AGENCY_UID`, `GAME_AES_SECRET_KEY`, `GAME_PLAYER_PREFIX`,
  `GAME_SERVER_URL`, `GAME_LAUNCH_PATH`, `GAME_MOCK_LAUNCH`, `GAME_CALLBACK_BASE_URL`,
  `GAME_CALLBACK_PATH`, `GAME_HOME_URL`, `GAME_CURRENCY_CODE`,
  `TADA_FISHING_CURRENCY_CODE`, `GAME_DEFAULT_LANGUAGE`, `GAME_MIN_LAUNCH_BALANCE`,
  `GAME_HTTP_TIMEOUT`, and `GAME_DEMO_*` for the demo agency.

**`super_admin/api/.env`**: `PORT` (9000), `DJANGO_SECRET_KEY`, `JWT_SECRET`,
`ALLOWED_HOSTS`, `MASTER_MYSQL_*`, fallback `MYSQL_*`, optional `TENANT_SCHEMA_PATH`, and
an optional global `PRODUCT_CONFIG_TOKEN` fallback.

**Frontends**: `NEXT_PUBLIC_API_URL` everywhere. The player web also needs
`NEXT_PUBLIC_GRAPHQL_URL` and `NEXT_PUBLIC_WS_URL`. The admin needs `NEXT_PUBLIC_WEB_URL`
and `NEXT_PUBLIC_AFFILIATE_MANAGER_URL`, and the affiliate portal needs
`NEXT_PUBLIC_WEB_URL`. These values are baked in at build time.

---

## 14. Running locally

```bash
# 1. Control plane
mysql -u root -e "CREATE DATABASE IF NOT EXISTS cadiplay_master CHARACTER SET utf8mb4;"
mysql -u root cadiplay_master < super_admin/api/database/master.sql
cd super_admin/api && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && cp .env.example .env
python manage.py seed_master && python manage.py runserver 0.0.0.0:9000
cd ../web && npm install && npm run dev            # http://localhost:4010

# 2. Product API
cd cadiplay/api && python -m venv venv && . venv/bin/activate
pip install -r requirements.txt && cp .env.example .env
mysql dollara < database/init.sql && cat database/seed/*.sql | mysql dollara   # fresh DB
#   or for an existing DB: python manage.py rehearse_migrations && python manage.py migrate core
uvicorn config.asgi:application --host 0.0.0.0 --port 5000 --reload   # HTTP + /ws

# 3. Frontends (each: npm install && npm run dev)
cadiplay/web               # :3000
cadiplay/admin             # :3002
cadiplay/affiliate         # :3003
cadiplay/agent             # :3004
cadiplay/affiliate-manager # :3005
```

Default credentials: Super Admin `superadmin` / `Admin@123`. Product admin
`admin@mw2026.com`, using the production password hash kept by the seed.

---

## 15. Testing

Django tests live in `cadiplay/api/core/test_*.py` and cover:
- admin notifications and admin sessions;
- affiliate assignment, managers, NGR, portal players, transactions and verification;
- bank accounts, the data editor, DB backups, the file log store and GraphQL rate limits;
- login protection, performance, player reports, Super Admin data and wallet adjustment.

There is a custom `test_runner.py`.

```bash
cd cadiplay/api
python manage.py test core.test_affiliate_managers      # example
```

CI runs `manage.py check`, `makemigrations core --check`, and the
`test_super_admin_data`, `test_file_log_store`, `test_login_protection` and
`test_admin_notifications` tests against MySQL 8.

---

## 16. CI/CD & deployment

Workflow: [cadiplay/.github/workflows/deploy.yml](cadiplay/.github/workflows/deploy.yml).
It runs on a push or PR to `main`, or by manual dispatch.

1. **Build & check.** Uses Node 20, Python 3.12 and a MySQL 8 service. It runs the API
   checks and tests listed above, builds all five product Next.js apps with production
   env files, and packages `release.tgz`. The package excludes `.env`, venvs, logs, media,
   backups and `.pem` files.
2. **Deploy to AWS.** Connects to EC2 over SSH, uploads the release, writes `api/.env`
   from the `API_ENV` secret, configures MySQL, Nginx (from the `.github/deploy/nginx/*`
   templates), PM2 and scheduled jobs, then runs a public smoke test.

Default production domains (overridable through repo variables):

| App | Domain |
|---|---|
| Player web | `cadiplay.online` |
| API | `api.cadiplay.online` |
| Admin | `admin.cadiplay.online` |
| Affiliate | `affiliate.cadiplay.online` |
| Affiliate manager | `manager.affiliate.cadiplay.online` |
| Agent | `agent.cadiplay.online` |

The app directory is `/var/www/cadiplay`. Super Admin is deployed separately; its docs
reference `admin.ultraconic.com`.

---

## 17. Current state & notes (as of 2026-12-24)

- Latest commits (2026-12-23) are "added NEW UI UX". Git history starts 2026-09-03, with
  27 commits.
- Uncommitted changes switch the product API's ASGI server from Daphne to uvicorn +
  websockets (`requirements.txt`, `settings.py`, `api/README.md`). A
  `cadiplay/api/package-lock.json` file is untracked.
- Active frontend work is restricted to **theme5** (Velplay).
- **INR → USDT switch implemented in code (uncommitted, 2026-12-24).** The data
  conversion and the new HUIDU prefixes are still pending; see [currency.md](currency.md)
  §5–§6.
- Known doc drift:
  - The root README still covers `cadiplay/mobile`, PyTorch and the old ports
    (8000/3001).
  - The super_admin README still says the product reads the master DB.
  - GAMES.md still cites 263 games and 7 providers; the seeds now hold ~549 games and
    32 providers.
- A stray temp file is tracked:
  `super_admin/web/src/app/components/DashboardLayout.jsx.tmp.22004.cfb58607cd06`.
- AWS S3, Twilio, WhatsApp and MSG91 are referenced in older docs, but OTP and asset
  hosting aren't wired to them. Media is served by Django at `/media/`.
