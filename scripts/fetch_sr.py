"""Season pages and daily scores from Sports-Reference's college basketball site, one request every 3.3 seconds
(SR asks bots for no more than 20 a minute).

python -I scripts/fetch_sr.py raw/sr [seasons|days|all]

seasons: raw/sr/<kind>/<year>.html for kind in ratings (SRS, offense/defense), polls (weekly AP), coaches, ncaa (bracket)
days:    raw/sr/days/<YYYYMMDD>.json, every game on that day's scoreboard, 2001-02 back to 1949-50:
         [[away slug or name, away score, home slug or name, home score, away AP rank, home AP rank, note], ...]
         (SR lists the visitor first; neutral sites are not marked.)
Files already saved are skipped.
"""
import datetime as dt, html, json, os, re, sys, time, urllib.request, urllib.error

out = sys.argv[1]; what = sys.argv[2] if len(sys.argv) > 2 else 'all'
UA = 'Mozilla/5.0 (cbb-sim data builder; personal project; 1 request per 3s)'
BASE = 'https://www.sports-reference.com/cbb/'
last = [0.0]


def get(path):
    for a in range(6):
        wait = 3.3 - (time.time() - last[0])
        if wait > 0: time.sleep(wait)
        last[0] = time.time()
        try:
            return urllib.request.urlopen(urllib.request.Request(BASE + path, headers={'User-Agent': UA}), timeout=60).read().decode('utf8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 404: return ''
            if e.code == 429:
                print('rate limited, waiting an hour', flush=True); time.sleep(3700)
            else: time.sleep(20 * (a + 1))
        except Exception:
            time.sleep(20 * (a + 1))
    return None


def seasons():
    jobs = []
    for y in range(2027, 1938, -1):
        jobs += [('ncaa', y, f'postseason/men/{y}-ncaa.html')] if y <= 2026 and y != 2020 else []
        jobs += [('ratings', y, f'seasons/men/{y}-ratings.html'), ('coaches', y, f'seasons/men/{y}-coaches.html')]
        jobs += [('polls', y, f'seasons/men/{y}-polls.html')] if y >= 1949 else []
    for k, y, p in jobs:
        f = os.path.join(out, k, f'{y}.html'); os.makedirs(os.path.dirname(f), exist_ok=True)
        if os.path.exists(f): continue
        h = get(p)
        if h is None: print('failed', p, flush=True); continue
        open(f, 'w', encoding='utf8').write(h)
        print(k, y, len(h), flush=True)


def team(td):
    m = re.search(r'href="/cbb/schools/([^/]+)/(?:men/)?\d{4}\.html"', td)
    if m: return m.group(1)
    return '~' + html.unescape(re.sub(r'<[^>]+>', '', td)).strip()


def parse_day(h):
    rows = []
    for t in re.findall(r'<table class="teams">(.*?)</table>', h, re.S):
        trs = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S)
        if len(trs) < 2: continue
        desc = re.search(r'class="desc">(.*?)</td>', t, re.S)
        desc = html.unescape(re.sub(r'<[^>]+>', '', desc.group(1))).strip() if desc else ''
        if desc and "Women" in desc: continue
        g = []
        for tr in trs[:2]:
            tds = re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S)
            if len(tds) < 2: break
            sc = re.sub(r'\D', '', tds[1]); rk = re.search(r'pollrank[^>]*>\D*(\d+)', tr)
            g.append((team(tds[0]), int(sc) if sc else None, int(rk.group(1)) if rk else 0))
        if len(g) == 2:
            rows.append([g[0][0], g[0][1], g[1][0], g[1][1], g[0][2], g[1][2], desc.replace("Men's", '').strip()])
    return rows


def days():
    os.makedirs(os.path.join(out, 'days'), exist_ok=True)
    for y in range(2002, 1949, -1):          # season y = (y-1)-y
        d = dt.date(y - 1, 11, 10 if y >= 1975 else 25); end = dt.date(y, 4, 8)
        n = 0
        while d <= end:
            k = d.strftime('%Y%m%d'); f = os.path.join(out, 'days', k + '.json')
            if not os.path.exists(f):
                h = get(f'boxscores/index.cgi?month={d.month}&day={d.day}&year={d.year}')
                if h is not None:
                    r = parse_day(h); json.dump(r, open(f, 'w', encoding='utf8'), separators=(',', ':')); n += len(r)
            d += dt.timedelta(days=1)
        print('season', y, n, 'games', flush=True)


if what in ('seasons', 'all'): seasons()
if what in ('days', 'all'): days()
print('done')
