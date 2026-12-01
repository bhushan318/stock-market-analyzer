# sipwatch: silent tracker for a monthly Nifty 500 index-fund SIP (Pi)

Decided 2026-11-29 (DECISIONS.md, section 0). It tracks; it never trades.

## What it sends to Telegram (same bot as before; `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` in `.env`)

| When | Message |
|---|---|
| Daily 07:30 IST | One-line heartbeat: NAV, TRI date, open alerts |
| Saturday 09:00 | Weekly summary (format below) |
| Only when needed | Alerts for data, disk, missed jobs, SIP instalments, fund problems, the tax-harvest window, rebalancing |
| From 1 March | Harvest plan for your approval |
| First run in April | Yearly review |

**Weekly summary contains:**
- Invested, value, gain, XIRR.
- Tracking difference vs Nifty 500 TRI (YTD and since start).
- Current fall from peak, with historical context.
- Long-term gains realised this FY and how much of the ₹1.25 lakh limit is left.
- Next instalment, open alerts, and "No action needed" when that is true.

**Never:** a sell, exit, pause or "reduce" message because of market levels, falls, moving averages or forecasts. Q11 tested exit and pause rules on a Nifty 500 SIP and both failed.
- No alert rule takes market levels as input.
- `alerts.guard` blocks such wording in every message. The only exception is the March plan, which is a redeem-and-rebuy for approval.
- A test runs crashes of 0% to −90% through every job and checks the wording.

## Alert rules (`alerts.py`)

| Rule | Fires when |
|---|---|
| Data | NAV or TRI more than 2 business days old; AMFI/niftyindices fetch failed after retries; fund facts older than 40 days |
| Disk (every 15 min) | Path missing; read-only, including ext4 `emergency_ro` as on 28 Nov; less than 10% free; kernel I/O errors in the last 24 h. Repeats every 6 h while it lasts |
| Jobs | Daily job missing for more than 26 h (checked by the disk timer); weekly missing for more than 8 days; any crash |
| SIP | An expected instalment not recorded within 5 days. The window is date −3 to +5, so holiday shifts are fine |
| Fund | TER increase or exit-load change between fact snapshots; scheme missing from the AMFI file or renamed (possible merger); 12-month tracking difference or tracking error worse than the runner-up's by more than 0.3 points |
| Tax harvest | From 1 March, once units older than 12 months exist |
| Rebalance | Only with 2+ target weights in config; drift of more than 5 points; proposes redirecting new SIP money |

## Setup on the Pi

1. Choose the fund(s) (FUND_SELECTION.md). One fund: `config.yaml → sip`: `fund`, `runner_up`. Several funds (current setup,
   DECISIONS.md 0l): `sip.funds` = list of `{code, name, index, runner_up, weight}`; each fund is tracked against its own
   index and runner-up, and the weights are the rebalancing targets (new money only). Plus `instalment {day, amount, start}`.
   Coin (demat) holdings: add transactions with the CSV import (one row per fund per instalment, with `code`).
2. One-off history:
   ```
   .venv/bin/python -m sipwatch backfill 3
   ```
   This fetches NAV per fund house (about 60 MB) and the Nifty 500 TRI since 2005.
3. Add transactions:
   - CSV in `~/.sipwatch/private/` with columns `date,amount,units,nav[,code,type]`:
     ```
     .venv/bin/python -m sipwatch import-csv ~/.sipwatch/private/sip_transactions.csv
     ```
   - Or a CAS PDF (needs `.venv/bin/pip install -r requirements-sip.txt`; the password is prompted for and never stored):
     ```
     .venv/bin/python -m sipwatch import-cas ~/.sipwatch/private/cas.pdf
     ```
4. Timers:
   ```
   cp deploy/sipwatch-*.service deploy/sipwatch-*.timer ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable --now sipwatch-daily.timer sipwatch-weekly.timer sipwatch-disk.timer
   ```
   Timers are `Persistent`, so a missed run happens after a reboot. Linger is on, so they run without a login.
5. Check:
   ```
   .venv/bin/python -m sipwatch status
   .venv/bin/python -m sipwatch daily --print
   .venv/bin/python -m sipwatch weekly --print
   ```

## Privacy

- **Location:** transactions and statements live in `~/.sipwatch/` on the Pi's boot drive. That is outside the repo and off the USB disk, so the tracker keeps working if the USB disk drops out. The DB is chmod 600.
- **Git:** `.gitignore` also blocks `private/`, `*cas*.pdf`, `sip_transactions*.csv` and `*statement*.pdf`.
- **Data sent out:** nothing leaves the Pi except summary numbers to your own Telegram chat. No LLM, no third party.
- **Logs:** journald. The Pi's journal is in memory and rotated automatically.

## Fund facts (`fund_facts.yaml`)

- **Contents:** TER and exit load per scheme. Every snapshot carries its source and date; numbers without a source never go in.
- **Refresh:** monthly. The tracker compares the newest snapshot with the last one it saw and alerts on increases or changes.
- **Why manual:** AMFI's TER page is rendered by JavaScript, so there is no stable file to fetch.
