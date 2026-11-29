"""auditor: the strategy tester, separated from the trading bot (2026-11-29). See auditor/README.md.

Data loading (NSE archives, point-in-time universe), a daily portfolio engine with Indian costs and taxes,
robustness tests, random-portfolio controls and the edge-probability / deflated-Sharpe gate.
It never imports the bot (trader/); the bot imports from here.

    python -m auditor fetch <source> | run | r2 <jobs> | r3 <jobs>
"""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config(path=None):
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)
