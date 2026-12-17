"""Part 1: fair (no-vig) prices.

Builds a fair-price timeline for every game (used again in part 2) and the closing
fair line at tip-off for g01-g18 -> answers/fair_lines.csv.

Method
- Drop known-bad feed ticks (BAD_TICKS).
- Per tick, turn each book's prices into: no-vig home win prob (as logit),
  fair spread and fair total (normal model, SIGMA_MARGIN / SIGMA_TOTAL).
- Combine books in logit / points space with BOOK_W, using each book's latest
  tick only if it is fresh (<= 15 min old). BOOK_C gets zero weight (lags BOOK_A by
  ~15-30 min and is the noisiest).
"""
import numpy as np
import pandas as pd
from common import *

FRESH = pd.Timedelta(minutes=15)


def book_rows():
    o = load("odds")
    o = o[~o.tick_id.isin(BAD_TICKS)].copy()
    o["l"] = logit(novig(o.ml_home, o.ml_away))
    o["fs"] = fair_spread_from(o.spread_line, novig(o.spread_home, o.spread_away))
    o["ft"] = fair_total_from(o.total_line, novig(o.over, o.under))
    return o


def timeline():
    o = book_rows()
    out = []
    for g, d in o.groupby("game_id"):
        d = d.sort_values("ts")
        state = {}
        for r in d.itertuples():
            state[r.book] = r
            ws, vals = [], []
            for b, s in state.items():
                if r.ts - s.ts > FRESH and b != "BOOK_A":
                    continue
                w = BOOK_W[b]
                if w > 0:
                    ws.append(w)
                    vals.append((s.l, s.fs, s.ft))
            if not ws:  # nothing but BOOK_C so far
                s = state[r.book]
                ws, vals = [1.0], [(s.l, s.fs, s.ft)]
            ws = np.array(ws) / sum(ws)
            v = (np.array(vals) * ws[:, None]).sum(0)
            out.append((g, r.ts, expit(v[0]), v[1], v[2]))
    return pd.DataFrame(out, columns=["game_id", "ts", "p_home", "fair_spread", "fair_total"])


def fair_at(tl, game_id, ts):
    d = tl[(tl.game_id == game_id) & (tl.ts <= ts)]
    return d.iloc[-1] if len(d) else None


if __name__ == "__main__":
    tl = timeline()
    tl.to_csv(f"{OUT}/fair_timeline.csv", index=False)
    sched = load("schedule")
    rows = []
    for s in sched.itertuples():
        f = fair_at(tl, s.game_id, s.tip)
        rows.append((s.game_id, round(f.p_home, 4), round(f.fair_spread, 2), round(f.fair_total, 2)))
    fl = pd.DataFrame(rows, columns=["game_id", "home_win_prob", "fair_spread", "fair_total"])
    fl[fl.game_id.str.startswith("g")].to_csv(f"{ANS}/fair_lines.csv", index=False)
    fl[fl.game_id.str.startswith("n")].to_csv(f"{OUT}/fair_lines_next.csv", index=False)
    print(fl.to_string())
