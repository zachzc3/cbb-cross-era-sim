"""Every Division I men's game since 2002-03 from ESPN's public scoreboard API, one day at a time.

python -I scripts/fetch_espn.py raw/espn [first YYYYMMDD] [last YYYYMMDD]

Writes raw/espn/days/<YYYYMMDD>.json: [[event id, season type (2 regular, 3 postseason), neutral, conference game,
  note (tournament round etc.), home id, home score, away id, away score, home AP rank, away AP rank, completed], ...]
and raw/espn/teams.json: {espn id: [display name, short name, abbreviation, color, alt color, conference id]}.
Days already saved are skipped, except the last 10 days before today (so the current season stays fresh).
"""
import datetime as dt, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

out = sys.argv[1]
first = sys.argv[2] if len(sys.argv) > 2 else '20021101'
last = sys.argv[3] if len(sys.argv) > 3 else dt.date.today().strftime('%Y%m%d')
os.makedirs(os.path.join(out, 'days'), exist_ok=True)
URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates={}&groups=50&limit=1000'
tp = os.path.join(out, 'teams.json')
TEAMS = json.load(open(tp, encoding='utf8')) if os.path.exists(tp) else {}
fresh = (dt.date.today() - dt.timedelta(days=10)).strftime('%Y%m%d')


def get(u):
    for a in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (cbb-sim data builder)'}), timeout=40).read())
        except Exception:
            time.sleep(5 * (a + 1))
    return None


def day(d):
    f = os.path.join(out, 'days', d + '.json')
    if os.path.exists(f) and d < fresh:
        return 0
    js = get(URL.format(d))
    if js is None:
        print('failed', d, flush=True); return 0
    rows = []
    for e in js.get('events', []):
        c = e['competitions'][0]
        h = next((t for t in c['competitors'] if t['homeAway'] == 'home'), None)
        a = next((t for t in c['competitors'] if t['homeAway'] == 'away'), None)
        if not h or not a:
            continue
        for t in (h, a):
            tm = t['team']
            TEAMS[tm['id']] = [tm.get('displayName', ''), tm.get('shortDisplayName') or tm.get('location', ''), tm.get('abbreviation', ''),
                               tm.get('color', ''), tm.get('alternateColor', ''), tm.get('conferenceId', '')]
        rk = lambda t: (t.get('curatedRank') or {}).get('current', 99)
        sc = lambda t: int(t['score']) if str(t.get('score', '')).isdigit() else None
        note = '; '.join(n.get('headline', '') for n in c.get('notes', []))
        rows.append([e['id'], e.get('season', {}).get('type', 2), int(bool(c.get('neutralSite'))), int(bool(c.get('conferenceCompetition'))), note,
                     h['team']['id'], sc(h), a['team']['id'], sc(a), rk(h) if rk(h) <= 25 else 0, rk(a) if rk(a) <= 25 else 0,
                     int(bool(c.get('status', e.get('status', {})).get('type', {}).get('completed')))])
    json.dump(rows, open(f, 'w', encoding='utf8'), separators=(',', ':'))
    return len(rows)


days = []
d = dt.datetime.strptime(first, '%Y%m%d').date(); end = dt.datetime.strptime(last, '%Y%m%d').date()
while d <= end:
    if d.month in (11, 12, 1, 2, 3, 4) or (d.month == 10 and d.day >= 25):
        days.append(d.strftime('%Y%m%d'))
    d += dt.timedelta(days=1)
n = 0
with ThreadPoolExecutor(6) as ex:
    for i, k in enumerate(ex.map(day, days)):
        n += k
        if i % 200 == 0:
            print(days[i], n, flush=True); json.dump(TEAMS, open(tp, 'w', encoding='utf8'))
json.dump(TEAMS, open(tp, 'w', encoding='utf8'))
print('done', len(days), 'days', n, 'games')
