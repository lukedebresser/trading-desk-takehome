"""SGP pricing with a Gaussian copula.

Each leg is an event {latent z > threshold}. Thresholds are set so each leg keeps
its own fair marginal probability (game lines from the fair timeline, props from
player_model). Latents are linked through two game factors:
  zM = home margin, zT = game total (|corr| ~0.02 in season data, treated as independent)
  player stat latent = a*zM_team + b*zT + noise
a and b are pooled season correlations by stat and player tier (see REPORT.md).
Same-player pts/ast share 0.10 extra correlation; teammates ~0 (season data).
"""
import numpy as np
import pandas as pd
from scipy.stats import norm
from common import *
from player_model import projection, p_over, _rates

LOAD = {  # (corr with own-team margin, corr with total) by stat, tier
    ("pts", "star"): (0.30, 0.32), ("pts", "mid"): (0.26, 0.28), ("pts", "bench"): (0.14, 0.19),
    ("ast", "star"): (0.18, 0.18), ("ast", "mid"): (0.09, 0.11), ("ast", "bench"): (0.08, 0.07),
    ("reb", "star"): (0.0, 0.0), ("reb", "mid"): (0.0, 0.0), ("reb", "bench"): (0.0, 0.0),
}
N = 400_000
_rng = np.random.default_rng(7)
_Z = _rng.standard_normal((N, 2))  # zM, zT shared draws


def tier(pid):
    p = _rates[_rates.player_id == pid].pts.iloc[0]
    return "star" if p >= 18 else "mid" if p >= 10 else "bench"


def leg_prob(leg, fair, sched_row, ts):
    """Fair marginal prob of one leg + its latent loading (on zM, zT) and a player key."""
    from bet_value import side_prob
    if leg.market in ("ml", "spread", "total"):
        p = side_prob(leg.market, leg.selection, leg.line, fair.p_home, fair.fair_spread, fair.fair_total)
        if leg.market == "total":
            load = (0.0, 1.0 if leg.selection == "over" else -1.0)
        else:
            load = (1.0 if leg.selection == "home" else -1.0, 0.0)
        return p, load, None
    home = sched_row.home
    pj0 = projection(leg.player_id, sched_row.name, ts)
    if pj0 is None:
        return np.nan, (0, 0), None
    team = pj0["team"]
    tp = (fair.fair_total - fair.fair_spread) / 2 if team == home else (fair.fair_total + fair.fair_spread) / 2
    pj = projection(leg.player_id, sched_row.name, ts, tp)
    po = p_over(pj["proj"][leg.stat], pj["disp"][leg.stat], leg.line)
    a, b = LOAD[(leg.stat, tier(leg.player_id))]
    sgn_team = 1.0 if team == home else -1.0
    sgn_side = 1.0 if leg.selection == "over" else -1.0
    p = po if leg.selection == "over" else 1 - po
    return p, (sgn_side * a * sgn_team, sgn_side * b), (leg.player_id, leg.stat, sgn_side)


def joint_prob(probs, loads, keys):
    probs = np.asarray(probs)
    if np.any(~np.isfinite(probs)):
        return np.nan
    hit = np.ones(N, dtype=bool)
    shared_player = {}
    for p, (a, b), key in zip(probs, loads, keys):
        resid = max(1e-9, 1 - a * a - b * b)
        e = _rng.standard_normal(N)
        if key is not None:  # same-player pts/ast link
            pid, stat, s = key
            if pid in shared_player and stat in ("pts", "ast"):
                prev_e, prev_s = shared_player[pid]
                e = 0.10 * prev_s * s * prev_e + np.sqrt(1 - 0.01) * e
            shared_player.setdefault(pid, (e, s))
        z = a * _Z[:, 0] + b * _Z[:, 1] + np.sqrt(resid) * e
        thr = norm.ppf(1 - p)
        hit &= z > thr
    return hit.mean()


def price_parlay(legs, game_id, ts, tl, sched):
    fair = tl[(tl.game_id == game_id) & (tl.ts <= ts)].iloc[-1]
    srow = sched.loc[game_id]
    out = [leg_prob(l, fair, srow, ts) for l in legs.itertuples()]
    probs = [o[0] for o in out]
    jp = joint_prob(probs, [o[1] for o in out], [o[2] for o in out])
    return jp, float(np.prod(probs))
