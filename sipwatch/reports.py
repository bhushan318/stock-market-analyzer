"""Message texts: weekly summary (Saturday), March harvest plan (for approval), April yearly review.
Pure functions of their inputs; every text goes through alerts.guard before sending."""

from datetime import date

from .alerts import guard


def inr(x):
    s = f"{abs(x):,.0f}"
    return ("-" if x < 0 else "") + "Rs " + s


def pct(x, signed=True):
    return "n/a" if x is None else (f"{x:+.1%}" if signed else f"{x:.1%}")


def weekly_summary(s):
    """s: dict with
       as_of, fund_name, invested, value, xirr, td_ytd, td_start, fund_dd, index_falls (list of falls <= -20% since 2006,
       values negative), worst_fall, worst_fall_year, lt_realised_fy, exempt, next_instalment, open_alerts (list of str).
    Missing pieces are shown as 'n/a'; with no transactions the money lines are replaced by one line."""
    L = [f"SIP weekly summary, {s['as_of']}" + (f" - {s['fund_name']}" if s.get("fund_name") else "")]
    if s.get("invested"):
        gain = s["value"] - s["invested"]
        L.append(f"Invested {inr(s['invested'])} | value {inr(s['value'])} | gain {inr(gain)} ({gain / s['invested']:+.1%}) | "
                 f"XIRR {pct(s.get('xirr'))}")
        if s.get("per_fund"):
            for p in s["per_fund"]:
                L.append(f"  {p['name']}: value {inr(p['value'])} ({p['value'] / max(s['value'], 1e-9):.0%} of total); "
                         f"tracking vs {p['index']} TRI: YTD {pct(p.get('td_ytd'))}, since start {pct(p.get('td_start'))}")
        else:
            L.append(f"Tracking difference vs Nifty 500 TRI: YTD {pct(s.get('td_ytd'))}, since start {pct(s.get('td_start'))}")
    else:
        L.append("No SIP transactions recorded yet.")
    n = len(s.get("index_falls") or [])
    fall = s.get("fund_dd")
    who = f" ({s['fund_dd_name']}, the deeper of the funds)" if s.get("fund_dd_name") else ""
    L.append(f"Fall from peak now{who}: {pct(fall)}. For context: the Nifty 500 TRI has had {n} falls of 20%+ since 2006, "
             f"the deepest {s['worst_fall']:.0%} ({s['worst_fall_year']}); the SIP plan continues unchanged."
             if s.get("worst_fall") is not None else f"Fall from peak now{who}: {pct(fall)}. The SIP plan continues unchanged.")
    left = max(0.0, s["exempt"] - s.get("lt_realised_fy", 0.0))
    L.append(f"Long-term gains realised this FY: {inr(s.get('lt_realised_fy', 0.0))}; tax-free limit left {inr(left)} of {inr(s['exempt'])}.")
    L.append(f"Next instalment: {s.get('next_instalment') or 'not configured'}.")
    al = s.get("open_alerts") or []
    L.append("Open alerts: " + ("; ".join(a.rstrip(".") for a in al) if al else "none") + ".")
    if not al:
        L.append("No action needed.")
    return guard("\n".join(L), "summary")


def harvest_message(plan, nav, on, exempt_left, fund_name, exit_load_text):
    if not plan["rows"]:
        return guard(f"TAX HARVEST {on}: nothing to do - no long-term units with gains, or the tax-free limit is used "
                     f"(left: {inr(exempt_left)}). For your approval: none needed.", "harvest")
    L = [f"TAX HARVEST PLAN {on} for {fund_name} - FOR YOUR APPROVAL, nothing is executed automatically.",
         f"Goal: realise up to {inr(exempt_left)} of long-term gains tax-free this FY and buy the same amount back, "
         "so the cost base rises and the SIP stays invested."]
    for r in plan["rows"]:
        L.append(f"  lot bought {r['bought']}: redeem {r['units']:.3f} units (cost NAV {r['cost_nav']:.4f}) -> LT gain {inr(r['gain'])}")
    L.append(f"Total: redeem {plan['units']:.3f} units (about {inr(plan['amount'])} at NAV {nav:.4f}), LT gain about {inr(plan['gain'])}; "
             f"then buy back about {inr(plan['amount'])} in the same fund.")
    L.append(f"Before approving, check: current exit-load terms ({exit_load_text or 'see factsheet'}); current tax rules "
             "(LTCG rate and the Rs 1.25 lakh limit); FIFO lot order in the CAS; that the redemption and the purchase settle "
             "on separate days (you are out of the market for 1-3 days).")
    L.extend("  note: " + n for n in plan["notes"])
    return guard("\n".join(L), "harvest")


def review_message(r):
    """r: dict with year, fund_name, ter, runner_name, runner_ter, track (tracking dict or None), runner_track,
    switch_cost (dict), value, ter_saving_per_year, breakeven_years, facts_as_of."""
    L = [f"YEARLY REVIEW {r['year']} - {r['fund_name']} (facts as of {r.get('facts_as_of', 'n/a')})"]
    L.append(f"Costs: TER {r['ter']}% vs runner-up {r.get('runner_name')} {r.get('runner_ter')}%." if r.get("ter") is not None
             else "Costs: TER missing in fund facts.")
    t, u = r.get("track"), r.get("runner_track")
    if t:
        L.append(f"Tracking (12 m): difference {t['td']:+.2%}, error {t['te']:.2%}" +
                 (f"; runner-up {u['td']:+.2%} / {u['te']:.2%}" if u else "; runner-up n/a"))
    else:
        L.append("Tracking (12 m): not enough NAV history yet.")
    sc = r.get("switch_cost")
    if sc and r.get("ter_saving_per_year") is not None:
        if r["ter_saving_per_year"] <= 0:
            L.append("Moving to the runner-up: no cost saving, so not worth it on costs.")
        else:
            L.append(f"Moving everything to the runner-up would cost about {inr(sc['total'])} now (tax {inr(sc['tax'])}, "
                     f"exit load {inr(sc['exit_load'])}) to save about {inr(r['ter_saving_per_year'])} a year: break-even "
                     f"{r['breakeven_years']:.1f} years. Directing only NEW instalments to a cheaper fund costs nothing.")
    L.append("Decision is yours; this is a cost check, not advice.")
    return guard("\n".join(L), "review")
