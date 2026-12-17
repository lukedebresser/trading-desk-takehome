"""Part 2: bets we should not have taken (at that price / size), grouped by cause.

Every test uses only what we could see at the time of the bet:
  - our fair price at bet time (fair timeline built from reference ticks up to then),
  - news already published, our own feed events already received.
"""
import numpy as np
import pandas as pd
from common import *

CORE_EDGE = 0.02    # bettor edge vs our fair at bet time; below ~2% it is inside our own fair-line error
PROP_EDGE = 0.10
SGP_EDGE = 0.05
COURTSIDE_S = 10    # live bet placed this close before a score hit our feed


def news_windows():
    """For every OUT news item: from publication until our pre-match ML price was back
    within 0.05 logit of fair (or tip). Returns list of (game, team, player, start, end)."""
    news = load("news")
    news = news[news.headline.str.contains("OUT")]
    mins = load("players").groupby("player_id").minutes.mean()
    news = news[news.player_id.map(mins) >= 25]  # rotation players only; bench rest days barely move prices
    op = load("our_prices")
    op = op[op.phase == "pre"].copy()
    op["l"] = logit(novig(op.ml_home, op.ml_away))
    tl = pd.read_csv(f"{OUT}/fair_timeline.csv")
    tl["ts"] = pd.to_datetime(tl.ts, utc=True, format="ISO8601")
    sched = load("schedule").set_index("game_id")
    m = pd.merge_asof(op.sort_values("ts"), tl.sort_values("ts"), on="ts", by="game_id")
    m["gap"] = (m.l - logit(m.p_home)).abs()
    odds = load("odds")
    a_ticks = odds[odds.book == "BOOK_A"]
    out = []
    for n in news.itertuples():
        # the market (BOOK_A) re-prices a few minutes after the news; the news itself is public at n.ts
        a_first = a_ticks[(a_ticks.game_id == n.game_id) & (a_ticks.ts > n.ts)].ts.min()
        d = m[(m.game_id == n.game_id) & (m.ts >= a_first)]
        ok = d[d.gap < 0.05]
        end = ok.ts.iloc[0] if len(ok) else sched.loc[n.game_id, "tip"]
        post = tl[(tl.game_id == n.game_id) & (tl.ts >= a_first)].iloc[0]
        out.append((n.game_id, n.team, n.player, n.ts, end, sched.loc[n.game_id, "tip"], a_first,
                    post.p_home, post.fair_spread, post.fair_total))
    return pd.DataFrame(out, columns=["game_id", "team", "player", "start", "end", "tip", "market_moved",
                                      "post_p", "post_fs", "post_ft"])


def gap_driver(bv):
    """Which reference book pulled our (equal-weight) price away from fair."""
    o = load("odds")
    o = o[~o.tick_id.isin(BAD_TICKS)]
    o["l"] = logit(novig(o.ml_home, o.ml_away))
    res = bv.copy()
    for bk in ["BOOK_A", "BOOK_B", "BOOK_C"]:
        ob = o[o.book == bk][["ts", "game_id", "l"]].rename(columns={"l": bk, "ts": "ts_" + bk}).sort_values("ts_" + bk)
        res = pd.merge_asof(res.sort_values("ts"), ob, left_on="ts", right_on="ts_" + bk, by="game_id")
    res["devB"] = (res.BOOK_B - res.BOOK_A).abs()
    res["devC"] = (res.BOOK_C - res.BOOK_A).abs()
    res["ageC_min"] = (res.ts - res.ts_BOOK_C).dt.total_seconds() / 60
    return res


def main():
    bv = pd.read_csv(f"{OUT}/bets_valued.csv")
    bv["ts"] = pd.to_datetime(bv.ts, utc=True, format="ISO8601")
    props = pd.read_csv(f"{OUT}/props_valued.csv"); props["ts"] = pd.to_datetime(props.ts, utc=True, format="ISO8601")
    sgp = pd.read_csv(f"{OUT}/sgp_valued.csv")
    nw = news_windows()
    sched = load("schedule").set_index("game_id")
    pl = load("players")
    team_of = pl.groupby("player_id").team.first()
    rows = []

    # 1) core pre-match markets
    from bet_value import side_prob
    core = bv[(bv.phase == "pre") & bv.market.isin(["ml", "spread", "total"])].copy()
    # Inside a news window the news is already public, so judge the bet against the post-news
    # fair price (first BOOK_A tick after the news), not the books that had not moved yet.
    core["p_used"] = core.p_fair
    core["news_note"] = ""
    for w in nw.itertuples():
        k = (core.game_id == w.game_id) & (core.ts >= w.start) & (core.ts <= w.end)
        for i in core[k].index:
            r = core.loc[i]
            p = side_prob(r.market, r.selection, r.line, w.post_p, w.post_fs, w.post_ft)
            if p * r.dec - 1 > r.ev_time:
                core.loc[i, ["ev_time", "p_used"]] = [p * r.dec - 1, p]
            core.loc[i, "news_note"] = f"{w.player} OUT published {w.start:%H:%M:%S} UTC; "
    core = gap_driver(core)
    for r in core[core.ev_time > CORE_EDGE].itertuples():
        cause = None
        if r.game_id == "g09" and pd.Timestamp("2026-11-21T18:48:00Z") <= r.ts <= pd.Timestamp("2026-11-21T18:51:01Z"):
            cause = "bad feed tick: BOOK_B g09 moneyline sides swapped 18:48-18:50"
        else:
            for w in nw.itertuples():
                if r.game_id == w.game_id and w.start <= r.ts <= w.end:
                    cause = f"stale price after news: {w.player} OUT ({w.start:%H:%M}), our price {int((w.end - w.start).total_seconds() // 60)} min late"
        if cause is None:
            if r.devC >= r.devB:
                cause = "lagging BOOK_C pulled our equal-weight price off fair"
            else:
                cause = "noisy BOOK_B tick pulled our equal-weight price off fair"
        if cause.startswith("bad feed"):
            known = "BOOK_B ticks 4077/4080/4082 had home -310 on the ML but home +10.5 on the spread; fair {fair}, we offered {price}"
        elif cause.startswith("stale price after news"):
            known = r.news_note + "market fair price {fair}, we offered {price}"
        else:
            known = "fair price from reference ticks up to the bet: {fair}; we offered {price}"
        rows.append((r.bet_id, cause, r.ev_time, r.stake, r.p_used, known))

    # 2) live courtsiding: bet seconds before a score reached our feed
    ev = load("game_events")
    sc = ev[ev.event == "score"][["ts", "game_id", "team"]].rename(columns={"ts": "ev_ts"}).sort_values("ev_ts")
    lb = load("bets")
    lb = lb[lb.phase == "live"].merge(sched[["home", "away"]], left_on="game_id", right_index=True)
    lb["team_bet"] = np.where(lb.selection == "home", lb.home, lb.away)
    lb = pd.merge_asof(lb.sort_values("ts"), sc, left_on="ts", right_on="ev_ts", by="game_id", direction="forward")
    lb["dt"] = (lb.ev_ts - lb.ts).dt.total_seconds()
    fast = lb[(lb.dt < COURTSIDE_S) & (lb.team == lb.team_bet)]
    # only accounts that do it repeatedly (pattern, not one lucky timing)
    rep = fast.groupby("account_id").size()
    rep_n = rep[rep >= 3]
    rep = rep_n.index
    for r in fast[fast.account_id.isin(rep)].itertuples():
        rows.append((r.bet_id, f"live bet {r.dt:.1f}s before score reached our feed (feed latency / courtsiding)", np.nan, r.stake,
                     np.nan, f"the score reached our feed {r.dt:.1f}s after the bet; this account did it {rep_n[r.account_id]} times"))

    # 3) props: never re-priced after news; also lines = season mean at flat -115
    for r in props.itertuples():
        team = team_of[r.player_id]
        hit = nw[(nw.game_id == r.game_id) & (nw.team == team) & (nw.start <= r.ts)]
        if len(hit) and r.ev > 0.03:
            rows.append((r.bet_id, f"stale prop after news: teammate {hit.player.iloc[0]} OUT, prop never re-priced", r.ev, r.stake,
                         r.p_fair, f"{hit.player.iloc[0]} OUT published {hit.start.iloc[0]:%H:%M:%S} UTC; projection with his minutes re-spread: fair {{fair}}, we offered {{price}}"))
        elif r.ev > PROP_EDGE:
            rows.append((r.bet_id, "mispriced prop: line set at season mean with flat -115, ignores skew/discreteness", r.ev, r.stake,
                         r.p_fair, "season per-minute rates and projected minutes: fair {fair}; we offered {price}"))

    # 4) SGPs priced as product of legs x 0.90
    for r in sgp[sgp.ev > SGP_EDGE].itertuples():
        rows.append((r.bet_id, f"SGP priced as independent legs; correlated legs (true/indep prob x{r.corr_ratio:.2f})", r.ev, r.stake,
                     r.p_joint, f"legs priced alone: {r.p_indep:.1%}; together with season correlations: fair {{fair}}; we offered {{price}}"))

    out = pd.DataFrame(rows, columns=["bet_id", "cause", "edge", "stake", "fair_prob_at_time", "what_we_knew"]).drop_duplicates("bet_id")
    b = load("bets")[["bet_id", "ts", "account_id", "game_id", "market", "selection", "line", "price", "book_pnl"]]
    full = out.merge(b, on="bet_id").sort_values("ts")
    # Per-bet evidence: what we offered vs. the fair price we could have known when the bet came in.
    full["fair_odds_at_time"] = [int(round(float(prob_to_american(p)))) if pd.notna(p) else None
                                 for p in full.fair_prob_at_time]
    fmt = lambda a: "n/a" if pd.isna(a) else (f"+{int(a)}" if a > 0 else f"{int(a)}")
    full["what_we_knew"] = [k.replace("{fair}", fmt(f)).replace("{price}", fmt(pr))
                            for k, f, pr in zip(full.what_we_knew, full.fair_odds_at_time, full.price)]
    full["fair_odds_at_time"] = full.fair_odds_at_time.astype("Int64")
    full["fair_prob_at_time"] = full.fair_prob_at_time.round(4)
    full["edge"] = full.edge.round(4)
    full = full[["bet_id", "ts", "account_id", "game_id", "market", "selection", "line", "price", "fair_odds_at_time",
                 "fair_prob_at_time", "edge", "stake", "book_pnl", "cause", "what_we_knew"]]
    full.to_csv(f"{OUT}/bad_bets_detail.csv", index=False)
    full[["bet_id", "cause"]].to_csv(f"{ANS}/bad_bets.csv", index=False)
    full["group"] = full.cause.str.split(":").str[0].str.replace(r" \d.*", "", regex=True)
    full["group"] = np.where(full.cause.str.startswith("live bet"), "live courtsiding", full.group)
    full["group"] = np.where(full.cause.str.startswith("SGP"), "SGP correlation", full.group)
    pd.set_option("display.width", 250)
    print(full.groupby("group").agg(n=("bet_id", "size"), stake=("stake", "sum"), pnl=("book_pnl", "sum"),
                                    exp_cost=("edge", lambda e: (e * full.loc[e.index, "stake"]).sum())).round(0))
    print(len(full), "bad bets; book pnl on them", full.book_pnl.sum().round(0))
    print(nw)


if __name__ == "__main__":
    main()
