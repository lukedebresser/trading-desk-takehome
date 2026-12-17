# Take-home: Monday morning on the trading desk

| What | Where |
|---|---|
| Findings for the head trader (parts 1–4) | [`REPORT.md`](REPORT.md) |
| Scored answer files | [`answers/`](answers/): `fair_lines.csv`, `bad_bets.csv`, `accounts.csv`, `quotes.csv` |
| Monday screen | [`monday_screen.html`](monday_screen.html), screenshot in [`screenshot.png`](screenshot.png) |
| Code | [`code/`](code/) |
| AI usage | [`AI_USAGE.md`](AI_USAGE.md) |
| Hours | below |

## Run it

Requires Python 3.10+ and three packages: `pip install -r requirements.txt` (pandas, numpy, scipy).

```bash
python3 code/run_all.py        # rebuilds answers/, output/ and monday_screen.html, then opens the screen
```

To open the screen without rebuilding, double-click `monday_screen.html`. It's a single self-contained file and needs no server. A full rebuild takes about 20 seconds and gives the same output every time (the SGP simulation uses a fixed seed).

## Code map

| Script | Does |
|---|---|
| `common.py` | loading, odds maths, model constants (σ margin 17.0, σ total 17.8, book weights, ticks thrown away) |
| `fair_lines.py` | part 1: fair-price timeline for every game, closing fair lines at tip |
| `bet_value.py` | fair probability and edge of every game-line bet *at the time it was placed* |
| `player_model.py` | prop projections (per-minute rates × minutes, minutes re-spread when a teammate is OUT) |
| `sgp_model.py` | SGP joint probability (Gaussian copula, correlations from season data) |
| `value_props_sgps.py` | values this weekend's props and SGPs at bet time |
| `bad_bets.py` | part 2: flags bets and assigns a cause |
| `accounts.py` | part 3: CLV, weekend edge, linked groups, limit / more_room |
| `quotes.py` | part 4: prices and max stakes for next weekend's requests |
| `extras.py` | in-play delay table, worst-case P&L on the quotes, theoretical hold at our own prices |
| `evidence.py` | recomputes every figure the report states: book weights, bad ticks, σ, our-price model, news delays, linked-account detection, acct_7028 luck test, prop calibration |
| `monday_screen.py` | part 5: builds the Monday screen |
| `screenshot.py` | optional: re-takes `screenshot.png` with every table expanded (needs `pip install playwright`) |

`data/` holds the files as provided. `output/` holds intermediate tables with the evidence behind every answer, for example `bad_bets_detail.csv` and `accounts_evidence.csv`.

## Hours

~2 hours total: ~1.5h working through the analysis with Claude, ~0.5h reviewing the outputs against the raw data and editing the report

**Cut or limited:**
- SGP correlations are pooled by stat and player tier, not estimated per player.
- Linked accounts are found from betting behaviour only; there's no IP, device or payment data.
- CLV is measured against our own closing price, which is biased by the equal-weight averaging, because season reference-book prices weren't provided.
