"""Moved to auditor/pit.py (2026-11-29). This alias keeps `trader.pit` working (same module object)."""

import sys

import auditor.pit as _m

sys.modules[__name__] = _m
