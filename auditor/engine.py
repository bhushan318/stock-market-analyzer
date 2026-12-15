"""Daily portfolio engine + Indian capital-gains tax, for the audit (pure: arrays in, results out).

Order of events on session i:
  1. first session of a new financial year (Apr-Mar): last FY's tax is due; if cash is short,
     the smallest positions are sold at this open (reason "tax") before paying.
  2. pending SELLS fill at the open (retry next day if no open or locked at the lower circuit)
  3. pending BUYS fill at the open (retry next day if no open or locked at the upper circuit,
     until the next decision); whole shares at the RAW price; budget = min(prev equity / slots,
     cash / remaining buys)
  4. dividends on ex-date credited to cash; idle cash earns cash_rate (calendar-day accrual)
  5. mark to market at the close
  6. at the close: daily exits (stop, veto event) -> sell orders for i + 1 + delay
  7. on a decision day: plan(i, held) returns (sells, ranked buy candidates) -> orders
Round-2 options (all off by default, so round-1 runs are unchanged):
  a["trim_cap"]  at a decision, a position above this share of equity is partly sold back to equity/slots
                 (whole raw shares; cost basis and buy STT pro rata; reason "trim"); freed cash waits as cash
  a["atr_mult"]  with D["ATR"]: fixed stop at entry price - mult x ATR(signal day), checked at the close
  D["EXIT_X"]    extra boolean exit array (e.g. weekly close below the 100-day average), reason "trend"
Round-3 options:
  D["SLIP_MULT"] (T x N) slippage multiplier read on the signal day (i - 1) when a position is bought; the
                 position keeps that slippage for its sale and the end-of-test liquidation
  a["entry"]     buy timing (round 3, Q12): "open" (default: day-1 open, retried while blocked) | "dip" (open of the
                 first window day with D["DIP"] true, else day-5 open) | "limit" (limit a["limit_pct"] below the
                 decision close, filled at min(open, limit) when D["L"] reaches it, else day-5 close) | "split"
                 (half "open", half "limit"; one position). Window = 5 sessions from the day after the decision.
  a["trail_pct"] trailing stop: sell when the close is this far below the highest close since buying (round 3, Q15)
  init           start from a given book instead of cash (trader/execution.py plans the live account's orders with
                 a one-session run of this engine)
  emit_pending   also run the close-of-day exits and the decision on the LAST session and return the
                 resulting orders as r["pending_sells"] {j: reason} / r["pending_buys"] [j, ...] (live paper)
Charges: costs.buy_charges / sell_charges (STT, stamp, exchange, SEBI, GST, DP).
Tax (per FY): gain = net sale value - cost, where STT is NOT deductible (Income Tax Act s.48);
held > 365 days -> long-term. Set-off: ST loss against ST then LT gains; LT loss only against LT;
unused losses carried forward `carry_years` years (ST carry vs ST/LT, LT carry vs LT only).
LT gains above `ltcg_exempt` per FY taxed at ltcg; ST at stcg; dividends at `dividend`; times (1+cess).
"""

import math
from dataclasses import dataclass, field

import numpy as np

from .costs import buy_charges, sell_charges


def costs_dict(a):
    k = a.get("cost_mult", 1.0)  # robustness: all charges x k (slippage is separate)
    return {"brokerage": a["brokerage"] * k, "stt": 0.001 * k, "exchange_txn": 0.0000297 * k, "sebi": 0.000001 * k,
            "gst": 0.18, "stamp_duty_buy": 0.00015 * k, "dp_charge_per_sell": a["dp_charge"] * k, "slippage": a["slippage"]}


def fy_of(ts):
    return ts.year if ts.month >= 4 else ts.year - 1


@dataclass
class TaxBook:
    stcg: float
    ltcg: float
    exempt: float
    carry_years: int
    div_rate: float
    cess: float = 0.0
    st: float = 0.0
    lt: float = 0.0
    div: float = 0.0
    carry: list = field(default_factory=list)  # [fy, kind 'st'|'lt', amount > 0]
    paid: list = field(default_factory=list)   # (fy, tax)

    def settle(self, fy, final=False):
        """Close financial year fy -> tax due (also used for an end-of-test liquidation)."""
        st, lt = self.st, self.lt
        if st < 0 and lt > 0:  # current-year ST loss against LT gains
            use = min(-st, lt)
            st, lt = st + use, lt - use
        if lt < 0:
            self.carry.append([fy, "lt", -lt])
            lt = 0.0
        if st < 0:
            self.carry.append([fy, "st", -st])
            st = 0.0
        self.carry = [c for c in self.carry if fy - c[0] <= self.carry_years]
        for c in sorted(self.carry, key=lambda c: c[0]):  # oldest losses first
            if c[0] == fy and c[2] > 0 and (st == 0 and lt == 0):
                continue
            if c[1] == "st":
                u = min(c[2], st)
                st, c[2] = st - u, c[2] - u
                u = min(c[2], lt)
                lt, c[2] = lt - u, c[2] - u
            else:
                u = min(c[2], lt)
                lt, c[2] = lt - u, c[2] - u
        self.carry = [c for c in self.carry if c[2] > 1e-9]
        tax = (self.stcg * st + self.ltcg * max(0.0, lt - self.exempt) + self.div_rate * self.div) * (1 + self.cess)
        self.paid.append((fy, tax))
        self.st = self.lt = self.div = 0.0
        return tax

    def snapshot(self):
        return (self.st, self.lt, self.div, [list(c) for c in self.carry])

    def restore(self, s):
        self.st, self.lt, self.div, self.carry = s[0], s[1], s[2], [list(c) for c in s[3]]


def invvol_mult(vol_row, staying, buys, j, cap=2.0):
    """Inverse-volatility multiplier for buy j: (1/sigma_j) / mean(1/sigma) over staying + buys, capped; NaN sigma -> 1."""
    inv = np.array([1.0 / vol_row[k] if vol_row[k] > 0 else np.nan for k in list(staying) + list(buys)])
    mu = np.nanmean(inv) if np.isfinite(inv).any() else np.nan
    v = vol_row[j]
    if not (v > 0) or not (mu > 0):
        return 1.0
    return float(min((1.0 / v) / mu, cap))


def run(D, i0, i1, plan, decide_days, a, tax_on=True, stop_pct=None, no_loss_exit=False, log_trades=True, track=False,
        emit_pending=False, init=None):
    """D: dict of numpy arrays O, C, M, DIV, LOCK_UP, LOCK_DN, EXIT_VETO (T x N) and cal.
    plan(i, held: dict j -> position) -> (set of j to sell, list of j to buy in order, best first).
    no_loss_exit (portfolio C): plan's rank-based sells and the stop are skipped unless the sale is
    at a net profit; veto sells always happen."""
    O, C, M, cal = D["O"], D["C"], D["M"], D["cal"]
    costs = costs_dict(a)
    slip, n, delay = a["slippage"], a["slots"], a.get("delay_days", 0)
    t = a["tax"]
    tb = TaxBook(t["stcg"], t["ltcg"], t["ltcg_exempt"], t["carry_years"], t["dividend"], t.get("cess", 0.0))
    cash, pos = float(a["capital"]), {}
    if init is not None:   # live execution: start from the real book ({"cash": .., "pos": {j: position dict}})
        cash, pos = float(init["cash"]), {j: dict(p) for j, p in init["pos"].items()}
    eq, cash_share, trades, log, tracks, maxw = [], [], [], [], [], []
    sell_q, buy_q, trim_q = {}, [], {}   # j -> (due index, reason); [(due, j, info)]; j -> (due, fraction)
    trim_cap, atr_mult, trail = a.get("trim_cap"), a.get("atr_mult"), a.get("trail_pct")
    ATR, EXIT_X, SLIPM = D.get("ATR"), D.get("EXIT_X"), D.get("SLIP_MULT")
    n_trims = 0
    decisions = []   # (decision index, rank sells, buy orders best first, held before the decision)
    fills = []       # (decision index, j, fill index, adjusted fill price, fraction of a slot, order kind, day-5 fallback)
    entry, limit_pct = a.get("entry", "open"), a.get("limit_pct", 0.015)
    tot_ch = tot_tax = tot_div = 0.0
    decide = set(decide_days)
    next_dec = {d: min([x for x in decide_days if x > d], default=i1) for d in decide_days}
    buy_until = i1
    rate_day = (1 + a["cash_rate"]) ** (1 / 365.25) - 1

    def net_sale(j, px_open):
        p = pos[j]
        v = p["sh"] * px_open * (1 - p["slip"])
        return v - sell_charges(v, costs)

    def do_sell(i, j, reason):
        nonlocal cash, tot_ch
        p = pos.pop(j)
        px = O[i, j] * (1 - p["slip"])
        v = p["sh"] * px
        ch = sell_charges(v, costs)
        stt = v * costs["stt"]
        cash += v - ch
        tot_ch += ch
        gain_tax = (v - (ch - stt)) - (p["cost"] - p["buy_stt"])
        held_days = (cal[i] - cal[p["bi"]]).days
        if held_days > 365:
            tb.lt += gain_tax
        else:
            tb.st += gain_tax
        if log_trades:
            trades.append({"j": j, "entry_i": p["bi"], "exit_i": i, "entry_px_raw": p["px_raw"], "exit_px_raw": px / M[i, j],
                           "shares_raw": p["sh_raw"], "cost": p["cost"], "proceeds": v - ch, "charges": p["ch"] + ch,
                           "pnl": v - ch - p["cost"], "ret": (v - ch) / p["cost"] - 1, "days": held_days,
                           "term": "LT" if held_days > 365 else "ST", "reason": reason, "fy": fy_of(cal[i])})

    def do_trim(i, j, frac):
        nonlocal cash, tot_ch, n_trims
        p = pos[j]
        q_raw = math.floor(p["sh"] * M[i, j] * frac + 1e-9)
        if q_raw < 1 or q_raw >= p["sh"] * M[i, j] - 1e-9:
            return
        q = q_raw / M[i, j]
        part = q / p["sh"]
        px = O[i, j] * (1 - p["slip"])
        v = q * px
        ch = sell_charges(v, costs)
        stt = v * costs["stt"]
        cost_part, stt_part, ch_part = p["cost"] * part, p["buy_stt"] * part, p["ch"] * part
        cash += v - ch
        tot_ch += ch
        g = (v - (ch - stt)) - (cost_part - stt_part)
        held_days = (cal[i] - cal[p["bi"]]).days
        if held_days > 365:
            tb.lt += g
        else:
            tb.st += g
        p["sh"] -= q
        p["sh_raw"] = p["sh_raw"] - q_raw
        p["cost"] -= cost_part
        p["buy_stt"] -= stt_part
        p["ch"] -= ch_part
        n_trims += 1
        if log_trades:
            trades.append({"j": j, "entry_i": p["bi"], "exit_i": i, "entry_px_raw": p["px_raw"], "exit_px_raw": px / M[i, j],
                           "shares_raw": q_raw, "cost": cost_part, "proceeds": v - ch, "charges": ch_part + ch,
                           "pnl": v - ch - cost_part, "ret": (v - ch) / cost_part - 1, "days": held_days,
                           "term": "LT" if held_days > 365 else "ST", "reason": "trim", "fy": fy_of(cal[i])})

    for i in range(i0, i1):
        # 1. tax for the year just closed
        if tax_on and i > i0 and fy_of(cal[i]) != fy_of(cal[i - 1]):
            due = tb.settle(fy_of(cal[i - 1]))
            if due > cash:
                for j in sorted(pos, key=lambda j: pos[j]["sh"] * C[i - 1, j]):
                    if cash >= due:
                        break
                    if not np.isnan(O[i, j]):
                        do_sell(i, j, "tax")
                        sell_q.pop(j, None)
            cash -= due
            tot_tax += due
        # 2. sells
        for j in sorted(sell_q):
            due_i, reason = sell_q[j]
            if i < due_i or j not in pos:
                if j not in pos:
                    sell_q.pop(j)
                continue
            if np.isnan(O[i, j]) or D["LOCK_DN"][i, j]:
                log.append((i, j, "sell_retry", "no open" if np.isnan(O[i, j]) else "lower circuit"))
                continue
            do_sell(i, j, reason)
            sell_q.pop(j)
        for j in sorted(trim_q):
            due_i, frac = trim_q[j]
            if i < due_i:
                continue
            if j not in pos or j in sell_q:
                trim_q.pop(j)
                continue
            if np.isnan(O[i, j]) or D["LOCK_DN"][i, j]:
                continue
            do_trim(i, j, frac)
            trim_q.pop(j)
        # 3. buys (order = (due, j, info); info["kind"]: open | dip | limit, see a["entry"])
        prev_eq = eq[-1] if eq else cash
        live = [x for x in buy_q if x[0] <= i]
        keep = []
        for k, (d_, j, info) in enumerate(live):
            left = len(live) - k
            add, frac, kind = info.get("add", False), info.get("frac", 1.0), info.get("kind", "open")
            last = info.get("last", i)
            if (j in pos and not add) or (j not in pos and len(pos) >= n):
                continue
            if np.isnan(O[i, j]) or D["LOCK_UP"][i, j]:
                log.append((i, j, "buy_retry", "no open" if np.isnan(O[i, j]) else "upper circuit"))
                keep.append((i + 1, j, info if i < last else {**info, "kind": "open"}))
                continue
            slip_j = slip * (SLIPM[i - 1, j] if SLIPM is not None else 1.0)
            if kind == "dip" and i < last and not D["DIP"][i]:
                keep.append((i + 1, j, info))
                continue
            fallback = kind == "dip" and i >= last and not D["DIP"][i]
            if kind == "limit":
                lim = info["limit"]
                if D["L"][i, j] <= lim:
                    px = min(O[i, j], lim)          # limit fill: no slippage
                elif i >= last:
                    px = C[i, j] * (1 + slip_j)     # not filled in the window: buy at day-5 close
                    fallback = True
                else:
                    keep.append((i + 1, j, info))
                    continue
            else:
                px = O[i, j] * (1 + slip_j)
            px_raw = px / M[i, j]
            if "m" in info:   # inverse-volatility sizing (DECISIONS 0c): slot x m, cash shared in proportion to m
                m_left = sum(x[2].get("m", 1.0) for x in live[k:])
                budget = min(prev_eq / n * frac * info["m"], cash * info["m"] / m_left)
            else:
                budget = min(prev_eq / n * frac, cash / left)
            sh_raw = math.floor(budget / (px_raw * 1.0013))
            while sh_raw > 0 and sh_raw * px_raw + buy_charges(sh_raw * px_raw, costs) > cash:
                sh_raw -= 1
            if sh_raw < 1:
                log.append((i, j, "buy_skip", "budget below one share"))
                continue
            val = sh_raw * px_raw
            ch = buy_charges(val, costs)
            cash -= val + ch
            tot_ch += ch
            fills.append((info.get("dec", i - 1), j, i, px, frac, kind, fallback))
            if j in pos:   # second half of a split order: one position, weighted price, first buy date kept
                p = pos[j]
                sh_new = sh_raw / M[i, j]
                p["px"] = (p["px"] * p["sh"] + px * sh_new) / (p["sh"] + sh_new)
                p["px_raw"] = (p["px_raw"] * p["sh_raw"] + px_raw * sh_raw) / (p["sh_raw"] + sh_raw)
                p["sh"] += sh_new
                p["sh_raw"] += sh_raw
                p["cost"] += val + ch
                p["ch"] += ch
                p["buy_stt"] += val * costs["stt"]
                continue
            pos[j] = {"sh": sh_raw / M[i, j], "sh_raw": sh_raw, "px": px, "px_raw": px_raw, "cost": val + ch,
                      "ch": ch, "buy_stt": val * costs["stt"], "bi": i, "slip": slip_j, "hi": px}
            if atr_mult and ATR is not None:
                atr = ATR[i - 1, j]
                pos[j]["stop_lvl"] = px - atr_mult * atr if atr == atr else -np.inf
        buy_q = [x for x in buy_q if x[0] > i] + [x for x in keep if x[0] < buy_until]
        # 4. dividends, cash yield
        for j, p in pos.items():
            dv = D["DIV"][i, j]
            if dv > 0:
                cash += p["sh"] * dv
                tb.div += p["sh"] * dv
                tot_div += p["sh"] * dv
        if i > i0 and cash > 0:
            cash *= (1 + rate_day) ** (cal[i] - cal[i - 1]).days
        # 5. mark
        mv = sum(p["sh"] * C[i, j] for j, p in pos.items() if not np.isnan(C[i, j]))
        if trail:
            for j, p in pos.items():
                if not np.isnan(C[i, j]) and C[i, j] > p.get("hi", 0.0):
                    p["hi"] = C[i, j]
        eq.append(cash + mv)
        if pos and cash + mv > 0:
            wmax = max(p["sh"] * C[i, j] for j, p in pos.items() if not np.isnan(C[i, j])) if mv > 0 else 0.0
            maxw.append(wmax / (cash + mv))
        cash_share.append(cash / (cash + mv) if cash + mv > 0 else 1.0)
        if track:
            for j, p in pos.items():
                if not np.isnan(C[i, j]):
                    tracks.append((i, j, p["bi"], (p["sh"] * C[i, j] * (1 - p["slip"])) / p["cost"] - 1))
        if i + 1 >= i1 and not emit_pending:
            continue
        due = i + 1 + delay
        # 6. daily exits
        for j, p in pos.items():
            if j in sell_q:
                continue
            c = C[i, j]
            if D["EXIT_VETO"][i, j]:
                sell_q[j] = (due, "veto")
            elif trail and not np.isnan(c) and c <= p.get("hi", np.inf) * (1 - trail):
                sell_q[j] = (due, "trail")
            elif stop_pct and not no_loss_exit and not np.isnan(c) and c <= p["px"] * (1 - stop_pct):
                sell_q[j] = (due, "stop")
            elif "stop_lvl" in p and not np.isnan(c) and c <= p["stop_lvl"]:
                sell_q[j] = (due, "atr_stop")
            elif EXIT_X is not None and EXIT_X[i, j]:
                sell_q[j] = (due, "trend")
        # 7. decision
        if i in decide:
            buy_until = next_dec[i] + 1 + delay
            buy_q = []
            sells, cands = plan(i, pos)
            d_sells, d_buys = [], []
            for j in sells:
                if j not in pos or j in sell_q:
                    continue
                if no_loss_exit:
                    c = C[i, j]
                    if np.isnan(c) or net_sale(j, c) <= pos[j]["cost"]:
                        continue
                sell_q[j] = (due, "rank")
                d_sells.append(j)
            staying = [j for j in pos if j not in sell_q]
            if trim_cap:
                eqv = eq[-1]
                for j in staying:
                    w = pos[j]["sh"] * C[i, j] / eqv if eqv > 0 and not np.isnan(C[i, j]) else 0.0
                    if w > trim_cap:
                        trim_q[j] = (due, 1 - (eqv / n) / (pos[j]["sh"] * C[i, j]))
            free = n - len(staying)
            for j in cands:
                if free <= 0:
                    break
                if j in pos:
                    continue
                if entry == "open":
                    buy_q.append((due, j, {"kind": "open", "dec": i}))
                elif entry == "dip":
                    buy_q.append((due, j, {"kind": "dip", "last": due + 4, "dec": i}))
                elif entry == "limit":
                    buy_q.append((due, j, {"kind": "limit", "last": due + 4, "limit": C[i, j] * (1 - limit_pct), "dec": i}))
                else:  # split: half at the day-1 open, half by the limit rule
                    buy_q.append((due, j, {"kind": "open", "frac": 0.5, "add": True, "dec": i}))
                    buy_q.append((due, j, {"kind": "limit", "last": due + 4, "limit": C[i, j] * (1 - limit_pct),
                                           "frac": 0.5, "add": True, "dec": i}))
                d_buys.append(j)
                free -= 1
            if a.get("sizing") == "invvol" and d_buys:
                for x in buy_q:
                    if x[1] in d_buys:
                        x[2]["m"] = invvol_mult(D["VOL"][i], staying, d_buys, x[1], a.get("invvol_cap", 2.0))
            decisions.append((i, sorted(d_sells), d_buys, sorted(pos)))
    # end: liquidation value at the last close, after charges and (if tax_on) tax
    i = i1 - 1
    snap = tb.snapshot()
    liq = cash
    open_pnl = []
    for j, p in pos.items():
        c = C[i, j]
        if np.isnan(c):
            continue
        v = p["sh"] * c * (1 - p["slip"])
        ch = sell_charges(v, costs)
        stt = v * costs["stt"]
        liq += v - ch
        open_pnl.append((j, v - ch - p["cost"]))
        g = (v - (ch - stt)) - (p["cost"] - p["buy_stt"])
        if (cal[i] - cal[p["bi"]]).days > 365:
            tb.lt += g
        else:
            tb.st += g
    final_tax = tb.settle(fy_of(cal[i]), final=True) if tax_on else 0.0
    tb.restore(snap)
    return {"equity": np.array(eq), "cash_share": np.array(cash_share), "trades": trades, "log": log,
            "charges": tot_ch, "tax_paid": tot_tax, "dividends": tot_div, "liq_before_tax": liq,
            "liq_after_tax": liq - final_tax, "final_tax": final_tax, "open": {j: dict(p) for j, p in pos.items()}, "tracks": tracks,
            "open_pnl": open_pnl, "n_trims": n_trims, "decisions": decisions,
            "pending_sells": {j: r_ for j, (_d, r_) in sell_q.items() if j in pos} if emit_pending else {},
            "pending_buys": list(dict.fromkeys(x[1] for x in buy_q if x[0] >= i1)) if emit_pending else [], "fills": fills, "max_weight": max(maxw) if maxw else 0.0, "max_weight_end": maxw[-1] if maxw else 0.0}
