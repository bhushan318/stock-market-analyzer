# Tighter stop-loss on `final` (DECISIONS 0m, trials 74-75) - FAIL

After-tax CAGR / max drawdown (Zerodha charges, 20% STCG; liquid top-500 point-in-time panel):

| Variant | P1 2006-12 | P2 2013-19 | P3 2020-now | Full |
|---|---|---|---|---|
| final: rank exit only | 16.0% / -42% | 20.9% / -35% | 23.1% / -35% | 20.6% / -42% |
| trial 74: -7.5% stop | 12.5% / -33% | 18.3% / -31% | 18.1% / -36% | 17.1% / -37% |
| trial 75: -10% stop | 11.9% / -35% | 21.5% / -34% | 17.3% / -35% | 17.6% / -35% |
| Momentum 50 fund (ref.) | 12.9% | 18.1% | 18.9% | 16.5% |

Full period: the -7.5% stop fired 408 times in 655 trades; win rate fell from 50% to 32%; average loss shrank from
-14.6% to -9.8% but average win did not rise enough. Many stopped stocks were dips inside a continuing trend.
Pass rule (beat final in each of P1, P2, P3): -7.5% beats it in none, -10% only in P2 -> both FAIL. `final` unchanged.
