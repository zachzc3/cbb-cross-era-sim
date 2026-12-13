"""Build games/early.json: games before 1949-50 between two programs on this site.

Source: mcubed.net yearly pages (fetched by fetch_mcubed.py), typed in by the
site's owner from schools' media guides, plus NCAA Tournament games from
Sports-Reference brackets (ncaa.json) that mcubed doesn't have.

Run after build.py:  python -I scripts/build_early.py raw .
Rows use the decade-file layout so the page can treat them the same way:
[yyyymmdd, home idx, away idx, home pts, away pts, neutral, kind, 0, 0, null, null, null]
An unknown day or month is stored as 00. Only games where both schools are in
teams.json are kept.
"""
import collections, html, json, os, re, sys

raw, site = sys.argv[1], sys.argv[2]
LAST = 1949
T = json.load(open(os.path.join(site, 'teams.json'), encoding='utf-8'))
IDX = {t['id']: i for i, t in enumerate(T)}
SR = json.load(open(os.path.join(raw, 'sr_parsed.json'), encoding='utf-8'))


def norm(s):
    s = html.unescape(s).lower().replace('&', ' and ')
    s = re.sub(r'^(saint|st\.?)\s+', 'st ', s)
    s = re.sub(r'\bst\.', 'state', s)
    s = re.sub(r'\buniversity of\b|\buniversity\b|\bcollege\b|\bthe\b', ' ', s)
    return re.sub(r'[^a-z0-9]+', '', s)


NAMES = {}
for t in T:
    NAMES.setdefault(norm(t['nm']), t['id'])
    NAMES.setdefault(norm(t['id'].replace('-', ' ')), t['id'])
for rows in SR['ratings'].values():
    for r in rows:
        if r[0] in IDX:
            NAMES.setdefault(norm(r[1]), r[0])
# mcubed spells some schools out in full
ALIAS = {
    'Brigham Young': 'brigham-young', 'Alabama-Birmingham': 'alabama-birmingham',
    'California Polytechnic': 'cal-poly', 'California State Bakersfield': 'cal-state-bakersfield',
    'California State Fullerton': 'cal-state-fullerton', 'California State Northridge': 'cal-state-northridge',
    'California-Davis': 'california-davis', 'California-Irvine': 'california-irvine',
    'California-Riverside': 'california-riverside', 'California-San Diego': 'california-san-diego',
    'California-Santa Barbara': 'california-santa-barbara', 'Long Beach State': 'long-beach-state',
    'Hawaii': 'hawaii', 'Southern California': 'southern-california', 'UCLA': 'ucla',
    'Louisiana State': 'louisiana-state', 'Mississippi': 'mississippi', 'Ole Miss': 'mississippi',
    'Southern Methodist': 'southern-methodist', 'Texas Christian': 'texas-christian',
    'Central Florida': 'central-florida', 'South Florida': 'south-florida',
    'Florida Atlantic': 'florida-atlantic', 'Texas-San Antonio': 'texas-san-antonio',
    'Nevada-Las Vegas': 'nevada-las-vegas', 'Miami (FL)': 'miami-fl', 'Miami (OH)': 'miami-oh',
    'Pittsburgh': 'pittsburgh', 'Saint Joseph\'s': 'saint-josephs', 'Saint Louis': 'saint-louis',
    'St. Bonaventure': 'st-bonaventure', 'St. John\'s': 'st-johns-ny', 'Loyola (IL)': 'loyola-il',
    'Loyola Chicago': 'loyola-il', 'Virginia Commonwealth': 'virginia-commonwealth',
    'Massachusetts': 'massachusetts', 'Western Reserve': 'case-western-reserve',
    'Middle Tennessee State': 'middle-tennessee', 'Weber': 'weber-state', 'Penn': 'pennsylvania', 'Pennsylvania': 'pennsylvania',
}
for k, v in ALIAS.items():
    if v in IDX:
        NAMES[norm(k)] = v


def lookup(name):
    hit = NAMES.get(norm(name))
    if not hit and '-' in name:  # mcubed writes branch campuses as "Tennessee-Chattanooga"
        hit = NAMES.get(norm(name.split('-', 1)[1]))
    return hit


# mcubed team codes -> site ids
idx_html = open(os.path.join(raw, 'mcubed', 'index.html'), encoding='utf-8').read()
CODE = {}
for code, name in re.findall(r'<a href="([a-z0-9]+)/index\.shtml">([^<]+)', idx_html):
    CODE.setdefault(code, lookup(name.strip()))
miss = [c for c, v in CODE.items() if not v]
if miss:
    print('mcubed teams not matched:', miss)

LINE = re.compile(r"<span class='hovl'>\s*\((HOME|AWAY|N)\)\s+(\d{4})/(\d\d|\?\?)/(\d\d|\?\?)\s+(.+?)\s+(\d+)\s+-\s+(.+?)\s+(\d+)\s+<b><font[^>]*>\s*([WLT])\s*</font></b>(.*?)</span>")
unmatched = collections.Counter()
others_recs = []  # games against schools that aren't on the site: only one copy exists
recs = []  # (season, date, me, opp, my pts, opp pts, loc, kind, page code)
for code, me in CODE.items():
    d = os.path.join(raw, 'mcubed', code)
    if not me or not os.path.isdir(d):
        continue
    for f in os.listdir(d):
        if not f[:4].isdigit():
            continue
        season = int(f[:4])
        if season > LAST:
            continue
        for m in LINE.finditer(open(os.path.join(d, f), encoding='utf-8').read()):
            loc, yy, mm, dd, _, ms, opp_raw, os_, _, note = m.groups()
            link = re.search(r'href="\.\./([a-z0-9]+)/', opp_raw)
            opp_name = html.unescape(re.sub(r'<[^>]+>', '', opp_raw)).strip()
            opp = CODE.get(link.group(1)) if link else lookup(opp_name)
            if not opp:
                unmatched[opp_name] += 1
                opp = '~' + opp_name
            if opp == me:
                continue
            if mm == '??':
                date = season * 10000
            else:
                date = int(yy) * 10000 + int(mm) * 100 + (0 if dd == '??' else int(dd))
            note = re.sub(r'<[^>]+>', '', note)
            kind = ''
            tm = re.search(r'%%\s*(.*?)\s*%%', note)
            if tm:
                ev = tm.group(1)
                kind = 'n' if 'NCAA' in ev else 'i' if ('NIT' in ev or 'National Invitation' in ev) else 'c' if 'Tournament' in ev else 'p'
            (others_recs if opp[0] == '~' else recs).append((season, date, me, opp, int(ms), int(os_), loc, kind, code))

# NCAA Tournament games from the brackets, used to tag and to fill in
NC = json.load(open(os.path.join(site, 'ncaa.json'), encoding='utf-8'))
ncaa = collections.defaultdict(list)
for y, b in NC.items():
    if int(y) > LAST:
        continue
    for g in b['games']:
        a, ap, bb, bp, dt = g[3], g[4], g[6], g[7], g[8]
        if a in IDX and bb in IDX:
            ncaa[(int(y), frozenset((a, bb)))].append((int(dt.replace('-', '')) if dt else int(y) * 10000, a, bb, ap, bp))

# merge the two schools' copies of each game
groups = collections.defaultdict(list)
for r in recs:
    groups[(r[0], frozenset((r[2], r[3])))].append(r)


def same(a, b):
    sa, sb = sorted((a[4], a[5])), sorted((b[4], b[5]))
    if a[1] % 100 and b[1] % 100 and abs(a[1] - b[1]) <= 3 and (a[1] // 100) == (b[1] // 100):
        return True
    if a[1] % 100 and b[1] % 100 and abs(a[1] - b[1]) > 3:
        return False
    return sa == sb


out, dup, only_one = [], 0, 0
for key, rs in groups.items():
    pages = sorted({r[8] for r in rs})
    keep, merged = [r for r in rs if r[8] == pages[0]], set()
    for r in rs:
        if r[8] == pages[0]:
            continue
        hit = next((i for i, k in enumerate(keep) if i not in merged and k[8] != r[8] and same(k, r)), None)
        if hit is None:
            keep.append(r)
        else:
            merged.add(hit)
            dup += 1
    if len(pages) == 2:
        only_one += len(keep) - len(merged)
    for k in keep:
        season, date, me, opp, ms, os_, loc, kind = k[:8]
        for n in ncaa.get(key, []):
            if abs(n[0] - date) <= 3 or (date % 100 == 0 and sorted((ms, os_)) == sorted((n[3], n[4]))):
                kind = 'n'
        neutral = 1 if loc == 'N' or kind == 'n' else 0
        h, a, hs, as_ = (me, opp, ms, os_) if loc != 'AWAY' else (opp, me, os_, ms)
        out.append([date, IDX[h], IDX[a], hs, as_, neutral, kind, 0, 0, None, None, None])

added = 0
for (y, pair), gs in ncaa.items():
    have = groups.get((y, pair), [])
    for dt, a, b, ap, bp in gs:
        if any(abs(dt - r[1]) <= 3 or (r[1] % 100 == 0 and sorted((r[4], r[5])) == sorted((ap, bp))) for r in have):
            continue
        out.append([dt, IDX[a], IDX[b], ap, bp, 1, 'n', 0, 0, None, None, None])
        added += 1

OTH = {}
for season, date, me, opp, ms, os_, loc, kind, code in others_recs:
    o = -1 - OTH.setdefault(opp[1:], len(OTH))
    h, a, hs, as_ = (IDX[me], o, ms, os_) if loc != 'AWAY' else (o, IDX[me], os_, ms)
    out.append([date, h, a, hs, as_, 1 if loc == 'N' else 0, kind, 0, 0, None, None, None])

out.sort(key=lambda r: (r[0], r[1]))
seasons = sorted({r[0] // 10000 + (1 if r[0] // 100 % 100 >= 7 else 0) for r in out})
with open(os.path.join(site, 'games', 'early.json'), 'w', encoding='utf-8') as f:
    json.dump({'others': list(OTH), 'g': out}, f, separators=(',', ':'))

# ---------------- seasons before 1949-50, from Sports-Reference school pages ----------------
# NCAA results scored as build.py does: 8 title, 7 runner-up, 6 Final Four, 5 Elite Eight ...
RES = {}
for ys, b in NC.items():
    y = int(ys)
    if y > LAST:
        continue
    lost, wins, losses, seed = {}, collections.Counter(), collections.Counter(), {}
    for g in b['games']:
        seed.setdefault(g[3], g[2]); seed.setdefault(g[6], g[5])
        if g[10] == 'x':
            continue
        wins[g[3]] += 1; losses[g[6]] += 1
        lost[g[6]] = 1 if g[1] < 0 else max(2, 7 - (b['mx'] - g[1]))
    for t in seed:
        RES[(t, y)] = [seed[t], 8 if t == b['champ'] else lost.get(t, 0), wins[t], losses[t]]
POLLS = json.load(open(os.path.join(site, 'polls.json'), encoding='utf-8'))
APS = {}
for ys, p in POLLS.items():
    y = int(ys)
    if y > LAST:
        continue
    fin = len(p['w']) - 1 if p['w'] and p['w'][-1].lower()[:4] in ('fina', 'post') else None
    for t, rk in p['r'].items():
        on = [x for x in rk if x]
        APS[(t, y)] = dict(ap0=rk[0] if p['w'] and p['w'][0].lower().startswith('pre') else 0, ap=rk[fin] if fin is not None and len(rk) > fin else 0,
                           apb=min(on) if on else 0, ap1=sum(1 for x in rk if x == 1), apw=len(on))

ROW = re.compile(r'<tr[^>]*>(.*?)</tr>', re.S)
CELL = re.compile(r'data-stat="([^"]+)"[^>]*>(.*?)</t[dh]>', re.S)
srows, no_page, NCROWS = [], [], []  # NCROWS: (cf, season, w, l, cw, cl) for every season, for the conference chart
for t in T:
    path = os.path.join(raw, 'sr', 'schools', t['id'] + '.html')
    if not os.path.exists(path):
        no_page.append(t['id'])
        continue
    seen = set()
    for row in ROW.findall(open(path, encoding='utf-8').read()):
        c = dict(CELL.findall(row))
        m = re.search(r'>(\d{4})-(\d\d)<', c.get('season', ''))
        if not m or not c.get('wins', '').isdigit():
            continue
        y = int(m.group(1)) + 1
        if y in seen:
            continue
        seen.add(y)
        txt = lambda k: html.unescape(re.sub(r'<[^>]+>', '', c.get(k, ''))).strip()
        if c.get('wins_conf', '').isdigit() and c.get('losses_conf', '').isdigit():
            NCROWS.append((txt('conf_abbr'), y, int(c['wins']), int(c['losses']), int(c['wins_conf']), int(c['losses_conf'])))
        if y > LAST:
            continue
        r = dict(id=t['id'], s=y, nm=t['nm'], cf=txt('conf_abbr'), w=int(c['wins']), l=int(c['losses']))
        if c.get('wins_conf', '').isdigit():
            r['cw'], r['cl'] = int(c['wins_conf']), int(c['losses_conf'])
        for k, k2 in (('pts_per_g', 'pf'), ('opp_pts_per_g', 'pa')):
            try: r[k2] = float(txt(k))
            except ValueError: pass
        co = re.findall(r'([^,()]+?)\s*\((\d+)-(\d+)\)', txt('coaches'))
        if co:
            r['co'] = [[n.strip(), int(w), int(l)] for n, w, l in co]
        if (t['id'], y) in APS: r.update(APS[(t['id'], y)])
        n = RES.get((t['id'], y))
        if n: r.update(sd=n[0], nr=n[1], nw=n[2], nl=n[3])
        srows.append({k: v for k, v in r.items() if v not in (None, '', 0) or k in ('w', 'l', 'cw', 'cl')})
srows.sort(key=lambda r: (r['id'], r['s']))
with open(os.path.join(site, 'early_seasons.json'), 'w', encoding='utf-8') as f:
    json.dump(srows, f, separators=(',', ':'))
titles = collections.Counter(r['id'] for r in srows if r.get('nr') == 8)
print(len(srows), 'early seasons for', len({r['id'] for r in srows}), 'programs; no school page for', len(no_page),
      '; titles', sum(titles.values()), 'first season', min((r['s'] for r in srows), default=None))
print(len(recs), 'mcubed lines with two site teams;', dup, 'duplicates merged;', only_one,
      'games in only one school\'s guide;', added, 'NCAA bracket games added;', len(out), 'games',
      seasons[:1], 'to', seasons[-1:])
print('top unmatched opponent names:', unmatched.most_common(60))

# ---------------- non-conference records of today's power conferences, every season ----------------
# Each league is traced through its earlier names. Every season uses the same measure: members'
# overall record minus their conference record, from Sports-Reference's school pages.
def lineage(cf, y):
    if not cf: return None
    if cf.startswith('Big Ten') or cf == 'Western': return 'Big Ten'
    if cf.startswith(('PCC', 'Pac-')) or cf == 'AAWU': return 'Pac-12'
    if cf in ('Big 6', 'Big 7', 'Big 8') or cf.startswith('Big 12') or (cf == 'MVC' and y <= 1928): return 'Big 12'
    if cf.startswith('SEC'): return 'SEC'
    if cf.startswith('ACC') or (cf == 'Southern' and y <= 1953): return 'ACC'
    if cf.startswith('Big East'): return 'Big East'
    return None


NCR = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, collections.Counter()]))
for cf, y, w, l, cw, cl in NCROWS:
    lg = lineage(cf, y)
    if lg:
        x = NCR[lg][y]; x[0] += w - cw; x[1] += l - cl; x[2][cf] += 1
out_nc = {lg: {y: [x[0], x[1], x[2].most_common(1)[0][0]] for y, x in sorted(NCR[lg].items()) if x[0] + x[1] >= 10} for lg in NCR}
with open(os.path.join(site, 'conf_nonconf.json'), 'w', encoding='utf-8') as f:
    json.dump(out_nc, f, separators=(',', ':'))
print('non-conference records:', {lg: (min(v), max(v), len(v)) for lg, v in out_nc.items()})
