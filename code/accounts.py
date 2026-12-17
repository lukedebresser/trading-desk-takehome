"""Part 3: account scoring.

Skill is measured by closing-line value (CLV), not by results:
  history  : CLV vs our closing price (de-vigged by our overround) for every
             pre-match single in account_history (thousands of bets, ~30 per account).
  weekend  : edge vs our fair price at the time of the bet (bets_valued, props, SGP model).
A bettor who wins without beating the close is lucky; one who beats the close
consistently is sharp, whatever the result.
"""
import numpy as np
import pandas as pd
from common import *

OVR = {"ml": 1.05, "spread": 1.05, "total": 1.05, "prop": 2 * 115 / 215}


def history_clv():
    h = load("account_history")
    h = h[h.closing_odds.notna() & h.market.isin(list(OVR))].copy()
    h["p_close"] = implied(h.closing_odds) / h.market.map(OVR)
    h["clv"] = h.p_close * american_to_decimal(h.odds_taken) - 1
    g = h.groupby("account_id")
    s = g.agg(h_n=("clv", "size"), h_clv=("clv", "mean"), h_clv_sd=("clv", "std"),
              h_stake=("stake", "sum"), h_pnl=("book_pnl", "sum"))
    s["h_t"] = s.h_clv / (s.h_clv_sd / np.sqrt(s.h_n))
    s["h_roi"] = -s.h_pnl / s.h_stake
    all_h = load("account_history").groupby("account_id").agg(h_all_n=("stake", "size"),
                                                              h_avg_stake=("stake", "mean"))
    return s.join(all_h, how="outer")


def weekend_edge():
    bv = pd.read_csv(f"{OUT}/bets_valued.csv")
    core = bv[(bv.phase == "pre") & bv.market.isin(["ml", "spread", "total"])][["bet_id", "ev_time"]]
    pr = pd.read_csv(f"{OUT}/props_valued.csv")[["bet_id", "ev"]].rename(columns={"ev": "ev_time"})
    sg = pd.read_csv(f"{OUT}/sgp_valued.csv")[["bet_id", "ev"]].rename(columns={"ev": "ev_time"})
    ev = pd.concat([core, pr, sg])
    b = load("bets").merge(ev, on="bet_id", how="left")
    b["w_ev_usd"] = b.ev_time * b.stake
    g = b.groupby("account_id")
    return g.agg(w_n=("bet_id", "size"), w_stake=("stake", "sum"), w_pnl=("book_pnl", "sum"),
                 w_ev=("ev_time", "mean"), w_ev_usd=("w_ev_usd", "sum"), w_max_stake=("stake", "max"))


# Found by evidence.py -> linked_accounts(), which re-detects these from the raw bets on every run
# and reports whether the detection still matches this list.
GROUPS = {
    # 6 NJ accounts opened 9-12 Aug 2026; place the same bet within ~25s at near-max size
    # (g17 home +4.5 and g16 over 221.5 this weekend) = one bettor splitting stakes past our limit.
    "G1_NJ_RING": ["acct_6604", "acct_5967", "acct_5172", "acct_1412", "acct_5257", "acct_5855"],
    # Live bets 2-7s before a score reaches our feed, same games, alternating (14 shared 30s windows).
    "G2_COURTSIDE": ["acct_3556", "acct_5027"],
    # SGP-only, same correlated structures (star pts over + team ML / game over), alternating
    # requests R031-R040 on the same n02 parlay.
    "G3_SGP_CORR": ["acct_1661", "acct_9533"],
}


def classify(s, bad):
    s = s.join(bad.rename("bad_n")).fillna({"bad_n": 0})
    reasons = {}
    for acct, r in s.iterrows():
        why = []
        if r.h_n >= 10 and r.h_clv >= -0.01 and r.h_avg_stake >= 1000:
            why.append(f"beats our close: CLV {r.h_clv:+.1%} over {int(r.h_n)} bets (recs average -6%)")
        is_rec = r.h_n >= 10 and r.h_clv <= -0.04
        if r.bad_n >= 2 and not is_rec and r.w_stake / r.w_n >= 300:
            why.append(f"{int(r.bad_n)} bets at prices we should not have offered this weekend")
        if r.w_n >= 4 and r.w_ev >= 0.03 and r.w_stake / r.w_n >= 500:
            why.append(f"weekend edge vs fair at bet time {r.w_ev:+.1%} on ${r.w_stake:,.0f}")
        if r.signup_date >= "2026-09-24" and r.h_avg_stake >= 1000 and (r.h_clv > 0 or r.w_ev > 0):
            why.append(f"new account (opened {r.signup_date}) betting ${r.h_avg_stake:,.0f} avg with positive edge")
        for g, members in GROUPS.items():
            if acct in members:
                why.append(f"linked group {g}")
        if why:
            reasons[acct] = ("limit", "; ".join(why))
        elif r.h_n >= 30 and r.h_t <= -4 and r.h_avg_stake >= 500:
            reasons[acct] = ("more_room",
                             f"recreational: CLV {r.h_clv:+.1%} over {int(r.h_n)} bets (t={r.h_t:.1f}), "
                             f"avg stake ${r.h_avg_stake:,.0f}; results are luck, not skill")
    out = pd.DataFrame([(a, v[0], v[1]) for a, v in reasons.items()], columns=["account_id", "action", "evidence"])
    gid = {a: g for g, m in GROUPS.items() for a in m}
    out["group_id"] = out.account_id.map(gid).fillna("")
    return out


if __name__ == "__main__":
    a = load("accounts").set_index("account_id")
    s = a.join(history_clv()).join(weekend_edge())
    s.to_csv(f"{OUT}/account_stats.csv")
    bad = pd.read_csv(f"{OUT}/bad_bets_detail.csv").groupby("account_id").size()
    out = classify(s, bad)
    out.to_csv(f"{OUT}/accounts_evidence.csv", index=False)
    out[["account_id", "action", "group_id"]].to_csv(f"{ANS}/accounts.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 140)
    print(out.action.value_counts())
    print(out.sort_values(["action", "group_id"]).to_string())
