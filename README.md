# Cross-Era College Basketball Simulator

Pick any two Division I men's team-seasons (say, 1975–76 Indiana vs 2014–15 Kentucky) and simulate the game 10,000 times. A companion to the [Cross-Era College Football Simulator](https://zachzc3.github.io/cfb-cross-era-sim/) and the NBA and NFL simulators, with the same look.

## Tabs

- **Head to head** (`#sim/kentucky-2015/connecticut-2024/n`): scoreboard with logos, win odds, spread and total, a histogram of the 10,000 margins, a tale of the tape (conference, coach, AP ranks, NCAA run, SRS offense/defense, Elo) and the best team-seasons by Elo or SRS. Neutral or either team at home; Elo, points or a blend. Seasons without game-by-game data run on the points rating alone.
- **Elo by team** (`#elo/duke,north-carolina,kentucky/2003-2027`): up to three programs game by game, with each one's best (★) and worst (▼) Elo and national titles (🏆).
- **Team history** (`#team/kansas`): record, titles, Final Fours, NCAA record, weeks at AP #1, an SRS-by-season chart and every season with conference, coach, AP ranks, NCAA result, SRS and Elo.
- **Season** (`#season/kentucky/2015`): every game with the opponent's AP rank, the pregame Elo win chance and the Elo change, plus that season's whole Division I ranked.
- **AP Poll** (`#ap/2025`): the weekly Top 25 (Top 20 / Top 10 in older seasons) as a logo grid, the all-time poll-points table (25 for a week at #1 down to 1 for #25), weeks at #1, top 5 and ranked for any span, and every preseason #1 and how it finished.
- **NCAA Tournament** (`#ncaa/2024`): every bracket since 1939, drawn round by round with seeds, scores, First Four games and the byes of the 1950s–80s; a one-off replay of the whole bracket; the odds from 10,000 reruns with each team's Elo entering the tournament (and/or its SRS); every champion (sortable by Elo, SRS or seed); seed-vs-seed records since 1985; and program tournament records.
- **All-time bracket** (`#dream/64/e1/0-9999/10`): seed the best 16, 32 or 64 team-seasons of any span (one per program, or champions only) into a bracket, play it once and see the odds from 10,000 runs.
- **Coaches** (`#coaches/Mike Krzyzewski`): every head coach in Sports-Reference's season coach lists, with records, NCAA trips, Final Fours, titles and average Elo, and each coach's season-by-season page.
- **Rivalries** (`#rivals/duke/north-carolina`): any two programs: the series, home/neutral splits, streaks, decade by decade, postseason meetings, biggest wins, last 10 meetings and each team's most-played opponents.
- **Rankings** (`#rankings/1954-2027`): today's Division I programs ranked in eleven categories (wins, win %, titles, Final Fours, Sweet 16s, NCAA trips and wins, weeks at AP #1 and ranked, peak and average Elo) and by average rank, for any span. The average-rank idea is Winsipedia's; every number is computed here.
- **Conferences** (`#conf/2025`): every conference's average SRS and Elo, AP-ranked teams, NCAA bids and record, and a chart of the power conferences' strength since 1960.
- **Upsets** (`#upsets`): the 100 games Elo was surest about and got wrong (all games, NCAA Tournament only, or wins over the AP #1), and every NCAA win by a team seeded 8+ lines worse.

A **My team** picker (saved in the browser) highlights that program everywhere.

## Data

| What | Source | Seasons |
| --- | --- | --- |
| Game results | ESPN's public scoreboard API (`scripts/fetch_espn.py`) | 2002–03 to today |
| Game results | Sports-Reference daily scoreboards (`scripts/fetch_sr.py days`) | 1949–50 to 2001–02 |
| Season ratings (W–L, points, SRS and its offense/defense split, SOS, conference) | Sports-Reference season ratings pages | 1949–50 on |
| Weekly AP poll | Sports-Reference season poll pages | 1948–49 on |
| Head coaches | Sports-Reference season coach pages | 1942–43 on |
| NCAA Tournament brackets | Sports-Reference postseason pages | 1939 on |
| Logos (96px PNG) and colors | ESPN's logo CDN and team data | |

Winsipedia now sits behind a bot checkpoint and Massey behind Cloudflare, so neither is used. CollegeBasketballData.com (the CFBD of basketball) covers 2003 on, the same window ESPN already gives here.

A team is Division I in a season if Sports-Reference's ratings page lists it. Teams are keyed by Sports-Reference's school slug (`connecticut`, `st-johns-ny`); `scripts/map_teams.py` matches each to its ESPN id by name and checks the match against season records.

## Model

- **Elo**: every game between two Division I teams in seasons with full daily coverage. The winner takes points from the loser, scaled by margin of victory and upset size (FiveThirtyEight's multiplier). K, home court, offseason regression and the starting rating of new Division I teams are chosen by a grid search for the lowest log loss (see `meta.json`). Games against non-Division I teams count in records but not in Elo.
- **Points**: Sports-Reference's SRS, split into offense and defense, plus each season's Division I scoring average for the projected total.
- **Simulation**: Elo gap × points-per-Elo (fitted) and/or the SRS gap, a normal margin with the fitted spread of real results, and overtime on ties. Tournament sims draw each game from Elo entering the tournament and/or SRS.

## Rebuilding

```
python -I scripts/fetch_espn.py raw/espn            # all ESPN days since 2002-03; re-fetches the last 10 days
python -I scripts/fetch_sr.py raw/sr all             # SR season pages, then daily scores 2001-02 back to 1949-50 (hours: 1 request / 3.3 s)
python -I scripts/parse_sr.py raw/sr raw/sr_parsed.json
python -I scripts/map_teams.py raw
python -I scripts/build.py raw .
python -c "import json;json.dump(sorted(set(json.load(open('raw/map.json')).values())),open('raw/logo_ids.json','w'))"
python -I scripts/fetch_logos.py raw/logo_ids.json logos ../cfb-cross-era-sim/logos
python -I scripts/fetch_logos.py raw/logo_extra.json logos
```

**Weekly refresh:** `python -I scripts/refresh.py` updates the current season from a fresh clone, without the `raw/` files; the steps are in [REFRESH.md](REFRESH.md).

Bump `DATA_V` in `index.html` after any data change. `raw/` is not committed.

Output: `teams.json`, `seasons.json` (one row per team-season), `polls.json`, `ncaa.json`, `meta.json` and `games/<decade>.json` (loaded on demand: `[yyyymmdd, home, away, home pts, away pts, neutral, kind, home AP rank, away AP rank, home Elo, away Elo, home Elo change]`, teams as indexes into `teams.json`, negative indexes into `meta.others` for non-Division I opponents).

## Watch a game

Under the odds, **Watch a game** plays one simulated game possession by possession, with a shot chart, sped up to between 30 seconds and 15 minutes. It uses the same expected scores as the 10,000 games. The player is shared by all the simulators: `live-game.js` in the zachzc3.github.io repository, loaded from `/live-game.js`.
