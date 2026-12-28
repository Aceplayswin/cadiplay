# USDT as a Payment Method in the USA — Research Notes

> Researched 2026-12-24 for the Cadiplay platform. **This is not legal advice.** Most
> sources are secondary: vendor blogs, crypto news and gambling-affiliate sites. Check
> anything you rely on against the GENIUS Act text (Public Law 119-27), Treasury, OCC and
> FinCEN rulemaking, state regulators, and a US lawyer.

---

## 1. TL;DR

| Question | Short answer |
|---|---|
| Is USDT legal to hold and use in the US? | **Yes.** Holding, sending and receiving USDT is not illegal for US persons. |
| Is USDT a "permitted" US stablecoin? | **No, not yet.** Under the GENIUS Act, USDT counts as a *foreign payment stablecoin* issued by Tether outside the US, which isn't a permitted issuer. Its compliance status is unresolved. |
| Key dates | The GENIUS Act framework takes effect by **18 Jan 2027**. Restrictions on US platforms *offering or selling* non-permitted stablecoins are expected from **18 Jul 2028**. A Treasury reciprocity determination for Tether had **not** been issued as of Aug 2026. |
| Tether's US-compliant coin | **USAT**, launched 27 Jan 2026 and issued by Anchorage Digital Bank, N.A. (OCC-supervised). It is a separate token from USDT. |
| Does a merchant need a license to *accept* USDT? | **Generally no**, when it is paid for its own goods or services (FinCEN 2019 CVC guidance). A license becomes an issue when you **move money for others**, for example by paying out to third parties or holding customer balances. |
| Is it OK for online **gambling** with US players? | **This is the real blocker.** No US state licenses a crypto casino, and state-licensed online casinos don't take crypto. Accepting US players offshore carries state enforcement risk (see §4). |
| Safest stablecoin choice for US business | Many US providers treat **USDC or PYUSD as the compliant defaults**, and USDT as something to accept and **convert at settlement**. |

---

## 2. Regulatory landscape

### 2.1 GENIUS Act (federal stablecoin law)
- It sets out who may **issue or offer** payment stablecoins in the US: permitted issuers
  under federal or state supervision, and foreign issuers only through a comparable regime
  or a Treasury **reciprocity** determination.
- **USDT** is treated as a *foreign payment stablecoin*. Tether says USDT is "progressing
  towards" compliance. A lawful-order test would let US exchanges keep offering USDT only
  if Tether can and will comply with US lawful orders such as freezes and seizures.
- **Phase-in:** the framework takes effect by 18 Jan 2027. Platform restrictions on
  non-permitted stablecoins are expected from 18 Jul 2028. Reports say Treasury missed
  some rulemaking deadlines, so the dates may move.
- **USAT** (Jan 2026) is Tether's US-regulated product, issued by Anchorage Digital Bank.
  Sources disagree on whether its formal approval status is established.

### 2.2 FinCEN / money transmission
- **Merchant accepting USDT for its own sales**: usually a *user* of virtual currency, not
  a money transmitter.
- **Taking funds from one party and passing them to another** (marketplaces, payouts, a
  wallet that holds customer money): this can trigger **FinCEN MSB registration** and
  **state money-transmitter licenses** (MTLs) state by state. BSA/AML rules then apply:
  KYC, transaction monitoring, SAR filing and record-keeping.
- The common approach is to **use a licensed provider** (a FinCEN-registered MSB or
  licensed money transmitter) to receive, convert and pay out, so the business itself
  stays out of the licensing perimeter.

### 2.3 Sanctions (OFAC) & freezes
- Tether **freezes addresses** at the contract level and aligns with OFAC's SDN list. It
  has also frozen wallets *before* an OFAC listing.
- 2026 examples:
  - about $344M frozen on 2 **Tron** addresses at US law-enforcement request (April);
  - about $131M across 4 Tron addresses tied to Iran (July);
  - about $550M linked to Iran over the year.
- Tether reports **over $3.7B** frozen in 2026 in total.
- **Merchant risk:** funds received from, or held at, a flagged address can become
  immovable. **Screen counterparty addresses** with a blockchain-analytics provider such
  as Chainalysis, TRM or Elliptic before crediting a deposit or sending a payout. Recovery
  of frozen funds is possible but not guaranteed.
- Travel Rule and FATF obligations for VASPs weren't covered in this research and are
  still an open item.

### 2.4 Tax
- The IRS treats crypto as **property**. Receiving USDT as payment is income at its fair
  market value, which is about $1 for USDT. Disposals can create small gains or losses.
  Keep per-transaction records (not researched in depth).

---

## 3. Accepting USDT: integration options

| Option | How it works | Pros | Cons |
|---|---|---|---|
| **A. Manual wallet address** (what Cadiplay does today) | Admin adds a `crypto` payment method (`wallet_address`, `crypto_network`, QR). The player sends USDT and submits the tx hash as the UTR. Staff confirm by hand | No vendor, no fees | Manual checks, no address screening, wrong-network or amount errors, hard to scale, no automatic matching |
| **B. Crypto payment gateway** | A per-invoice deposit address, a webhook when the payment is confirmed, optional auto-conversion to USD/fiat | Automatic crediting, address-per-player, often includes screening | Fees of about 0.5–2%, merchant KYC, **many gateways refuse gambling or US gambling** |
| **C. Licensed stablecoin infrastructure** (US MSB/MTL) | Business-grade on- and off-ramps, payouts, conversion of USDT to USD/USDC | Keeps you out of the licensing perimeter, bank settlement | Onboarding, stricter acceptable-use rules, gambling is usually restricted |
| **D. Self-hosted node / indexer** | Watch your own addresses on Tron and Ethereum (e.g. a TronGrid or Ethereum RPC provider) and credit on N confirmations | Full control, lowest cost | You own the security, key management, screening and possibly licensing yourself |

**Providers mentioned in 2026 sources** (check current pricing and whether gambling is
allowed before choosing):
- **NOWPayments**: 0.5% base (+0.5% for auto-conversion) by one account, 0.3–1.5% on its
  own pages. Supports USDT and USDC on Ethereum, Tron, BSC and Polygon.
- **BitPay**: about 1–2% + $0.25 per invoice, cheaper at higher volume.
- **CoinPayments**: from about 0.5% (coins) and 1% (tokens).
- **Coinbase Business**: USDC and USDT acceptance, payouts and bank withdrawal for US and
  Singapore businesses.
- US-licensed infrastructure: **Bridge (Stripe), BVNK, Conduit**, described as
  FinCEN-registered MSBs or US money transmitters.

**Networks** (the ones the Cadiplay withdraw UI offers):

| Network | Typical use | Notes |
|---|---|---|
| **TRC20 (Tron)** | The most common route for USDT payments. Cheap and fast | Most of the 2026 freezes were on Tron, so screening matters most here |
| **ERC20 (Ethereum)** | The most widely supported | Higher gas fees, which vary with network load |
| **BEP20 (BNB Chain)** | Cheap | Exchange support varies, and a wrong-network deposit is a common way to lose funds |

Network fees change all the time, so check them live. Always show the network clearly and
reject deposits sent on a network you don't support.

---

## 4. Gambling-specific reality (the critical part for Cadiplay)

- **No US state licenses crypto casinos.** State-licensed online casinos (around 7–8
  states: NJ, PA, MI, WV, CT, DE, RI, and ME authorised) **do not accept crypto** for
  deposits or withdrawals.
- Crypto casinos that serve US players are **offshore and unlicensed in the US**. Most
  enforcement targets operators. In **April 2026, Michigan issued cease-and-desist orders
  to 45 offshore operators**. Some states, Washington most clearly, also make *player*
  participation an offence.
- **Sweepstakes casinos** are being banned state by state: California AB 831 from 1 Jan
  2026, plus NY, NJ, MT, CT, IN, ME and WA. Some lists add TN, LA, and OK (from 1 Nov
  2026). The lists differ, so verify each state.
- Federal laws relevant to operators include the **Wire Act** and **UIGEA** (payment
  processing for unlawful internet gambling). These were not researched in depth here and
  need a lawyer's view.
- Most mainstream crypto gateways and US-licensed stablecoin providers **prohibit
  gambling**, or allow it only with a license.

**Implication:** USDT payments by themselves are workable in the US. Real-money online
casino play for US players is not, unless it is licensed state by state, and those
licensed markets don't allow crypto. Treat the US as a **geo-blocked market** unless a
licensing strategy is in place.

---

## 5. Recommendations for Cadiplay

Cadiplay today:
- runs in **INR** only, with no FX (see [game.md](game.md) §7);
- accepts deposits and withdrawals **by hand, with staff approval**;
- already offers **USDT withdrawals** (TRC20, ERC20 and BEP20 on theme5);
- already lets staff add **crypto deposit methods**.

1. **Don't target US players** for real-money casino play without legal clearance. Keep
   US traffic geo-blocked using `core/geo.py` and blocked IP rules, and record that
   decision.
2. If USDT is offered **in markets where it is allowed**:
   - **Add address screening** (Chainalysis, TRM or Elliptic API) before confirming a
     crypto deposit or paying a crypto withdrawal.
   - **Store the tx hash and network** on the transaction and check them on-chain instead
     of trusting a screenshot. `reference_number` already holds a UTR or tx hash, and it
     must be unique.
   - **Decide on the currency model.** The wallet is INR, so a USDT deposit needs an
     **FX rate at confirmation** (USDT→INR), recorded on the transaction. Today the code
     has no FX, and an admin crediting a USDT deposit would have to convert it by hand.
   - **Consider a gateway that allows gambling** for automatic crediting, using an
     address per player and a webhook, in place of manual confirmation.
   - **Plan for the 2027–2028 GENIUS Act milestones**: support **USDC** (and possibly
     **USAT**) alongside USDT.
3. **Keep proper records**: per-transaction USD/INR value, network, tx hash and
   counterparty address, for AML and tax.

---

## 6. Open questions to verify

- Final GENIUS Act rules from Treasury, OCC and FinCEN, and whether a reciprocity
  determination for Tether was issued after Aug 2026.
- How the Travel Rule applies if Cadiplay ever counts as a VASP.
- Which specific gateways currently accept **iGaming** merchants, and in which
  jurisdictions.
- Wire Act and UIGEA exposure for an offshore operator with any US touchpoints.
- Current Tron, Ethereum and BNB network fees and confirmation counts to require.

---

## Sources

- [GENIUS Act and USDT: rules for foreign stablecoin issuers — BlindPay](https://blindpay.com/resources/more/genius-act-usdt-foreign-stablecoin-issuers)
- [GENIUS Act USDT: what it means for foreign stablecoins — Lumx](https://lumx.io/blog-posts/genius-act-usdt-foreign-stablecoins)
- [Is USDT Illegal? Legal status in the US, EU and beyond](https://stablecoin.nyc/posts/is-usdt-illegal-legal-status-us-eu)
- [Is USDT GENIUS Act compliant? — Guardian](https://guardian.security/blog/is-usdt-genius-act-compliant-foreign-stablecoin-rule/)
- [GENIUS Act: what it means for stablecoins and businesses — CryptumPay](https://www.cryptumpay.com/blog-posts/genius-act-stablecoin-payments-business)
- [The GENIUS Act missed its statutory deadline — Meta Force Space](https://meta-force.space/r/the-genius-act-missed-its-statutory-deadline-and-regulators-are)
- [Stablecoins after the GENIUS Act, Part 2: USAT and Tether's US strategy — Bitcoin.com](https://news.bitcoin.com/regulation-and-legal/stablecoins-after-the-genius-act-part-2-bo-hines-usat-and-tethers-us-strategy/)
- [US crypto regulation in 2026 — abitgreedy](https://www.abitgreedy.com/us-crypto-regulation)
- [Do merchants need a license to accept stablecoins? — BlindPay](https://blindpay.com/resources/more/do-merchants-need-a-license-to-accept-stablecoins)
- [Do merchants need a license to accept stablecoin payments? — Lumx](https://lumx.io/blog-posts/do-merchants-need-a-license-to-accept-stablecoin-payments)
- [Best stablecoin payment platforms for fintech in 2026 — BlindPay](https://blindpay.com/resources/more/best-stablecoin-payment-platform-fintech-2026)
- [GENIUS Act 2026: US stablecoin rules — 0xProcessing](https://0xprocessing.com/blog/genius-act-stablecoin-regulation/)
- [Stablecoin payouts in the US — PaymentScan](https://paymentscan.xyz/blog/best-stablecoin-payout-providers-us)
- [Best providers for stablecoin payments in 2026 — NOWPayments](https://nowpayments.io/blog/stablecoin-payment-gateway)
- [Crypto payment gateways compared — DEV Community](https://dev.to/jimquote/crypto-payment-gateways-compared-3oee)
- [Crypto payment gateways compared: a risk-first guide (2026) — DEV Community](https://dev.to/justqueue/crypto-payment-gateways-compared-a-risk-first-guide-for-merchants-2026-227f)
- [Best crypto payments APIs for developers in 2026 — Chainstack](https://chainstack.com/best-crypto-payments-apis-for-developers-in-2026/)
- [Best crypto payment gateway providers for 2026 — TechRepublic](https://www.techrepublic.com/fr/article/best-crypto-payment-gateways/)
- [Tether froze $3.7 billion in illicit assets in 2026 — FinanceFeeds](https://financefeeds.com/tether-froze-3-7-billion-in-illicit-assets-in-2026/)
- [Tether freezes $344M USDT — Decrypt](https://decrypt.co/365278/tether-freezes-344-million-usdt-stablecoins-flagged-illicit-activity)
- [Tether freezes $344M USDT — Cointelegraph](https://cointelegraph.com/news/tether-freezes-344m-usdt-stablecoins)
- [Tether freezes $550M in Iran-linked USDT — ForkLog](https://forklog.com/en/news/tether-freezes-550-million-in-iran-linked-usdt-over-the-year)
- [Tether freezes all OFAC-sanctioned wallets — The Block](https://www.theblock.co/amp/post/266872/tether-freezes-all-ofac-sanctioned-wallets-in-proactive-security-measure)
- [Tether's new sanctions froze 161 wallets, only eleven hold USDT — The Block](https://www.theblock.co/amp/post/266894/tethers-new-sanctions-froze-161-wallets-only-eleven-hold-usdt)
- [Is crypto gambling legal in the US? State laws (2026) — CryptoVantage](https://www.cryptovantage.com/news/is-crypto-gambling-legal-us/)
- [US crypto gambling legality map 2026 — Bitcoinchaser](https://bitcoinchaser.com/us-crypto-gambling-legality-map-2026/)
- [US crypto casinos 2026: state law — ProvenlyFair](https://provenlyfair.com/us-crypto-casinos/#new-york)
- [Blockchain vs regulated online casinos: 2026 US guide — GamblingSite](https://www.gamblingsite.com/blog/blockchain-vs-regulated-online-casinos/)
- [Best Bitcoin casinos for US players — Wizard of Odds](https://wizardofodds.com/banking/bitcoin/usa/)
