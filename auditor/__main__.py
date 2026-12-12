"""python -m auditor <job> [source]  (same jobs as the old `python -m trader audit`)."""

import argparse

from . import load_config


def run(cfg, job, source="all", args=None):
    args = args or argparse.Namespace(job=job, source=source)
    if job == "fetch" and source.startswith("fin"):
        from .fundamentals import main
        return main(cfg, source)
    if job == "r2":
        from .round2 import main
        return main(cfg, source)
    if job == "r3":
        from .round3 import main
        return main(cfg, source)
    if job == "sipmix":
        from .sip_mix import run_sipmix
        from .sip_mix import run_cost_sensitivity
        run_sipmix()
        return run_cost_sensitivity()
    if job == "invvol":
        from .invvol import run_invvol
        return run_invvol(cfg)
    if job == "pead":
        from .pead import run as run_pead
        return run_pead(cfg)
    if job == "researchmom":
        from .research_mom import run as run_rm
        return run_rm(cfg)
    if job == "orb":
        from .orb import run as run_orb
        return run_orb()
    if job == "rsi2":
        from .rsi2 import run as run_rsi2
        return run_rsi2()
    if job == "select10":
        from .select10 import run as run_s10
        return run_s10()
    if job == "neverloss":
        from .neverloss import run as run_nl
        return run_nl()
    if job == "midday":
        from . import midday
        return midday.fetch() if source == "fetch" else midday.run()
    if job == "lumpsum":
        from .lumpsum import run_lumpsum
        return run_lumpsum()
    if job == "stops":
        from .stops import run_stops
        return run_stops(cfg)
    if job == "resbreadth":
        from .resmom_breadth import run_resbreadth
        return run_resbreadth(cfg)
    if job == "jump":
        from .jump import run_jump
        return run_jump(cfg)
    if job == "usmix":
        from .us_mix import run_usmix
        return run_usmix()
    if job == "indices":
        from .index_compare import run_indices
        return run_indices()
    if job == "fetch":
        from .fetch import main
        return main(cfg, args)
    from .run import main
    return main(cfg, args)


def main():
    ap = argparse.ArgumentParser(prog="python -m auditor")
    ap.add_argument("--config", default=None)
    ap.add_argument("job", choices=["fetch", "run", "r2", "r3", "indices", "sipmix", "invvol", "usmix", "jump", "resbreadth", "midday", "neverloss", "select10", "orb", "rsi2", "researchmom", "pead", "stops", "lumpsum"])
    ap.add_argument("source", nargs="?", default="all")
    a = ap.parse_args()
    run(load_config(a.config), a.job, a.source, a)


if __name__ == "__main__":
    main()
