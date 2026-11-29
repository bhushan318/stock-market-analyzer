"""Audit round 3, Q11: does the 200-day market switch help a monthly SIP into a Nifty 500 index fund?

    python -m trader audit r3 q11

Fixed before running (owner's brief):
  money      Rs 1 lakh on the first trading day of every month, from the start of each period
  fund       NAV = Nifty 500 TRI x (1 - 0.2%)^(years); stamp duty 0.005% on purchases, STT 0.001% on redemptions
  liquid     parked money and cash earn 6.5% a year (daily accrual); the growth is taxed at 30% each financial year
  tax        FIFO lots; held > 12 months: 12.5% on LT gains above Rs 1.25 lakh per financial year; else 20%;
             set-off and 8-year carry-forward as in the audit engine (engine.TaxBook); tax due at the first session
             of the next financial year, paid from the liquid fund, then by redeeming units FIFO if short
  switch     Nifty 500 close > 2% below its 200-day average -> off; back on above +2% (signals.market_switch, as in
             the bot). The state at day d's close is acted on at day d+1's NAV (a fund order placed after the close
             gets the next day's NAV). An instalment follows the state known at the previous close.
  variants   a plain SIP, never sells; b full switch: off -> redeem everything into the liquid fund (tax), on -> buy
             back with everything; c pause only: off -> instalments go to the liquid fund, nothing sold, on -> all
             parked cash into the fund
  end        everything redeemed at the last close and taxed (after-tax final value); XIRR on the instalments and
             that value
  drawdown   on the time-weighted value (contributions removed), so new money does not hide falls
Decision rule (fixed in the brief): b or c is adopted only if its after-tax XIRR is within 1 point a year of a in
every period AND it cuts the P1 max drawdown by at least 15 points; otherwise keep the plain SIP.
"""

import numpy as np
import pandas as pd

from .engine import TaxBook, fy_of
from .run import STRESS, drawdown

MONTHLY = 100000
EXPENSE = 0.002
CASH_RATE = 0.065
STAMP, STT_MF = 0.00005, 0.00001


def xirr(dates, flows):
    t = np.array([(d - dates[0]).days / 365.25 for d in dates])
    f = np.array(flows, float)
    lo, hi = -0.99, 2.0
    npv = lambda r: (f / (1 + r) ** t).sum()  # noqa: E731
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def simulate(dates, nav, sw, variant):
    """dates: DatetimeIndex; nav: fund NAV array; sw: switch on/off array (same length). -> dict."""
    T = len(dates)
    tb = TaxBook(0.20, 0.125, 125000, 8, 0.30)
    lots = []                 # [units, cost, buy index]
    liquid = 0.0
    tax_paid = 0.0
    trips = 0
    rate_day = (1 + CASH_RATE) ** (1 / 365.25) - 1
    first = np.r_[True, dates.month[1:] != dates.month[:-1]]
    vals, twr, inst = [], [1.0], []
    state_in = True

    def buy(amt, i):
        if amt > 0:
            lots.append([amt * (1 - STAMP) / nav[i], amt, i])

    def sell_units(i, value_needed=None):
        """FIFO redemption of everything (value_needed None) or of value_needed rupees. -> proceeds."""
        got = 0.0
        while lots and (value_needed is None or got < value_needed - 1e-6):
            u, c, bi = lots[0]
            px = nav[i] * (1 - STT_MF)
            take = u if value_needed is None else min(u, (value_needed - got) / px)
            part = take / u
            proceeds = take * px
            gain = proceeds - c * part
            if (dates[i] - dates[bi]).days > 365:
                tb.lt += gain
            else:
                tb.st += gain
            got += proceeds
            if take >= u - 1e-12:
                lots.pop(0)
            else:
                lots[0][0] -= take
                lots[0][1] -= c * part
        return got

    for i in range(T):
        flow = 0.0
        if i > 0 and liquid > 0:
            g = liquid * ((1 + rate_day) ** (dates[i] - dates[i - 1]).days - 1)
            liquid += g
            tb.div += g
        if i > 0 and fy_of(dates[i]) != fy_of(dates[i - 1]):
            due = tb.settle(fy_of(dates[i - 1]))
            tax_paid += due
            if due > liquid:
                liquid += sell_units(i, due - liquid)
            liquid -= due
        on = bool(sw[i - 1]) if i > 0 else bool(sw[0])
        if variant == "b":
            if state_in and not on:
                liquid += sell_units(i)
                state_in = False
                trips += 1
            elif not state_in and on:
                buy(liquid, i)
                liquid = 0.0
                state_in = True
        elif variant == "c" and on and liquid > 0:
            buy(liquid, i)
            liquid = 0.0
        if first[i]:
            flow = MONTHLY
            inst.append(dates[i])
            invest = variant == "a" or (variant == "b" and state_in) or (variant == "c" and on)
            if invest:
                buy(MONTHLY, i)
            else:
                liquid += MONTHLY
        v = sum(u for u, _, _ in lots) * nav[i] + liquid
        if vals:
            twr.append(twr[-1] * v / (vals[-1] + flow))
        vals.append(v)
    # redeem everything at the last close
    liquid += sell_units(T - 1)
    final_tax = tb.settle(fy_of(dates[-1]), final=True)
    after = liquid - final_tax
    x = xirr(inst + [dates[-1]], [-MONTHLY] * len(inst) + [after])
    return {"value": np.array(vals), "twr": np.array(twr), "after_tax": after, "xirr": x, "invested": MONTHLY * len(inst),
            "tax_paid": tax_paid + final_tax, "tax_before_end": tax_paid, "round_trips": trips}


def run_q11(r3):
    from .round2 import PERIODS
    from .round3 import RES
    ctx = r3.ctx
    cal = ctx.cal
    tri = ctx.X["tri"]["Nifty 500 TRI"]
    sw_all = ctx.switch(0.02)
    rows, st_rows = [], []
    labels = {"a": "a plain SIP", "b": "b full switch (sell all when off)", "c": "c pause only (park new money)"}
    stress = [s for s in STRESS if s[0] in ("2008", "Feb-Mar 2020", "Sep 2024-Apr 2025")] + [("calendar 2020", "2020-01-01", "2020-12-31")]
    for per, (s, e) in PERIODS.items():
        i0, i1 = ctx.span(s, e)
        dates = cal[i0:i1]
        t = tri.reindex(dates).ffill().to_numpy()
        nav = t / t[0] * (1 - EXPENSE) ** (np.arange(len(t)) / 252)
        sw = sw_all[i0:i1]
        offs = int(((sw[1:] == False) & (sw[:-1] == True)).sum())  # noqa: E712
        for v in "abc":
            r = simulate(dates, nav, sw, v)
            tw = pd.Series(r["twr"], index=dates)
            yr = tw.groupby(tw.index.year).last()
            yret = yr / pd.concat([pd.Series([1.0]), yr.iloc[:-1]]).to_numpy() - 1
            rows.append({"question": "Q11", "variant": labels[v], "period": per, "invested_inr": r["invested"],
                         "final_after_tax_inr": r["after_tax"], "xirr_after_tax": r["xirr"],
                         "max_dd_time_weighted": float(drawdown(r["twr"]).min()),
                         "worst_calendar_year": float(yret.min()), "worst_year_which": int(yret.idxmin()),
                         "switch_off_events": offs, "sell_all_round_trips": r["round_trips"],
                         "tax_paid_inr": r["tax_paid"], "tax_paid_before_end_inr": r["tax_before_end"],
                         "share_of_days_switch_off": float(1 - sw.mean())})
            for nm, a_, b_ in stress:
                w = tw.loc[a_:b_]
                if len(w) > 5 and w.index[0] <= pd.Timestamp(a_) + pd.Timedelta(days=10):
                    st_rows.append({"variant": labels[v], "period": per, "window": nm, "return_time_weighted": float(w.iloc[-1] / w.iloc[0] - 1),
                                    "max_dd_in_window": float(drawdown(w.to_numpy()).min())})
        print(f"  {per}: " + ", ".join(f"{x['variant'][:1]} XIRR {x['xirr_after_tax']:+.1%} DD {x['max_dd_time_weighted']:.0%}"
                                      for x in rows[-3:]), flush=True)
    T = pd.DataFrame(rows)
    T.to_csv(RES / "q11_sip_switch.csv", index=False)
    pd.DataFrame(st_rows).to_csv(RES / "q11_sip_stress.csv", index=False)
    g = lambda v, p, c: T[(T.variant == labels[v]) & (T.period == p)][c].iloc[0]  # noqa: E731
    adopt = {}
    for v in "bc":
        near = all(g(v, p, "xirr_after_tax") >= g("a", p, "xirr_after_tax") - 0.01 for p in PERIODS)
        dd_cut = g(v, "P1", "max_dd_time_weighted") - g("a", "P1", "max_dd_time_weighted")
        adopt[v] = {"xirr_within_1pt_all_periods": bool(near), "p1_dd_cut_points": float(dd_cut * 100),
                    "adopted": bool(near and dd_cut >= 0.15)}
    r3.save_choice("q11", adopt)
    print(f"  decision: {adopt}", flush=True)
