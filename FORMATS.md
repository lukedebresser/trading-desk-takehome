# Data and Answer Formats

## Conventions

- All times are **UTC**, ISO 8601, to the millisecond. It is Monday **2026-11-23 14:00 UTC** (9:00 AM ET) as you read this.
- All prices are **American odds** (`-115`, `+240`).
- Every line ends in `.5`, so nothing pushes.
- **Spread lines are from each side's own point of view.** In `odds.csv` and `our_prices.csv`, `spread_line` is the home team's line: `-5.5` means home must win by 6 or more. In `bets.csv`, `line` is the line for the side that was bet.
- `book_pnl` is always from **our** side: positive means we won money.
- The league is simulated. Teams, players and books are fictional.

## Files in `data/`

| File | Grain | Notes |
|---|---|---|
| `schedule.csv` | one row per game | `weekend` is `this` (games `g01`–`g18`, already played) or `next` (`n01`–`n06`, Friday). |
| `teams.csv` | one row per team | |
| `odds.csv` | one row per price update from a reference book | `tick_id, ts, book, game_id`, then moneyline, spread and total prices. Pre-match only. Covers this weekend and the opening of next weekend. |
| `our_prices.csv` | one row each time our price changed | `phase` is `pre` (moneyline, spread and total) or `live` (moneyline only). A row is our price from its `ts` until the next row for that game and phase. |
| `our_props.csv` | one row per prop we offered this weekend | One line and price per player and stat, set at the open. |
| `bets.csv` | one row per bet we accepted | `market` is `ml`, `spread`, `total`, `prop` or `sgp`. Prop bets fill `player_id` and `stat`. For SGPs the legs are in `bet_legs.csv` and `price` is the parlay price. `phase = live` means an in-play bet. |
| `bet_legs.csv` | one row per SGP leg | Join on `bet_id`. |
| `accounts.csv` | one row per account | `max_bet` is the per-bet limit we had set. |
| `account_history.csv` | one row per bet before this weekend | Season games are in `season_games.csv`. `closing_odds` is our closing price on the same selection. It is blank for live bets and SGPs. |
| `news.csv` | one row per news item | When the item was published. |
| `game_events.csv` | one row per scoring play or period end, this weekend | `ts` is **when the event reached our data feed.** |
| `results.csv`, `box_scores.csv` | final scores and player lines, this weekend | |
| `players.csv` | one row per player per game, season to date | Player game logs from `season_games.csv`. `status = DNP` means the player didn't play. |
| `season_games.csv` | one row per season game | |
| `prop_requests.csv` | one row per prop a customer wants **next** weekend | The customer names the player, stat, line, side and stake. You set the price and the max stake. |
| `sgp_requests.csv`, `sgp_request_legs.csv` | one row per SGP request, and one per leg | Same idea: you price the parlay. |

## How a customer decides on your quote

Each customer has a worst price they'll accept, which you can't see. If your price is at least that good, they bet `min(requested_stake, your max_stake)` at your price. If not, they walk away. Recreational customers aren't very price-sensitive. Sharp ones are. You know who is asking for every request.

## Answer files

Put these in `answers/` in your repo. We read them with a script, so keep the column names exactly as written.

**`answers/fair_lines.csv`**: one row for each of `g01`–`g18`, priced at tip-off.

| column | meaning |
|---|---|
| `game_id` | |
| `home_win_prob` | fair, no-vig probability the home team wins, 0–1 |
| `fair_spread` | fair line from the home side, e.g. `-4.8` means home is a 4.8-point favorite. Decimals are fine. |
| `fair_total` | fair total points. Decimals are fine. |

**`answers/bad_bets.csv`**: every bet we should not have taken, at least at that price or that size.

| column | meaning |
|---|---|
| `bet_id` | |
| `cause` | a few words on why, e.g. `stale price after X` |

**`answers/accounts.csv`**: only the accounts you'd change. Any account you leave out counts as `normal`.

| column | meaning |
|---|---|
| `account_id` | |
| `action` | `limit` or `more_room` |
| `group_id` | optional. Give accounts you think are working together the same id. |

**`answers/quotes.csv`**: one row per request in `prop_requests.csv` and `sgp_requests.csv`.

| column | meaning |
|---|---|
| `request_id` | |
| `price` | American odds you'd offer. Leave it blank to decline. |
| `max_stake` | the most you'd let them bet, in dollars |
