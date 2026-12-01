# Live execution (trader/execution.py): how it works, and what live trading would need

Status 2026-11-29: built and tested in **DRY-RUN only**. No real order has been or can be sent.
Live mode needs both of these, and only the owner should set them:
1. `exec.mode: live` in config.yaml
2. `EXEC_LIVE=I_ACCEPT_REAL_ORDERS` in the Pi's `.env`

The audit gates in DECISIONS.md (section 6) also come first.

## Daily flow (systemd, after the 20:30 paper run)

`trader-exec.timer` runs `python -m trader exec run` at 21:00 IST on weekdays, with a Saturday 11:30 catch-up. Each run:

1. **Fills.** Reads order status by tag and applies new fills to the bot's book (partial fills by quantity).
   - Unfilled, partly filled or circuit-blocked orders get a retry for the rest on the next trading day.
   - Each retry has a new tag and is logged.
   - Buys retry for at most 5 trading days; sells retry until sold.
2. **Reconciliation.** Broker holdings and cash vs the book. Any mismatch → **halt**, cancel open orders, Telegram alert.
3. **Plan.** On the month's last trading session (NSE holiday list, refreshed monthly), plus veto exits on any day.
   - The audit engine runs for one session starting from the bot's real holdings. It is the same code as the backtest and the paper book.
   - Orders: CNC LIMIT DAY.
     - Buy limit = previous close + 0.5%, rounded down to the tick.
     - Sell limit = previous close − 0.5%, rounded up.
     - Buy size = min(book value / 10, ₹15,000).
   - Telegram summary: stock, side, quantity, limit, value, reason, plus `/approve <plan>` or `/reject <plan>`.
4. **Place.** Approved orders and priced retries are placed.
   - At most 12 orders per trading day, sells first.
   - Never above ₹15,000 per order.
   - Total buys never above available cash; the rest waits a day.
   - Before placing, the broker's order book is checked for each tag, so a restart never sends an order twice.
   - **In dry-run the simulated broker logs the order instead**, and fills it against the next session's bhavcopy (low ≤ buy limit, high ≥ sell limit).
5. **Compare.** Once a month-end plan is done, its orders are compared with the paper book's trades for the same decision.
   - Written to `data/exec_vs_paper.csv` and table `paper_compare`, with a one-line Telegram summary.
6. **Heartbeat.** Daily Telegram message: mode, halted or not, book, open orders, reconciliation result, Kite login status.

`trader-exec-listen.service` runs `python -m trader exec listen` all the time. It obeys only the owner's chat:
- `/approve <plan>`, `/reject <plan>`
- `/stop`: cancels open orders and blocks new ones
- `/resume`
- `/status`
- `/login`

Every API error is sent to Telegram.

**Kite market data is not used anywhere.** The free Personal plan has none. Prices, signals and limit prices come from our NSE end-of-day pipeline. Kite is used only for orders, the order book, holdings/positions and funds.

## Login (manual, owner only)

1. The bot sends Zerodha's login link when a token is needed: on decision days, for fills and retries, and for reconciliation.
2. You log in on Zerodha's page with 2FA, then paste into Telegram the address Zerodha redirects you to.
3. The bot exchanges the one-time `request_token` for the day's access token. It is valid until about 06:00 the next day and stored in `data/kite_token.json` (owner-only file permissions, never logged).

No passwords, TOTP secrets or scripted logins are used.

**Needed only for live mode or `exec kite-check`** (dry-run needs none): a Kite Connect **Personal** app at developers.kite.trade (owner's sign-up, free). Put its `KITE_API_KEY` and `KITE_API_SECRET` in `.env`.

## Before any live order (checklist)

- **Static IP** (below) registered in the Kite developer console.
- **Tick sizes:** check NSE's current tick sizes by price band. `exec.tick` is a single 0.05 value; Kite rejects off-tick prices.
- **AMO window:** confirm the AMO window and CNC sale-credit rules. Buys are capped at cash available at placement, so a full rebalance may need a second day for buys funded by sales.
- **Holdings fields:** check that holdings `quantity + t1_quantity + day positions` matches the Kite app on the first live days. A mismatch halts trading, which is the safe side.
- **Starting cash:** a dedicated Zerodha account (or `dedicated_account: false`) with exactly the configured capital.
- **Gate:** at least 3 months of paper trading with parity confirmed, then the owner's explicit go-ahead (DECISIONS.md section 6).

## Static IP: what SEBI / NSE / Zerodha require, and the options (nothing set up)

**Rule.** From 1 April 2026, orders placed through the Kite Connect API must come from a static IP registered in the developer console (Profile → IP whitelist).
- One primary IP is required; a secondary is optional.
- The IP may be changed once per calendar week.
- It must be used only by you and/or your immediate family.
- Staying under 10 orders per second avoids the separate exchange approval needed for registered algos. We place at most 12 orders a day.
- Only **order placement** needs it. Reading the order book, positions, holdings and funds works from any IP.

Sources:
- [Zerodha support: static IP](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/static-ip)
- [NSE retail-algo framework overview (Zerodha)](https://zerodha.com/z-connect/general/a-comprehensive-overview-of-nses-circular-on-the-new-retail-algo-trading-framework)
- [Kite forum notes on the NSE circular](https://kite.trade/forum/discussion/15350/notes-on-the-nse-circular-prescribing-operating-procedures-for-api-usage)

Confirm the current date and wording against the NSE/SEBI circular before going live; the rollout date moved at least once.

**Does the Pi's home connection qualify?** Only if the ISP gives the line a **fixed public IP**. Most Indian home broadband (and all mobile data) uses dynamic IPs, often behind carrier-grade NAT, so the address changes and cannot be whitelisted. Check with `curl ifconfig.me` over several days and ask the ISP.

| Option | How | Cost | Notes |
|---|---|---|---|
| 1. Static IP add-on from the home ISP | Ask the ISP (fibre plans often offer one) | Paid monthly add-on (ISP price) | Simplest. Everything stays on the Pi. Only you/family use it, so it qualifies. |
| 2. Small cloud VM with a fixed IP; order calls tunnelled from the Pi (WireGuard) or the exec job moved to the VM | Reserve a static public IP on the VM | Free tiers exist (e.g. Oracle Cloud Always Free; needs sign-up and card verification), otherwise a few hundred ₹/month | The Pi keeps data, signals and reconciliation. Only order HTTPS calls leave via the VM. The VM must be yours alone. |
| 3. Third-party "static IP for algo trading" services | Vendor proxy | Paid | Not recommended: the vendor carries your API traffic and access token. |

**Recommendation:** first ask the home ISP for a static IP (option 1). If that's unavailable or costly, use option 2 with your own VM. Both need the owner's decision and a sign-up, so neither has been set up.
