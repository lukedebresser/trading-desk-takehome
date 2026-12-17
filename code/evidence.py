"""Evidence: recomputes every number that REPORT.md, the Monday screen or the other scripts
state or use as a constant, so none of them has to be taken on trust.

    python3 code/evidence.py        (also run by run_all.py)  ->  output/evidence.json

 1. books           vig, tick noise, lead/lag between the three reference books, and the
                    regression behind the 90/10/0 fair-price weights in common.BOOK_W
 2. bad_ticks       ticks whose moneyline contradicts their own spread (common.BAD_TICKS)
 3. sigmas          sigma for margin (book ML vs spread consistency) and for totals (season data)
 4. our_price       how our pre-match price is built: weights on A/B/C and on net handle
 5. news_delays     how long our price stayed off fair after each OUT item
 6. linked_accounts the detection behind accounts.GROUPS
 7. acct_7028       luck test for the "recreational running hot" call
 8. prop_model      calibration of player_model on every prop we offered this weekend
"""
import json
from collections import Counter
from common import *

BOOKS = ["BOOK_A", "BOOK_B", "BOOK_C"]


def _grid(o, col, freq="5min"):
    """Each book's latest value of `col` on a regular time grid, per game."""
    frames = []
    for g, d in o.groupby("game_id"):
        grid = pd.date_range(d.ts.min().ceil("1min"), d.ts.max().floor("1min"), freq=freq)
        cols = {}
        for bk, db in d.groupby("book"):
            s = db.set_index("ts")[col]
            s = s[~s.index.duplicated(keep="last")]
            cols[bk] = s.reindex(s.index.union(grid)).ffill().reindex(grid)
        df = pd.DataFrame(cols).dropna()
        df["game_id"] = g
        frames.append(df)
    return pd.concat(frames)


def books():
    o = load("odds")
    o["overround"] = implied(o.ml_home) + implied(o.ml_away)
    clean = o[~o.tick_id.isin(BAD_TICKS)].copy()
    clean["l"] = logit(novig(clean.ml_home, clean.ml_away))
    out = {}
    for bk in BOOKS:
        d = clean[clean.book == bk].sort_values(["game_id", "ts"])
        out[bk] = {"ticks": int((o.book == bk).sum()),
                   "vig_pct": round(float((o[o.book == bk].overround.mean() - 1) * 100), 2),
                   "tick_noise_logit": round(float(d.groupby("game_id").l.diff().std()), 3)}
    for bk in BOOKS:
        out[bk]["noise_vs_A"] = round(out[bk]["tick_noise_logit"] / out["BOOK_A"]["tick_noise_logit"], 1)
    # which book's current price predicts each book's price 60 minutes later?
    D = _grid(clean, "l")
    predict = {}
    for tgt in BOOKS:
        fut = D.groupby("game_id")[tgt].shift(-12)
        m = D.assign(fut=fut).dropna()
        coef = np.linalg.lstsq(m[BOOKS].values, m.fut.values, rcond=None)[0]
        predict[tgt] = dict(zip(BOOKS, np.round(coef, 3).tolist()))
    # lag: shift of BOOK_C (in minutes) that best matches BOOK_A
    D1 = _grid(clean, "l", "1min")
    lag = {}
    for k in [0, 5, 10, 15, 20, 25, 30, 45, 60]:
        c_later = D1.groupby("game_id")["BOOK_C"].shift(-k)
        lag[k] = round(float(((D1.BOOK_A - c_later) ** 2).mean() * 1e4), 1)
    out["future_price_regression"] = predict
    out["A_vs_C_shifted_mse_x1e4"] = lag
    out["C_lag_minutes_best_fit"] = min(lag, key=lag.get)
    out["fair_weights_used"] = BOOK_W
    return out


def bad_ticks():
    o = load("odds")
    p = novig(o.ml_home, o.ml_away)
    bad = o[((p > 0.55) & (o.spread_line > 0)) | ((p < 0.45) & (o.spread_line < 0))]
    return {"ml_contradicts_spread": bad.tick_id.astype(int).tolist(),
            "matches_common_BAD_TICKS": set(bad.tick_id) == BAD_TICKS,
            "detail": bad[["tick_id", "ts", "book", "game_id", "ml_home", "ml_away", "spread_line"]]
            .astype(str).to_dict("records")}


def sigmas():
    o = load("odds")
    a = o[(o.book == "BOOK_A") & ~o.tick_id.isin(BAD_TICKS)]
    pw = novig(a.ml_home, a.ml_away)
    pc = novig(a.spread_home, a.spread_away)
    fit = {}
    for s in np.arange(12, 22.5, 0.5):
        mu = -a.spread_line + s * norm.ppf(pc)
        fit[float(s)] = round(float(np.mean((norm.cdf(mu / s) - pw) ** 2) * 1e4), 3)
    pl = load("players")
    sg = pd.read_csv(f"{DATA}/season_games.csv")
    pts = pl.groupby(["game_id", "team"]).pts.sum()
    sg["hs"] = [pts[(g, t)] for g, t in zip(sg.game_id, sg.home)]
    sg["as_"] = [pts[(g, t)] for g, t in zip(sg.game_id, sg.away)]
    teams = sorted(set(sg.home) | set(sg.away))
    idx = {t: i for i, t in enumerate(teams)}

    def resid_sd(y, sign):
        X = np.zeros((len(sg), len(teams) + 1))
        X[:, -1] = 1
        for k, (h, w) in enumerate(zip(sg.home, sg.away)):
            X[k, idx[h]] += 1
            X[k, idx[w]] += sign
        c = np.linalg.lstsq(X, y, rcond=None)[0]
        return float(np.std(y - X @ c, ddof=len(teams) + 1))

    return {"margin_sigma_fit_A_ml_vs_spread": {"best": min(fit, key=fit.get), "mse_x1e4_by_sigma": fit},
            "margin_resid_sd_team_ratings_removed": round(resid_sd(sg.hs - sg.as_, -1), 2),
            "total_resid_sd_team_levels_removed": round(resid_sd(sg.hs + sg.as_, +1), 2),
            "total_raw_sd": round(float((sg.hs + sg.as_).std()), 2),
            "used": {"SIGMA_MARGIN": SIGMA_MARGIN, "SIGMA_TOTAL": SIGMA_TOTAL}}


def our_price():
    o = load("odds")
    o["l"] = logit(novig(o.ml_home, o.ml_away))
    op = load("our_prices")
    op = op[op.phase == "pre"].copy()
    op["lo"] = logit(novig(op.ml_home, op.ml_away))
    for bk in BOOKS:
        ob = o[o.book == bk][["ts", "game_id", "l"]].rename(columns={"l": bk}).sort_values("ts")
        op = pd.merge_asof(op.sort_values("ts"), ob, on="ts", by="game_id")
    b = load("bets")
    b = b[(b.market == "ml") & (b.phase == "pre")].copy()
    b["signed"] = np.where(b.selection == "home", 1, -1) * b.stake
    b = b.sort_values("ts")
    b["net_home_handle"] = b.groupby("game_id").signed.cumsum()
    op = pd.merge_asof(op.sort_values("ts"), b[["ts", "game_id", "net_home_handle"]], on="ts", by="game_id")
    op["net_home_handle"] = op.net_home_handle.fillna(0)
    d = op.dropna(subset=BOOKS)
    X = np.c_[d[BOOKS].values, d.net_home_handle / 10_000, np.ones(len(d))]
    c = np.linalg.lstsq(X, d.lo, rcond=None)[0]
    return {"n_price_changes": int(len(d)),
            "weights": dict(zip(BOOKS, np.round(c[:3], 3).tolist())),
            "logit_move_per_10k_net_handle": round(float(c[3]), 4),
            "residual_sd_logit": round(float((d.lo - X @ c).std()), 4)}


def news_delays():
    news = load("news")
    mins = load("players").groupby("player_id").minutes.mean()
    news = news[news.headline.str.contains("OUT") & (news.player_id.map(mins) >= 25)]
    o = load("odds")
    op = load("our_prices")
    op = op[op.phase == "pre"].copy()
    op["p"] = novig(op.ml_home, op.ml_away)
    tl = pd.read_csv(f"{OUT}/fair_timeline.csv")
    tl["ts"] = pd.to_datetime(tl.ts, utc=True, format="ISO8601")
    m = pd.merge_asof(op.sort_values("ts"), tl.sort_values("ts"), on="ts", by="game_id")
    m["gap_pts"] = (m.p - m.p_home) * 100
    m["gap_logit"] = (logit(m.p) - logit(m.p_home)).abs()
    tip = load("schedule").set_index("game_id").tip
    out = []
    for n in news.itertuples():
        a_first = o[(o.book == "BOOK_A") & (o.game_id == n.game_id) & (o.ts > n.ts)].ts.min()
        d = m[(m.game_id == n.game_id) & (m.ts >= n.ts)].copy()
        d["dur"] = (d.ts.shift(-1).fillna(tip[n.game_id]) - d.ts).dt.total_seconds() / 60
        after = d[d.ts >= a_first]
        ok = after[after.gap_logit < 0.05]
        caught_up = ok.ts.iloc[0] if len(ok) else tip[n.game_id]
        out.append({"game_id": n.game_id, "player": n.player, "news_ts": str(n.ts),
                    "book_a_first_move_s": round((a_first - n.ts).total_seconds()),
                    "max_gap_pts": round(float(d.gap_pts.abs().max()), 1),
                    "minutes_over_3pts_off": round(float(d[d.gap_pts.abs() > 3].dur.sum()), 1),
                    "minutes_until_back_within_~1pt": round((caught_up - n.ts).total_seconds() / 60),
                    "caught_up_before_tip": bool(len(ok))})
    return out


def linked_accounts(window_s=60):
    """Linked accounts need two kinds of evidence, not one:
      identity + timing : same region, opened within 7 days of each other, and 3+ pre-match bets on
                          the same game/market/side within `window_s` seconds, both at near-max size
                          (40%+ of their max bet) -- season + weekend
      behaviour + timing: the same unusual pattern -- repeated live bets just before a score hit our feed
                          (courtsiding), or betting almost only correlated SGPs -- plus overlapping games
    Timing alone is not enough: live bets bunch around scoring plays, and sharp accounts pile onto the
    same stale price within seconds without being one customer. Those pairs are listed, not grouped."""
    from accounts import GROUPS
    b = load("bets")
    h = load("account_history")
    cols = ["account_id", "ts", "game_id", "market", "selection", "stake"]
    allb = pd.concat([b[b.phase == "pre"][cols], h[h.market != "live_ml"][cols]]).sort_values("ts")
    accts = load("accounts").set_index("account_id")
    allb["big"] = allb.stake >= 0.4 * allb.account_id.map(accts.max_bet)
    pairs, big_pairs = Counter(), Counter()
    for _, d in allb.groupby(["game_id", "market", "selection"]):
        t = d.ts.values.astype("int64") / 1e9
        acc = d.account_id.values
        big = d.big.values
        for i in range(len(d)):
            j = i + 1
            while j < len(d) and t[j] - t[i] <= window_s:
                if acc[i] != acc[j]:
                    key = tuple(sorted((acc[i], acc[j])))
                    pairs[key] += 1
                    big_pairs[key] += int(big[i] and big[j])
                j += 1
    accts["signup_date"] = pd.to_datetime(accts.signup_date)
    pr = pd.DataFrame([(x, y, k, big_pairs[(x, y)]) for (x, y), k in pairs.items()],
                      columns=["a", "b", "together", "together_near_max"])
    pr["same_region"] = accts.region[pr.a].values == accts.region[pr.b].values
    pr["signup_gap_days"] = (accts.signup_date[pr.a].values - accts.signup_date[pr.b].values).astype("timedelta64[D]").astype(int)
    pr["signup_gap_days"] = pr.signup_gap_days.abs()
    linked = pr[(pr.together_near_max >= 3) & pr.same_region & (pr.signup_gap_days <= 7)]
    comp = {}
    for x, y in zip(linked.a, linked.b):
        merged = comp.get(x, {x}) | comp.get(y, {y})
        for z in merged:
            comp[z] = merged
    identity_groups = {frozenset(c) for c in comp.values() if len(c) >= 2}
    # behaviour groups
    bad = pd.read_csv(f"{OUT}/bad_bets_detail.csv")
    court = bad[bad.cause.str.startswith("live bet")].groupby("account_id").size()
    court_group = frozenset(court[court >= 3].index)
    sv = pd.read_csv(f"{OUT}/sgp_valued.csv")
    sgp_share = b.groupby("account_id").market.apply(lambda m: (m == "sgp").mean())
    s = sv.groupby("account_id").agg(n=("ev", "size"), ev=("ev", "mean"))
    sgp_group = frozenset(a for a in s[(s.n >= 5) & (s.ev > 0.05)].index if sgp_share[a] >= 0.8)
    games = b.groupby("account_id").game_id.apply(set)
    behaviour = {}
    for name, g in [("courtside", court_group), ("correlated_sgp", sgp_group)]:
        shared = set.intersection(*[games[a] for a in g]) if len(g) >= 2 else set()
        behaviour[name] = {"members": sorted(g), "games_in_common": sorted(shared)}
    detected = identity_groups | {court_group, sgp_group}
    configured = {frozenset(v) for v in GROUPS.values()}
    timing_only = pr[(pr.together >= 4) & ~(pr.same_region & (pr.signup_gap_days <= 7))]
    return {"window_s": window_s, "pre_match_bets_scanned": int(len(allb)),
            "identity_groups": [{"members": sorted(g), "region": accts.region[sorted(g)[0]],
                                 "signups": sorted(accts.signup_date[sorted(g)].dt.strftime("%Y-%m-%d"))}
                                for g in identity_groups],
            "identity_pairs": linked.sort_values("together", ascending=False).to_dict("records"),
            "behaviour_groups": behaviour,
            "timing_only_pairs_not_grouped": timing_only.sort_values("together", ascending=False)
            .head(10).to_dict("records"),
            "detected_equals_accounts_GROUPS": detected == configured}


def acct_7028():
    h = load("account_history")
    x = h[(h.account_id == "acct_7028")]
    single = x[x.closing_odds.notna()].copy()
    single["p"] = implied(single.closing_odds) / 1.05
    dec = american_to_decimal(single.odds_taken)
    mu = float((single.stake * (single.p * dec - 1)).sum())
    sd = float(np.sqrt((single.stake ** 2 * dec ** 2 * single.p * (1 - single.p)).sum()))
    act = float(-single.book_pnl.sum())
    bv = pd.read_csv(f"{OUT}/bets_valued.csv")
    w = bv[(bv.account_id == "acct_7028") & bv.p_fair.notna()]
    wdec = american_to_decimal(w.price)
    wmu = float((w.stake * (w.p_fair * wdec - 1)).sum())
    wsd = float(np.sqrt((w.stake ** 2 * wdec ** 2 * w.p_fair * (1 - w.p_fair)).sum()))
    wact = float(-w.book_pnl.sum())
    return {"season_customer_pnl_all_bets": round(float(-x.book_pnl.sum())),
            "season_singles": {"n": int(len(single)), "expected": round(mu), "actual": round(act),
                               "z": round((act - mu) / sd, 2)},
            "weekend_pre_singles": {"n": int(len(w)), "expected": round(wmu), "actual": round(wact),
                                    "z": round((wact - wmu) / wsd, 2)},
            "weekend_customer_pnl_all_bets": round(float(-load("bets").query("account_id == 'acct_7028'").book_pnl.sum()))}


def prop_model():
    from player_model import projection, p_over
    props = pd.read_csv(f"{DATA}/our_props.csv")
    bx = pd.read_csv(f"{DATA}/box_scores.csv")
    sched = load("schedule").set_index("game_id")
    tl = pd.read_csv(f"{OUT}/fair_timeline.csv")
    tl["ts"] = pd.to_datetime(tl.ts, utc=True, format="ISO8601")
    m = props.merge(bx[["game_id", "player_id", "pts", "reb", "ast", "status"]], on=["game_id", "player_id"])
    m = m[m.status != "DNP"]
    po, y = [], []
    for r in m.itertuples():
        t = sched.loc[r.game_id, "tip"] - pd.Timedelta("1min")
        pj = projection(r.player_id, r.game_id, t)
        if pj is None:
            continue
        f = tl[(tl.game_id == r.game_id) & (tl.ts <= t)].iloc[-1]
        home = pj["team"] == sched.loc[r.game_id, "home"]
        tp = (f.fair_total - f.fair_spread) / 2 if home else (f.fair_total + f.fair_spread) / 2
        pj = projection(r.player_id, r.game_id, t, tp)
        po.append(p_over(pj["proj"][r.stat], pj["disp"][r.stat], r.line))
        y.append(getattr(r, r.stat) > r.line)
    po, y = np.array(po), np.array(y, dtype=float)
    buckets = []
    for lo, hi in [(0, .4), (.4, .47), (.47, .53), (.53, .6), (.6, 1)]:
        k = (po > lo) & (po <= hi)
        buckets.append({"p_over": f"{lo}-{hi}", "n": int(k.sum()),
                        "predicted": round(float(po[k].mean()), 3), "actual": round(float(y[k].mean()), 3)})
    return {"n_props": int(len(y)), "predicted_over_rate": round(float(po.mean()), 3),
            "actual_over_rate": round(float(y.mean()), 3),
            "log_loss_model": round(float(-np.mean(y * np.log(po) + (1 - y) * np.log(1 - po))), 4),
            "log_loss_coin_flip": round(float(np.log(2)), 4), "buckets": buckets}


if __name__ == "__main__":
    ev = {"books": books(), "bad_ticks": bad_ticks(), "sigmas": sigmas(), "our_price": our_price(),
          "news_delays": news_delays(), "linked_accounts": linked_accounts(), "acct_7028": acct_7028(),
          "prop_model": prop_model()}
    json.dump(ev, open(f"{OUT}/evidence.json", "w"), indent=1, default=str)
    print(json.dumps(ev, indent=1, default=str)[:6000])
