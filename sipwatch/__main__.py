"""python -m sipwatch <command>

  daily                 fetch NAV + TRI, run every check, one-line heartbeat   (timer 07:30 IST)
  weekly                Saturday summary                                       (timer Sat 09:00 IST)
  disk                  disk health + missed daily job, silent unless a problem (timer every 15 min)
  backfill [years]      NAV history (AMFI, default 3 years) + Nifty 500 TRI since 2005
  import-csv FILE       add SIP transactions (date, amount, units, nav[, code, type]); the file stays local
  import-cas PDF        add transactions from a CAMS/KFintech CAS (password from env CAS_PASSWORD or a prompt)
  harvest | review      print (and with --send, send) the March harvest plan / April review
  status                print what is stored (no Telegram)
  --print               print messages instead of sending them to Telegram
"""

import argparse
import getpass
import os

from . import holdings, jobs, load_config, sources as S, store


def main():
    ap = argparse.ArgumentParser(prog="python -m sipwatch")
    ap.add_argument("cmd", choices=["daily", "weekly", "disk", "backfill", "import-csv", "import-cas", "harvest", "review", "status"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--config", default=None)
    ap.add_argument("--print", dest="print_only", action="store_true")
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()
    cfg = load_config(a.config)
    con = store.connect(cfg["db"])
    send = print if a.print_only else S.telegram
    if a.cmd == "daily":
        jobs.daily(cfg, con, send=send)
    elif a.cmd == "weekly":
        jobs.weekly(cfg, con, send=send)
    elif a.cmd == "disk":
        jobs.disk_job(cfg, con, send=send)
    elif a.cmd == "backfill":
        jobs.backfill(cfg, con, int(a.arg or 3))
    elif a.cmd == "import-csv":
        tx = holdings.parse_csv(a.arg, default_code=cfg["fund"])
        print(f"{store.add_txns(con, tx, cfg['fund'])} new of {len(tx)} transactions stored in {cfg['db']}")
    elif a.cmd == "import-cas":
        pw = os.environ.get("CAS_PASSWORD") or getpass.getpass("CAS password: ")
        isins = {store.scheme_isin(con, c) for c in (cfg["fund"], cfg["runner_up"]) if c} - {None}
        tx = holdings.parse_cas_text(holdings.cas_pdf_text(a.arg, pw), isins or None)
        for t in tx:
            t["code"] = next((c for c in (cfg["fund"], cfg["runner_up"]) if c and store.scheme_isin(con, c) == t["isin"]), None)
        print(f"{store.add_txns(con, tx)} new of {len(tx)} CAS transactions stored in {cfg['db']}")
    elif a.cmd in ("harvest", "review"):
        msg = (jobs.harvest if a.cmd == "harvest" else jobs.review)(cfg, con)
        (send if a.send else print)(msg)
    else:
        for code in [c for c in (cfg["fund"], cfg["runner_up"], *cfg["watch"]) if c]:
            print(code, store.scheme_name(con, code), "last NAV", store.last_date(con, "nav", "code", code))
        print("TRI", store.last_date(con, "tri", "name", cfg["index"] + " TRI"))
        print("transactions:", len(store.txns(con)), "| open alerts:", len(store.open_alerts(con)))
        for name in ("daily", "weekly", "disk", "amfi", "tri"):
            print(f"job {name}: last ok {store.job_last_ok(con, name)}")


def run():
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # a crashed scheduled job alerts at once (the disk timer also notices a missed daily run)
        S.telegram(f"JOB: sipwatch crashed: {type(e).__name__}: {str(e)[:300]}")
        raise


if __name__ == "__main__":
    run()
