"""sipwatch: silent tracker for a monthly SIP into a Nifty 500 index fund (decided 2026-11-29, DECISIONS.md section 0).

    python -m sipwatch daily | weekly | disk | backfill | import-csv <file> | import-cas <pdf> | harvest | review | status

Never sends a sell / exit / pause / reduce message because of market levels, falls, averages or forecasts
(Q11 tested exit and pause rules on a Nifty 500 SIP; both failed). Never executes anything: plans are for approval.
Personal statements and transactions live outside the repo (default ~/.sipwatch/) and are never sent anywhere
except the owner's own Telegram chat as summary numbers.
"""

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "db": "~/.sipwatch/sip.db",
    "private_dir": "~/.sipwatch/private",
    "fund": None, "runner_up": None,
    "funds": [],               # several funds: [{code, name, index, runner_up, weight}] (overrides fund/runner_up/index)
    "watch": [],
    "index": "NIFTY 500",
    "instalment": {"day": None, "amount": None, "start": None},
    "targets": {},
    "tax": {"ltcg": 0.125, "stcg": 0.20, "exempt": 125000, "lt_days": 365},
    "alerts": {"sip_grace_days": 5, "track_margin": 0.003, "disk_min_free": 0.10, "facts_max_age_days": 40,
               "stale_business_days": 2, "repeat_hours": 24, "disk_repeat_hours": 6},
    "data_paths": [],
    "remount": [],             # [{mount, image}]: remount a loop image after the disk is replugged (needs a sudoers rule)
}


def load_config(path=None):
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}
    s = {**DEFAULTS, **(cfg.get("sip") or {})}
    for k in ("tax", "alerts", "instalment"):
        s[k] = {**DEFAULTS[k], **((cfg.get("sip") or {}).get(k) or {})}
    s["db"] = os.path.expanduser(s["db"])
    s["private_dir"] = os.path.expanduser(s["private_dir"])
    return s
