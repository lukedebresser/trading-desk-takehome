"""Attach a fair win probability (at the time of the bet, no hindsight) to every
pre-match ml/spread/total bet, plus the closing fair probability (for CLV).
Writes output/bets_valued.csv."""
import numpy as np
import pandas as pd
from common import *


def side_prob(market, sel, line, p_home, fs, ft):
    if market == "ml":
        return p_home if sel == "home" else 1 - p_home
    if market == "spread":
        # `line` is the line for the side bet
        if sel == "home":
            return p_home_cover(fs, line)
        return 1 - p_home_cover(fs, -line)
    if market == "total":
        po = p_over(ft, line)
        return po if sel == "over" else 1 - po
    return np.nan


def value_bets():
    b = load("bets")
    tl = pd.read_csv(f"{OUT}/fair_timeline.csv"); tl["ts"] = pd.to_datetime(tl.ts, utc=True, format="ISO8601")
    sched = load("schedule")
    b = b.merge(sched[["game_id", "tip"]], on="game_id")
    b = b.sort_values("ts")
    tl = tl.sort_values("ts")
    m = pd.merge_asof(b, tl, on="ts", by="game_id", direction="backward")
    close = tl.sort_values("ts").merge(sched[["game_id", "tip"]])
    close = close[close.ts < close.tip].groupby("game_id").tail(1)[["game_id", "p_home", "fair_spread", "fair_total"]]
    close.columns = ["game_id", "c_p_home", "c_fs", "c_ft"]
    m = m.merge(close, on="game_id", how="left")
    m["p_fair"] = [side_prob(r.market, r.selection, r.line, r.p_home, r.fair_spread, r.fair_total)
                   if r.phase == "pre" else np.nan for r in m.itertuples()]
    m["p_close"] = [side_prob(r.market, r.selection, r.line, r.c_p_home, r.c_fs, r.c_ft)
                    if r.phase == "pre" else np.nan for r in m.itertuples()]
    m["dec"] = american_to_decimal(m.price)
    m["p_be"] = 1 / m.dec
    # bettor's expected value per $ at the time / at close
    m["ev_time"] = m.p_fair * m.dec - 1
    m["ev_close"] = m.p_close * m.dec - 1
    m["exp_book_pnl"] = -m.ev_time * m.stake
    return m


if __name__ == "__main__":
    m = value_bets()
    m.to_csv(f"{OUT}/bets_valued.csv", index=False)
    pre = m[m.phase == "pre"]
    print(pre.groupby("market")[["ev_time", "ev_close"]].mean())
    print("expected book pnl (pre ml/spread/total):", pre.exp_book_pnl.sum().round(0), "actual:", pre[pre.market.isin(["ml", "spread", "total"])].book_pnl.sum())
