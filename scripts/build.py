"""Build the site's data: teams.json, seasons.json, polls.json, ncaa.json, meta.json and games/<decade>.json.

python -I scripts/build.py raw .

Inputs (all in raw/):
  sr_parsed.json  Sports-Reference season pages (ratings, AP polls, coaches, NCAA brackets), from parse_sr.py
  sr/days/*.json  Sports-Reference daily scoreboards, 1949-50 to 2001-02, from fetch_sr.py
  espn/days/*.json, espn/teams.json  ESPN scoreboards, 2002-03 on, from fetch_espn.py
  map.json        SR slug -> ESPN id, from map_teams.py

A team is Division I in a season if Sports-Reference's ratings page lists it. Elo uses only games between two
Division I teams; the points ratings (offense, defense) are Sports-Reference's SRS split.
"""
import glob, json, math, os, re, sys, unicodedata
from collections import defaultdict, Counter

raw, site = sys.argv[1:3]
P = json.load(open(os.path.join(raw, 'sr_parsed.json'), encoding='utf8'))
MAP = json.load(open(os.path.join(raw, 'map.json'), encoding='utf8'))
ESPN = json.load(open(os.path.join(raw, 'espn', 'teams.json'), encoding='utf8'))
E2S = {v: k for k, v in MAP.items()}
FIRST_ESPN = 2003

fix = lambda s: (s or '').replace('�', '–')
season_of = lambda d: int(d[:4]) + (1 if int(d[4:6]) >= 7 else 0)

# ---------------- Division I membership and names ----------------
D1 = {int(y): {r[0]: r for r in rows} for y, rows in P['ratings'].items()}
SEASONS = sorted(D1)
LAST = max(SEASONS)
NAME = {}
for y in SEASONS:
    for s, r in D1[y].items(): NAME[s] = fix(r[1])

# ---------------- NCAA tournament ----------------
NC = {}          # year -> processed bracket
NCG = {}         # (date, frozenset(slugs)) -> round label, for tagging games
RES = {}         # (slug, year) -> [seed, result code, wins, losses]
RLAB = {8: 'Champion', 7: 'Runner-up', 6: 'Final Four', 5: 'Elite Eight', 4: 'Sweet 16', 3: 'Round of 32', 2: 'Round of 64', 1: 'First Four'}
for ys, b in P['ncaa'].items():
    y = int(ys); gs = b['games']
    regs = [g for g in gs if g[0] != 'national' and g[1] >= 0]
    nr = max((g[1] for g in regs), default=-1) + 1
    def gr(g): return -1 if g[1] < 0 else (g[1] if g[0] != 'national' else nr + g[1])
    mx = max(gr(g) for g in gs)
    lost, wins, losses, seed = {}, Counter(), Counter(), {}
    out = []
    for g in sorted(gs, key=lambda g: gr(g)):          # stable: keeps SR's top-to-bottom order within a round
        r = gr(g); depth = mx - r
        seed.setdefault(g[3], g[2]); seed.setdefault(g[6], g[5])
        if g[3] in lost or g[6] in lost:       # consolation (third-place) games
            kind = 'x'
        else:
            kind = ''; lost[g[6]] = 1 if r < 0 else max(2, 7 - depth)
        if kind != 'x': wins[g[3]] += 1; losses[g[6]] += 1
        out.append([g[0], r, g[2], g[3], g[4], g[5], g[6], g[7], g[8], g[9], kind])
        if g[8]: NCG[(g[8].replace('-', ''), frozenset((g[3], g[6])))] = 1
    champ = next((g[3] for g in gs if gr(g) == mx and g[3] not in lost), None)
    teams = set(seed)
    for s in teams:
        code = 8 if s == champ else lost.get(s, 0)
        RES[(s, y)] = [seed[s], code, wins[s], losses[s]]
    NC[y] = dict(regions=b['regions'], nr=nr, mx=mx, champ=champ, games=out, field=len(teams))

# ---------------- AP polls ----------------
POLL = {}
APS = {}         # (slug, year) -> [pre, final, best, weeks at 1, weeks ranked]
for ys, p in P['polls'].items():
    y = int(ys); POLL[y] = dict(w=p['weeks'], r=p['ranks'])
    fin = len(p['weeks']) - 1 if p['weeks'] and p['weeks'][-1].lower()[:4] in ('fina', 'post') else None
    for s, rk in p['ranks'].items():
        on = [x for x in rk if x]
        APS[(s, y)] = [rk[0] if p['weeks'] and p['weeks'][0].lower().startswith('pre') and rk else 0,
                       rk[fin] if fin is not None and len(rk) > fin else 0, min(on) if on else 0, sum(1 for x in rk if x == 1), len(on)]

# ---------------- coaches ----------------
COACH = defaultdict(list)
for ys, rows in P['coaches'].items():
    for c in rows: COACH[(c[1], int(ys))].append([c[0], c[2] or 0, c[3] or 0])

# ---------------- games ----------------
games = []      # [date, season, home, away, hs, as, neutral, kind, hrank, arank]
X = {}          # non-Division I opponent names -> index


def team_key(s, y, espn_name=None):
    if s and s in D1.get(y, {}): return s
    nm = espn_name or (NAME.get(s) if s else None) or s or '?'
    return '~' + nm.lstrip('~')


for f in sorted(glob.glob(os.path.join(raw, 'sr', 'days', '*.json'))):
    d = os.path.basename(f)[:8]; y = season_of(d)
    if y >= FIRST_ESPN: continue
    for g in json.load(open(f, encoding='utf8')):
        if g[1] is None or g[3] is None: continue
        a = team_key(None if g[0].startswith('~') else g[0], y, g[0][1:] if g[0].startswith('~') else None)
        h = team_key(None if g[2].startswith('~') else g[2], y, g[2][1:] if g[2].startswith('~') else None)
        if a.startswith('~') and h.startswith('~'): continue
        games.append([d, y, h, a, g[3], g[1], 0, '', g[5], g[4]])

for f in sorted(glob.glob(os.path.join(raw, 'espn', 'days', '*.json'))):
    d = os.path.basename(f)[:8]; y = season_of(d)
    if y < FIRST_ESPN: continue
    for g in json.load(open(f, encoding='utf8')):
        if not g[11] or g[6] is None or g[8] is None: continue
        h = team_key(E2S.get(g[5]), y, (ESPN.get(g[5]) or [''])[0]); a = team_key(E2S.get(g[7]), y, (ESPN.get(g[7]) or [''])[0])
        if a.startswith('~') and h.startswith('~'): continue
        note = g[4].upper(); kind = ''
        if g[1] == 3: kind = 'i' if 'NIT' in note and 'TIP' not in note else 'p'
        elif g[3] and d[4:6] == '03' and note: kind = 'c'
        games.append([d, y, h, a, g[6], g[8], g[2], kind, g[9], g[10]])

# tag NCAA tournament games, and add bracket games the daily data lacks
seen = set()
for g in games:
    k = (g[0], frozenset((g[2], g[3])))
    k2 = None
    for dd in (0, -1, 1):
        try:
            import datetime as _dt
            dx = (_dt.date(int(g[0][:4]), int(g[0][4:6]), int(g[0][6:])) + _dt.timedelta(days=dd)).strftime('%Y%m%d')
        except ValueError: continue
        if (dx, k[1]) in NCG: k2 = (dx, k[1]); break
    if k2:
        g[6], g[7] = 1, 'n'; seen.add(k2)
for y, b in NC.items():
    for g in b['games']:
        if not g[8] or g[4] is None or g[7] is None: continue
        k = (g[8].replace('-', ''), frozenset((g[3], g[6])))
        if k in seen: continue
        if g[3] not in D1.get(y, {}) or g[6] not in D1.get(y, {}): continue
        games.append([k[0], y, g[3], g[6], g[4], g[7], 1, 'n', 0, 0]); seen.add(k)

# drop duplicates (the same game listed twice)
uniq = {}
for g in games:
    uniq[(g[0], frozenset((g[2], g[3])), g[4] + g[5])] = g
games = sorted(uniq.values(), key=lambda g: (g[0], g[2], g[3]))
print(len(games), 'games;', Counter(g[1] // 10 * 10 for g in games))

# ---------------- Elo ----------------
d1g = [g for g in games if not g[2].startswith('~') and not g[3].startswith('~') and g[4] != g[5]]
# Elo runs only over seasons with full daily coverage (at least 8 D1-vs-D1 games per team), from the first such season on
per = Counter(g[1] for g in d1g)
covered = sorted(y for y in per if per[y] >= 4 * len(D1.get(y, {})))
FIRST_FULL = next((y for y in covered if all(z in per and per[z] >= 4 * len(D1.get(z, {})) for z in range(y, LAST + 1))), covered[0])
d1g = [g for g in d1g if g[1] >= FIRST_FULL]
print('Elo from', FIRST_FULL, 'covered seasons', covered[:3], '...')
FIRST_G = min(g[1] for g in d1g)


def run_elo(K, HFA, REG, NEW, store=False):
    elo, last, ll, n = {}, {}, 0.0, 0
    res = []
    for g in d1g:
        y = g[1]
        for t in (g[2], g[3]):
            if t not in elo: elo[t] = 1500.0 if y <= FIRST_G + 1 else NEW
            elif last[t] != y:
                elo[t] = elo[t] + REG * (1500.0 - elo[t]) * min(3, y - last[t])
            last[t] = y
        eh, ea = elo[g[2]], elo[g[3]]
        dif = eh - ea + (0 if g[6] else HFA)
        p = 1 / (1 + 10 ** (-dif / 400))
        hw = g[4] > g[5]; mov = abs(g[4] - g[5])
        if y >= FIRST_G + 3:
            ll -= math.log(p if hw else 1 - p); n += 1
        wd = dif if hw else -dif
        mult = ((mov + 3) ** 0.8) / (7.5 + 0.006 * wd)
        ch = K * mult * ((1 if hw else 0) - p)
        elo[g[2]] = eh + ch; elo[g[3]] = ea - ch
        if store: res.append((eh, ea, ch, p))
    return ll / max(1, n), res


best = None
for K in (26, 32, 38, 44):
    for HFA in (90, 110):
        for REG in (0.12, 0.18, 0.25):
            for NEW in (1300, 1350):
                v, _ = run_elo(K, HFA, REG, NEW)
                if best is None or v < best[0]: best = (v, K, HFA, REG, NEW)
print('best Elo params (log loss, K, HFA, regress, new team):', best)
_, K, HFA, REG, NEW = best
_, ER = run_elo(K, HFA, REG, NEW, store=True)
EL = {}
for g, r in zip(d1g, ER): EL[id(g)] = r

# points per Elo point and spread of results
xs, ys_ = [], []
for g, (eh, ea, ch, p) in zip(d1g, ER):
    if g[1] < FIRST_G + 3: continue
    xs.append(eh - ea + (0 if g[6] else HFA)); ys_.append(g[4] - g[5])
b = sum(x * y for x, y in zip(xs, ys_)) / sum(x * x for x in xs)
sd = math.sqrt(sum((y - b * x) ** 2 for x, y in zip(xs, ys_)) / len(xs))
print('points per Elo', round(b, 4), 'sd', round(sd, 2))

# ---------------- season rows ----------------
EPS = defaultdict(list)    # (slug, year) -> elo after each game
EPRE = {}
ETOUR = {}
for g in d1g:
    eh, ea, ch, p = EL[id(g)]
    for t, e0, e1 in ((g[2], eh, eh + ch), (g[3], ea, ea - ch)):
        k = (t, g[1]); EPRE.setdefault(k, e0); EPS[k].append(e1)
        if g[7] == 'n': ETOUR.setdefault(k, e0)

MU = {}
for y in SEASONS:
    v = [r[5] for r in D1[y].values() if r[5]]
    MU[y] = round(sum(v) / len(v), 2) if v else None

ng = Counter()
for g in games:
    for t in (g[2], g[3]):
        if not t.startswith('~'): ng[(t, g[1])] += 1

seasons = []
for y in SEASONS:
    for s, r in D1[y].items():
        k = (s, y); e = EPS.get(k)
        row = dict(id=s, s=y, nm=fix(r[1]), cf=r[2], w=r[3], l=r[4], pf=r[5], pa=r[6], sos=r[7], off=r[8], df=r[9], srs=r[10])
        if e: row.update(e0=round(EPRE[k], 1), e1=round(e[-1], 1), pk=round(max(e), 1), lo=round(min(e), 1))
        a = APS.get(k)
        if a: row.update(ap0=a[0], ap=a[1], apb=a[2], ap1=a[3], apw=a[4])
        n = RES.get(k)
        if n: row.update(sd=n[0], nr=n[1], nw=n[2], nl=n[3])
        if k in ETOUR: row['et'] = round(ETOUR[k], 1)
        if COACH.get(k): row['co'] = COACH[k]
        row['g'] = ng.get(k, 0)
        seasons.append({k2: v for k2, v in row.items() if v is not None and v != ''})

# ---------------- teams ----------------
def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '', s.replace('&', 'and').replace('state', 'st'))


ebyname = {}
for i, t in ESPN.items():
    for n in (t[1], re.sub(r'\s+\S+$', '', t[0])):
        ebyname.setdefault(norm(n), i)
first, last_, confs = {}, {}, defaultdict(Counter)
for y in SEASONS:
    for s, r in D1[y].items():
        first.setdefault(s, y); last_[s] = y; confs[s][r[2]] += 1
teams, extra_logo = [], []
for s in sorted(NAME, key=lambda s: NAME[s]):
    i = MAP.get(s) or ebyname.get(norm(re.sub(r'\s*\(.*?\)', '', NAME[s])))
    t = dict(id=s, nm=NAME[s], first=first[s], last=last_[s], active=last_[s] == LAST)
    if i and i in ESPN:
        e = ESPN[i]; t['espn'] = i
        if e[2]: t['ab'] = e[2]
        if e[3]: t['c1'] = '#' + e[3]
        if e[4]: t['c2'] = '#' + e[4]
        if os.path.exists(os.path.join(site, 'logos', f'{i}.png')): t['logo'] = f'logos/{i}.png'
        else: extra_logo.append(i)
    D1conf = [r[2] for y in SEASONS for ss, r in D1[y].items() if ss == s]
    t['cf'] = D1[last_[s]][s][2]
    teams.append(t)
json.dump(extra_logo, open(os.path.join(raw, 'logo_extra.json'), 'w'))
TI = {t['id']: k for k, t in enumerate(teams)}

# ---------------- write ----------------
os.makedirs(os.path.join(site, 'games'), exist_ok=True)
for f in glob.glob(os.path.join(site, 'games', '*.json')): os.remove(f)
dec = defaultdict(list)
for g in games:
    def idx(t):
        if t.startswith('~'):
            if t not in X: X[t] = len(X)
            return -1 - X[t]
        return TI[t]
    r = [int(g[0]), idx(g[2]), idx(g[3]), g[4], g[5], g[6], g[7], g[8] or 0, g[9] or 0]
    el = EL.get(id(g))
    if el: r += [round(el[0]), round(el[1]), round(el[2], 1)]
    dec[(g[1] - 1) // 10 * 10].append(r)   # 1990s file holds seasons 1991..2000 (season = year it ends)
for k, v in dec.items():
    json.dump(v, open(os.path.join(site, 'games', f'{k}.json'), 'w', encoding='utf8'), separators=(',', ':'))
json.dump(teams, open(os.path.join(site, 'teams.json'), 'w', encoding='utf8'), separators=(',', ':'))
json.dump(seasons, open(os.path.join(site, 'seasons.json'), 'w', encoding='utf8'), separators=(',', ':'))
json.dump({y: v for y, v in POLL.items()}, open(os.path.join(site, 'polls.json'), 'w', encoding='utf8'), separators=(',', ':'))
json.dump(NC, open(os.path.join(site, 'ncaa.json'), 'w', encoding='utf8'), separators=(',', ':'))
others = [k[1:] for k, _ in sorted(X.items(), key=lambda kv: kv[1])]
gseasons = sorted({g[1] for g in d1g})
meta = dict(K=K, HFA=HFA, regress=REG, newTeam=NEW, perElo=round(b, 5), sd=round(sd, 2), lastDate=max(g[0] for g in games),
            firstSeason=SEASONS[0], lastSeason=LAST, firstGames=FIRST_G, gameSeasons=gseasons, games=len(games),
            decades=sorted(dec), others=others, mu=MU, logloss=round(best[0], 4))
json.dump(meta, open(os.path.join(site, 'meta.json'), 'w', encoding='utf8'), separators=(',', ':'))
print('teams', len(teams), 'seasons', len(seasons), 'non-D1 opponents', len(X), 'extra logos needed', len(extra_logo))
