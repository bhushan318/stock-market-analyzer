"""Moved to auditor/costs.py (2026-11-29). This alias keeps `trader.costs` working (same module object)."""

import sys

import auditor.costs as _m

sys.modules[__name__] = _m
