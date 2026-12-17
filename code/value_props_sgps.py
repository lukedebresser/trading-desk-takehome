"""Value this weekend's prop and SGP bets at the moment they were placed.

props -> output/props_valued.csv  (player_model projection, using only news published before the bet)
SGPs  -> output/sgp_valued.csv    (sgp_model copula joint probability vs. independent-legs probability)
"""
from common import *
from player_model import projection, p_over
from sgp_model import price_parlay


def load_timeline():
    tl = pd.read_csv(f"{OUT}/fair_timeline.csv")
    tl["ts"] = pd.to_datetime(tl.ts, utc=True, format="ISO8601")
    return tl


def expected_team_points(tl, sched, game_id, ts, team):
    f = tl[(tl.game_id == game_id) & (tl.ts <= ts)].iloc[-1]
    home_pts = (f.fair_total - f.fair_spread) / 2
    away_pts = (f.fair_total + f.fair_spread) / 2
    return home_pts if sched.loc[game_id, "home"] == team else away_pts


def value_props(bets, tl, sched):
    pr = bets[bets.market == "prop"].copy()
    probs = []
    for r in pr.itertuples():
        team = projection(r.player_id, r.game_id, r.ts)["team"]
        pj = projection(r.player_id, r.game_id, r.ts, expected_team_points(tl, sched, r.game_id, r.ts, team))
        po = p_over(pj["proj"][r.stat], pj["disp"][r.stat], r.line)
        probs.append(po if r.selection == "over" else 1 - po)
    pr["p_fair"] = probs
    pr["ev"] = pr.p_fair * american_to_decimal(pr.price) - 1
    pr["won"] = pr.result == "win"
    return pr


def value_sgps(bets, tl, sched):
    legs = pd.read_csv(f"{DATA}/bet_legs.csv")
    rows = []
    for r in bets[bets.market == "sgp"].itertuples():
        p_joint, p_indep = price_parlay(legs[legs.bet_id == r.bet_id], r.game_id, r.ts, tl, sched)
        rows.append((r.bet_id, p_joint, p_indep))
    d = pd.DataFrame(rows, columns=["bet_id", "p_joint", "p_indep"]).merge(bets)
    d["ev"] = d.p_joint * american_to_decimal(d.price) - 1
    d["corr_ratio"] = d.p_joint / d.p_indep
    return d


if __name__ == "__main__":
    bets = load("bets")
    tl = load_timeline()
    sched = load("schedule").set_index("game_id")
    value_props(bets, tl, sched).to_csv(f"{OUT}/props_valued.csv", index=False)
    value_sgps(bets, tl, sched).to_csv(f"{OUT}/sgp_valued.csv", index=False)
