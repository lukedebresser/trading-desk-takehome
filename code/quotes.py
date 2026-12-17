"""Part 4: price next weekend's prop and SGP requests -> answers/quotes.csv

Fair probability
  props: player_model (season per-minute rates x projected minutes, minutes re-spread when a
         teammate is OUT -- Miles Quarles is out for n03), scaled to the game's expected team score.
  SGPs : sgp_model Gaussian copula on top of the same marginals (legs are NOT independent).
  Game lines come from the fair timeline as of Monday 14:00 UTC (latest reference ticks).

Quote policy (who is asking matters -- FORMATS.md: recs are price-insensitive, sharps are not)
  - rec / normal / more_room : fair odds shaded by a normal hold (props 4.5%, SGPs 12% + 3%/extra leg);
                               max stake = request (account max_bet cap).
  - limited accounts         : thin hold, small max stake (they only bet when we're wrong).
"""
import numpy as np
import pandas as pd
from common import *
from player_model import projection, p_over
from sgp_model import price_parlay

NOW = pd.Timestamp("2026-11-23T14:00:00Z")
# Recs barely look at price, so charge them what we already charge on the board
# (props are -115 a side = ~7% margin on the side taken; SGPs ~15% + 3% per extra leg).
HOLD_PROP = {"rec": 0.07, "limit": 0.03}
HOLD_SGP = {"rec": 0.15, "limit": 0.08}
GROUP_GAME_CAP = 250   # linked accounts: total stake per group per game, first come first served
CAP_LIMITED = {"prop": 250, "sgp": 100}
CAP_UNKNOWN_BIG = 500      # <10 bets of history but $1k+ average stake: unproven, cap until we know them
MAX_PAYOUT = 25_000        # never risk more than this on one quote


def quote_price(p, hold):
    """American odds paying (1 - hold) of fair: decimal = (1-hold)/p."""
    dec = (1 - hold) / p
    dec = np.maximum(dec, 1.01)
    a = float(decimal_to_american(dec))
    return int(np.floor(a))  # round toward the book


def main():
    tl = pd.read_csv(f"{OUT}/fair_timeline.csv")
    tl["ts"] = pd.to_datetime(tl.ts, utc=True, format="ISO8601")
    sched = load("schedule").set_index("game_id")
    acts = pd.read_csv(f"{ANS}/accounts.csv").set_index("account_id")
    accts = load("accounts").set_index("account_id")
    status = lambda a: acts.action.get(a, "normal") if a in acts.index else "normal"
    rows = []

    pr = load("prop_requests")
    for r in pr.itertuples():
        f = tl[(tl.game_id == r.game_id) & (tl.ts <= NOW)].iloc[-1]
        pj0 = projection(r.player_id, r.game_id, NOW)
        if pj0 is None:
            rows.append((r.request_id, "", 0, np.nan, "player ruled out", r.account_id)); continue
        team = pj0["team"]
        tp = (f.fair_total - f.fair_spread) / 2 if team == sched.loc[r.game_id, "home"] else (f.fair_total + f.fair_spread) / 2
        pj = projection(r.player_id, r.game_id, NOW, tp)
        po = p_over(pj["proj"][r.stat], pj["disp"][r.stat], r.line)
        p = po if r.selection == "over" else 1 - po
        rows.append(price_row(r, p, "prop", status(r.account_id), accts.max_bet[r.account_id],
                              f"proj {pj['proj'][r.stat]:.1f} {r.stat}" + (f" ({', '.join(NAMES[o] for o in sorted(pj['out']))} OUT)" if pj["out"] and team == TEAM[list(pj['out'])[0]] else "")))

    sr = load("sgp_requests")
    sl = pd.read_csv(f"{DATA}/sgp_request_legs.csv")
    for r in sr.itertuples():
        legs = sl[sl.request_id == r.request_id]
        p, p_ind = price_parlay(legs, r.game_id, NOW, tl, sched)
        rows.append(price_row(r, p, "sgp", status(r.account_id), accts.max_bet[r.account_id],
                              f"{len(legs)} legs, joint/indep x{p / p_ind:.2f}", n_legs=len(legs)))

    q = pd.DataFrame(rows, columns=["request_id", "price", "max_stake", "p_fair", "note", "account_id"])
    # Linked accounts asking for the same thing repeatedly = one customer: cap the group, not each account.
    from accounts import GROUPS
    gid = {a: g for g, m in GROUPS.items() for a in m}
    reqs = pd.concat([pr[["request_id", "ts", "game_id"]], sr[["request_id", "ts", "game_id"]]])
    q = q.merge(reqs, on="request_id").sort_values("ts")
    used = {}
    for i, r in q.iterrows():
        g = gid.get(r.account_id)
        if not g:
            continue
        key = (g, r.game_id)
        left = max(0.0, GROUP_GAME_CAP - used.get(key, 0.0))
        stake = min(r.max_stake, left)
        used[key] = used.get(key, 0.0) + stake
        if stake < r.max_stake:
            q.loc[i, "note"] += f"; group {g} cap ${GROUP_GAME_CAP}/game reached"
        q.loc[i, "max_stake"] = stake
        if stake == 0:
            q.loc[i, "price"] = None
    q = q.sort_values("request_id").drop(columns=["ts", "game_id"])
    q.to_csv(f"{OUT}/quotes_detail.csv", index=False)
    q["price"] = q.price.astype("Int64")
    q[["request_id", "price", "max_stake"]].to_csv(f"{ANS}/quotes.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 70)
    print(q.to_string())


_pl = load("players")
NAMES = _pl.groupby("player_id").player.first().to_dict()
TEAM = _pl.groupby("player_id").team.first().to_dict()
_h = load("account_history").groupby("account_id").stake.agg(["size", "mean"])
HIST = {a: (r["size"], r["mean"]) for a, r in _h.iterrows()}


def price_row(r, p, kind, status, max_bet, note, n_legs=1):
    hold_tbl = HOLD_PROP if kind == "prop" else HOLD_SGP
    extra = 0.03 * max(0, n_legs - 2) if kind == "sgp" else 0.0
    if status == "limit":
        hold = hold_tbl["limit"] + extra
        price = quote_price(p, hold)
        stake = min(CAP_LIMITED[kind], r.requested_stake)
        note += "; limited account: thin price, small size"
    else:
        hold = hold_tbl["rec"] + extra
        price = quote_price(p, hold)
        stake = min(r.requested_stake, max_bet)
        note += f"; {status}: full size"
        h = HIST.get(r.account_id)
        if h is not None and h[0] < 10 and h[1] >= 1000 and stake > CAP_UNKNOWN_BIG:
            stake = CAP_UNKNOWN_BIG
            note += " (capped: unproven high-stakes account)"
    dec = float(american_to_decimal(price))
    if stake * (dec - 1) > MAX_PAYOUT:
        stake = float(np.floor(MAX_PAYOUT / (dec - 1) / 50) * 50)
        note += f" (capped at ${MAX_PAYOUT:,} max payout)"
    return (r.request_id, price, float(stake), round(p, 4), note, r.account_id)


if __name__ == "__main__":
    main()
