"""The trading project is closed: one config flag (trading.enabled) blocks the paper bot and execution."""

from types import SimpleNamespace

import trader.__main__ as M


def test_paper_and_exec_refuse_when_disabled(capsys, monkeypatch):
    called = []
    monkeypatch.setattr("trader.paper_live.main", lambda cfg, args: called.append("paper"))
    monkeypatch.setattr("trader.execution.main", lambda cfg, args: called.append("exec"))
    cfg = {"trading": {"enabled": False}}
    for job in ("run", "init"):
        M.cmd_paper(cfg, SimpleNamespace(job=job))
    for job in ("run", "listen", "kite-check"):
        M.cmd_exec(cfg, SimpleNamespace(job=job))
    assert called == [] and capsys.readouterr().out.count("Trading is disabled") == 5
    M.cmd_paper({}, SimpleNamespace(job="run"))           # missing section = disabled
    assert called == []


def test_enabled_flag_lets_jobs_run(monkeypatch):
    called = []
    monkeypatch.setattr("trader.paper_live.main", lambda cfg, args: called.append("paper"))
    monkeypatch.setattr("trader.execution.main", lambda cfg, args: called.append("exec"))
    cfg = {"trading": {"enabled": True}}
    M.cmd_paper(cfg, SimpleNamespace(job="run"))
    M.cmd_exec(cfg, SimpleNamespace(job="run"))
    assert called == ["paper", "exec"]


def test_repo_config_never_live():
    """Paper may run for observation (2026-11-30), but execution must stay dry-run."""
    import yaml
    from trader import ROOT
    cfg = yaml.safe_load(open(ROOT / "config.yaml", encoding="utf8"))
    assert cfg["exec"]["mode"] == "dry_run" and isinstance(cfg["trading"]["enabled"], bool)


def test_paper_observation_runs_paper_but_not_exec(capsys, monkeypatch):
    called = []
    monkeypatch.setattr("trader.paper_live.main", lambda cfg, args: called.append("paper"))
    monkeypatch.setattr("trader.execution.main", lambda cfg, args: called.append("exec"))
    cfg = {"trading": {"enabled": False, "paper_observation": True}}
    M.cmd_paper(cfg, SimpleNamespace(job="run"))
    for job in ("run", "listen", "kite-check"):
        M.cmd_exec(cfg, SimpleNamespace(job=job))
    assert called == ["paper"] and capsys.readouterr().out.count("Trading is disabled") == 3


def test_repo_config_paper_observation_only():
    import yaml
    from trader import ROOT
    t = yaml.safe_load(open(ROOT / "config.yaml", encoding="utf8"))["trading"]
    assert t["paper_observation"] is True and t["enabled"] is False
