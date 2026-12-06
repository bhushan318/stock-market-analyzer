"""Moved to auditor/nse.py (2026-11-29). This alias keeps `trader.nse` working (same module object)."""

import sys

import auditor.nse as _m

sys.modules[__name__] = _m
