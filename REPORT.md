# Weekend review: Fri 20 to Sun 22 Nov

**Result:** we lost **$148.5k** on 2,595 bets ($661k handle). Had our own prices been right, these bets were worth about **+$39k**; at fair prices they were worth **+$0.6k**. We gave that edge away before tip-off: **191 bets we should not have taken** account for **$20.1k** of it and **realised −$125k**. The rest of the loss is variance, over half of it g04, where one account put $57.5k on a stale TUL price and TUL won by 27.

## The three things to fix first

1. **Stop pricing off an equal-weight average of the three books.** Our price is a plain ⅓-each average of A, B and C. BOOK_C trails BOOK_A by 15–30 minutes, is the noisiest, and froze for 24 minutes after the Jessup news. It kept us off fair for 561 minutes on g04 and 333 on g17. **64 bets hit those prices: −$96k, $7.2k of edge given away.** Fix: weight the books as in section 1 and gate ticks more than about 5 points from BOOK_A.
2. **React to news and one-way sharp money.** Our price never moves on liability. After Felix Jessup was ruled OUT at 17:25, BOOK_A moved within a minute; we were up to 14 points off fair, over 3 points off for 23 minutes, and didn't fully catch up for 147 minutes. Omar Fitzroy was ruled OUT at 23:15:00; five sharp bets ($9.75k) hit OMA before any book moved at 23:19, and we were still off at tip. **Stale lines and props after news: −$28.9k on 25 bets.** Fix: suspend the game and its props on OUT news until re-priced; move on repeated max bets from limited accounts.
3. **Close the live, SGP and prop leaks.** Two linked accounts placed 18 live bets 2.4–6.5 s before a score reached our feed, each time on the team that scored: **a 7-second in-play delay blocks all 18** and re-quotes 8% of other live bets. SGPs are priced as the product of the legs × 0.90, but a star's points-over with his team's ML or the game over is 1.2–1.7× likelier than that. Prop lines never move off the open.

## 1. Fair lines (`answers/fair_lines.csv`)

| Book | Vig | Timing | Tick noise | Weight |
|---|---|---|---|---|
| BOOK_A | 4.0% | leads | 0.025 logit | **90%** |
| BOOK_B | 4.5% | moves with A | 0.048 (2×) | **10%** |
| BOOK_C | 5.0% | trails A by 15–30 min | 0.091 (3.6×) | **0%** |

A's price best predicts every book's price an hour later (A's future is 90% A, 8% B); C mostly repeats A from 15–30 minutes earlier. Prices are de-vigged and blended in logit space; spreads and totals use a normal model on line and juice (σ 17.0 margin, 17.8 total). `code/evidence.py` reproduces every figure in this report.

**Thrown away:** BOOK_B ticks 4077, 4080 and 4082 (g09, 18:48–18:50 UTC) had the moneyline sides swapped: home −310 with home +10.5 on the spread. We averaged them in and offered KNX +123 when fair was +240; three accounts took it within 2 minutes.

## 2. Bets we should not have taken (`answers/bad_bets.csv`, 191 bets)

Each bet is judged only on what we could see when it was placed, flagging game lines above a 2% bettor edge (below that is fair-line error). Results don't matter: the last two rows won. Per-bet evidence (our price vs. fair at that moment): `output/bad_bets_detail.csv`.

| Cause | Bets | Book P&L | Edge given away |
|---|---|---|---|
| Lagging BOOK_C pulled our equal-weight price off fair | 64 | −$96,279 | $7,226 |
| Game line stale after OUT news (Jessup g14, Fitzroy g10) | 16 | −$23,417 | $2,682 |
| Prop not re-priced after a teammate was ruled OUT | 9 | −$5,496 | $1,430 |
| Live bet 2–7 s before a score reached our feed | 18 | −$3,636 | n/a |
| Bad BOOK_B tick, g09 sides swapped | 3 | −$3,317 | $879 |
| Prop line at season mean, flat −115 (model edge >10%) | 38 | −$2,907 | $5,795 |
| SGP priced as independent legs (true edge >5%) | 29 | +$4,015 | $1,503 |
| Noisy BOOK_B tick pulled our price off fair | 14 | +$5,633 | $565 |

## 3. Accounts (`answers/accounts.csv`: 35 limit, 5 more room, 3 groups)

**Sharp vs lucky** is judged on season closing-line value (CLV), not results. Recreational accounts average **−6% CLV** against our close; $1k+ accounts at −1% or better are beating a 5%-vig close. **Limit:** that CLV profile, 2+ of this weekend's bad bets, a +3% edge at bet time on $500+ stakes, a new account betting $1k+ with an edge, or a linked group. **More room:** high-stakes recreational accounts. **acct_7028** lost $43k to us over the season, then won $55k this weekend. At **−8.4% CLV over 77 bets** (t = −14.8) he has no edge; he ran about 2.2 standard deviations hot. Keep taking the action.

**Linked groups**
- **G1_NJ_RING:** 6 NJ accounts opened 9–12 Aug place the same bet within about 25 s at near-max stakes: one $13k bet split past a $2.5k limit, with +13% and +19% CLV.
- **G2_COURTSIDE:** acct_3556 and acct_5027, alternating live bets seconds before scores hit our feed.
- **G3_SGP_CORR:** acct_1661 and acct_9533 bet only correlated SGPs (+15% edge) and alternate the same n02 parlay in R031–R040.

## 4. Next weekend's quotes (`answers/quotes.csv`)

Props project per-minute rates × minutes, scaled to expected team score, with an OUT player's minutes re-spread. Miles Quarles is **OUT for n03**, lifting Bryce Yancey to 21.8 points against a 19.5 line; two limited accounts asked for that over within 5 minutes. SGPs join the same legs using season correlations. Recreational accounts get a 7% prop hold (our −115 board) or 15% + 3%/extra leg on SGPs, at full size. Limited accounts get a thin hold at $250 or $100 max, and linked accounts are capped as one customer: G3's 9 near-identical n02 parlays get three quotes and six declines. No quote pays more than $25k. If all are taken at max stake: +$2.6k expected, **worst case −$68k** (n05 −$26k).

**Not asked, but noticed:** we re-price 0.5 s after a score hits our feed, yet courtsiders knew 2–7 s earlier, so the lag is in the feed itself; a faster feed is the real fix.
