"""Above & beyond: (a) recommended in-play bet delay, (b) worst-case P&L on next weekend's quotes,
(c) per-request exposure by game, (d) theoretical hold at our own prices. Writes output/extras.json."""
import json
import numpy as np
import pandas as pd
from common import *


def live_delay():
    ev = load("game_events")
    sc = ev[ev.event == "score"][["ts", "game_id", "team"]].rename(columns={"ts": "ev_ts"}).sort_values("ev_ts")
    sched = load("schedule").set_index("game_id")
    b = load("bets")
    lb = b[b.phase == "live"].merge(sched[["home", "away"]], left_on="game_id", right_index=True)
    lb["team_bet"] = np.where(lb.selection == "home", lb.home, lb.away)
    lb = pd.merge_asof(lb.sort_values("ts"), sc, left_on="ts", right_on="ev_ts", by="game_id", direction="forward")
    lb["dt"] = (lb.ev_ts - lb.ts).dt.total_seconds()
    # courtsiders = accounts flagged by bad_bets.py for repeated live bets just before a score hit our feed
    bad = pd.read_csv(f"{OUT}/bad_bets_detail.csv")
    courtsiders = set(bad[bad.cause.str.startswith("live bet")].account_id)
    cs = lb[lb.account_id.isin(courtsiders)]
    others = lb[~lb.account_id.isin(courtsiders)]
    res = {"courtside_accounts": sorted(courtsiders), "courtside_bets": int(len(cs)), "courtside_dt_max_s": round(float(cs.dt.max()), 1),
           "courtside_dt_median_s": round(float(cs.dt.median()), 1),
           "courtside_next_score_theirs": float((cs.team == cs.team_bet).mean())}
    # a delay D rejects a bet if a score reaches the feed within D seconds after it is placed
    table = []
    for d in [0, 3, 5, 7, 8, 10, 15]:
        table.append({"delay_s": d,
                      "courtside_blocked": int((cs.dt <= d).sum()),
                      "other_live_bets_rejected_pct": round(float((others.dt <= d).mean() * 100), 1)})
    res["table"] = table
    res["recommended_delay_s"] = 7
    return res


def quote_risk():
    q = pd.read_csv(f"{OUT}/quotes_detail.csv")
    pr = load("prop_requests")[["request_id", "game_id"]]
    sr = load("sgp_requests")[["request_id", "game_id"]]
    q = q.merge(pd.concat([pr, sr]), on="request_id")
    q = q[q.price.notna() & (q.price != "")]
    q["price"] = q.price.astype(float)
    q["dec"] = american_to_decimal(q.price)
    q["payout"] = q.max_stake * (q.dec - 1)
    q["exp_pnl"] = q.max_stake * (1 - q.p_fair * q.dec)
    by_game = q.groupby("game_id").agg(requests=("request_id", "size"), stake=("max_stake", "sum"),
                                       worst_case=("payout", "sum"), expected=("exp_pnl", "sum")).round(0)
    return {"worst_case_loss": round(float(q.payout.sum()), 0),
            "total_stake_if_all_accepted": round(float(q.max_stake.sum()), 0),
            "expected_pnl_if_all_accepted": round(float(q.exp_pnl.sum()), 0),
            "by_game": by_game.reset_index().to_dict("records")}


def theoretical_hold():
    """What this weekend's bets would have earned if our own prices had been correct
    (our de-vigged price taken as the true probability). Compare with expected P&L at fair."""
    b = load("bets")
    op = load("our_prices")
    out = {}
    for phase in ("pre", "live"):
        px = op[op.phase == phase].drop(columns="phase").rename(columns={"ts": "px_ts"}).sort_values("px_ts")
        x = b[(b.phase == phase) & b.market.isin(["ml", "spread", "total"])].sort_values("ts")
        x = pd.merge_asof(x, px, left_on="ts", right_on="px_ts", by="game_id")
        home = x.selection == "home"
        over = x.selection == "over"
        a = np.where(x.market == "ml", np.where(home, x.ml_home, x.ml_away),
            np.where(x.market == "spread", np.where(home, x.spread_home, x.spread_away),
                     np.where(over, x.over, x.under)))
        c = np.where(x.market == "ml", np.where(home, x.ml_away, x.ml_home),
            np.where(x.market == "spread", np.where(home, x.spread_away, x.spread_home),
                     np.where(over, x.under, x.over)))
        out[phase] = float((x.stake * (1 - novig(a, c) * american_to_decimal(x.price))).sum())
    pr = b[b.market == "prop"]
    out["prop"] = float((pr.stake * (1 - 0.5 * american_to_decimal(pr.price))).sum())  # props are -115/-115
    sv = pd.read_csv(f"{OUT}/sgp_valued.csv")
    out["sgp"] = float((sv.stake * (1 - sv.p_indep * american_to_decimal(sv.price))).sum())  # as we price them
    out["total"] = sum(out.values())
    return {k: round(v) for k, v in out.items()}


if __name__ == "__main__":
    out = {"live_delay": live_delay(), "quote_risk": quote_risk(), "theoretical_hold": theoretical_hold()}
    json.dump(out, open(f"{OUT}/extras.json", "w"), indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))
