# Refreshing the college basketball sim

`scripts/refresh.py` does the work for the current season: results, Elo, ratings, the AP poll, coaches and, once it has been played, the NCAA bracket. It runs from a fresh clone, needs only Python 3, and takes about a minute.

Only these files may change: `games/2020.json` (seasons 2020–21 to 2029–30), `seasons.json`, `polls.json`, `ncaa.json`, `meta.json` and the `DATA_V` line in `index.html`.

## 1. Start clean

`git status --short`, then `git pull --ff-only` on `main`. If tracked files have uncommitted changes, stop and report.

## 2. Run it

```
python3 -I scripts/refresh.py
```

Read the last line:

- **`UPDATED`**: go on to step 3.
- **`NOTHING NEW`**: stop and report that. Make no commit.
- **`STOPPED, nothing changed`**: report the message exactly. Don't edit the data by hand or loosen a check to get past it.
- **`SEASON OVER`** (above the last line): publish any update, then report that the weekly schedule can stop until a new season is set up.

If the report says Sports-Reference could not be read, still publish, and say that ratings, the AP poll and coaches were left as they were. Don't fetch its pages again: it blocks frequent visitors.

## 3. Check before committing

- `git diff --stat` lists only the files named above.
- For at least five teams that played this week, wins and losses match ESPN (`https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams/<ESPN id>`; the ids are in `teams.json`).
- Any "Corrected" or "Removed" result, record difference or coaching change in the report is mentioned in yours.
- Serve the folder (`python3 -m http.server`) and open it in a real browser at 375 px and at desktop width: `#sim`, `#elo/duke,kansas/2003-2027`, `#season/duke/2027`, `#ap/2027`, `#ncaa`, `#coaches`, `#conf/2027`. No console errors and no sideways scrolling. A missing `/projects.js` is expected locally; it belongs to the main site. If no browser is available, say the check was not done.

If a check fails, run `git checkout -- .` and report instead of publishing.

## 4. Publish

Stage the changed files by name, commit as "Weekly data refresh: games through <Month D, YYYY>", and push to `main`. If the push is refused, stop and report the exact error. Never force-push, and don't leave the update on another branch without saying so.

Then fetch https://zachzc3.github.io/cbb-cross-era-sim/meta.json every 15 seconds, for up to 5 minutes, until `lastDate` is the new date.

## 5. Report

A few plain lines: how many games were added, corrections and coaching changes, the date the data runs through, what was checked, whether anything was pushed, whether the live page was confirmed, and anything skipped.

## Not covered

Done by hand, as before: the Elo settings (`build.py` picks them from every season), the conference non-conference records in `conf_nonconf.json`, TV ratings, logos, and starting a new season (its Division I list and starting Elo come from a full `build.py` run).
