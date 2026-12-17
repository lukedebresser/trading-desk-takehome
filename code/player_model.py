"""Player prop model.

Projection for a player in a game = season per-minute rate x projected minutes.
Minutes: season average, rescaled so the active roster fills 240 minutes when
teammates are ruled OUT (the sim redistributes minutes: HFD without Omar Fitzroy
and PRO without Felix Jessup both played exactly 240 with the rest of the roster).
Points also scale with the game's expected team score vs the team's season average.
Distribution: negative binomial with the player's own variance/mean ratio (counts are
close to Poisson in this league: median var/mean pts 1.12, reb 1.04, ast 0.97).
"""
import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson
from common import *

_pl = load("players")
_rates = _pl.groupby(["player_id", "team"]).agg(
    minutes=("minutes", "mean"), pts=("pts", "mean"), reb=("reb", "mean"), ast=("ast", "mean"),
    pts_var=("pts", "var"), reb_var=("reb", "var"), ast_var=("ast", "var"), player=("player", "first"),
).reset_index()
_team_pts = _pl.groupby(["game_id", "team"]).pts.sum().groupby("team").mean()
_news = load("news")


def outs_known(game_id, ts):
    """Players ruled OUT for this game in news published before ts."""
    n = _news[(_news.game_id == game_id) & (_news.ts <= ts)]
    n = n[n.headline.str.contains("OUT|will miss", regex=True)]
    return set(n.player_id)


def projection(player_id, game_id, ts, exp_team_pts=None):
    me = _rates[_rates.player_id == player_id].iloc[0]
    team = me.team
    roster = _rates[_rates.team == team]
    out = outs_known(game_id, ts)
    if player_id in out:
        return None
    active = roster[~roster.player_id.isin(out)]
    scale_min = 240.0 / active.minutes.sum() if out else 1.0
    mins = me.minutes * scale_min
    proj = {s: me[s] / me.minutes * mins for s in ("pts", "reb", "ast")}
    if exp_team_pts is not None:
        proj["pts"] *= exp_team_pts / _team_pts[team]
    disp = {s: max(1.0, me[s + "_var"] / me[s]) for s in ("pts", "reb", "ast")}
    return dict(team=team, minutes=mins, proj=proj, disp=disp, out=out)


def p_over(mean, disp, line):
    k = int(np.floor(line))  # P(X > line) = 1 - P(X <= k)
    if disp <= 1.0001:
        return float(1 - poisson.cdf(k, mean))
    # NB with var = disp * mean: n = mean/(disp-1), p = 1/disp
    n = mean / (disp - 1)
    return float(1 - nbinom.cdf(k, n, 1 / disp))


def sample(mean, disp, u):
    """Quantile transform of uniforms u into counts (for the SGP copula)."""
    if disp <= 1.0001:
        return poisson.ppf(u, mean)
    n = mean / (disp - 1)
    return nbinom.ppf(u, n, 1 / disp)
