"""Parse Sports-Reference season pages saved by fetch_sr.py.

python -I scripts/parse_sr.py raw/sr raw/sr_parsed.json

{ratings: {year: [[slug, name, conf, w, l, pts/g, opp/g, sos, osrs, dsrs, srs], ...]},
  polls:   {year: {weeks: [label, ...], ranks: {slug: [rank or 0 per week]}, names: {slug: name}}},
  coaches: {year: [[coach, slug, w, l, ap pre, ap final, ncaa note], ...]},
  ncaa:    {year: {regions: [name, ...], games: [[region, round, seed1, slug1, pts1, seed2, slug2, pts2, date, site], ...], names: {slug: name}}}}
"""
import glob, html, json, os, re, sys

src, outp = sys.argv[1:3]


def table(h, tid):
    i = h.find(f'id="{tid}"')
    if i < 0:
        # SR hides some tables in comments
        m = re.search(r'<!--\s*(<div[^>]*>\s*)?(<table[^>]*id="%s".*?</table>)' % re.escape(tid), h, re.S)
        return m.group(2) if m else ''
    return h[i:h.find('</table>', i)]


def cells(tr):
    out = {}
    for m in re.finditer(r'<t[dh][^>]*data-stat="([^"]*)"[^>]*>(.*?)</t[dh]>', tr, re.S):
        raw = m.group(2); href = re.search(r'href=["\']/cbb/schools/([^/"\']+)/', raw)
        out[m.group(1)] = (html.unescape(re.sub(r'<[^>]+>', '', raw)).replace('\xa0', ' ').strip(), href.group(1) if href else None)
    return out


def num(x, f=float):
    try: return f(x)
    except Exception: return None


def ratings(h):
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', table(h, 'ratings'), re.S):
        c = cells(tr)
        if 'school_name' not in c or not c['school_name'][1]: continue
        g = lambda k, f=float: num(c.get(k, ('',))[0], f)
        rows.append([c['school_name'][1], c['school_name'][0].replace('NCAA', '').strip(), c.get('conf_abbr', ('',))[0], g('wins', int), g('losses', int),
                     g('pts_per_g'), g('opp_pts_per_g'), g('sos'), g('srs_off'), g('srs_def'), g('srs')])
    return rows


def polls(h):
    t = table(h, 'ap-polls')
    trs = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S)
    weeks, ranks, names = [], {}, {}
    for tr in trs:
        c = cells(tr)
        if 'school' not in c: continue
        if not c['school'][1]:
            if not weeks: weeks = [c[k][0] for k in sorted((k for k in c if k.startswith('week')), key=lambda k: int(k[4:]))]
            continue
        s = c['school'][1]; names[s] = c['school'][0]
        ranks[s] = [num(c[k][0], int) or 0 for k in sorted((k for k in c if k.startswith('week')), key=lambda k: int(k[4:]))]
    return dict(weeks=weeks, ranks=ranks, names=names)


def coaches(h):
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', table(h, 'coaches'), re.S):
        c = cells(tr)
        if 'coach' not in c or not c.get('school', ('', None))[1]: continue
        g = lambda k, f=int: num(c.get(k, ('',))[0], f)
        rows.append([c['coach'][0].rstrip(' *'), c['school'][1], g('wins_seas'), g('losses_seas'), g('ap_pre'), g('ap_post'), c.get('ncaa_seas', ('',))[0]])
    return rows


def ncaa(h):
    regions = re.findall(r"<div class='(?:current)?'><a>([^<]+)</a></div>", h)
    out, names = [], {}
    marks = [m.start() for m in re.finditer(r'<div id="bracket"', h)]
    end = h.find("id='all_all_tourney'") if "id='all_all_tourney'" in h else len(h)
    for k, st in enumerate(marks):
        rid = re.findall(r"<div id='([a-z0-9_]+)'", h[:st]); reg = rid[-1] if rid else str(k)
        body = h[st: marks[k + 1] if k + 1 < len(marks) else end]
        pre = h[h.rfind("<div id='%s'" % reg, 0, st): st]
        for p in [x for q in re.findall(r'<p>(.*?)</p>', pre, re.S) for x in q.split('<br>')]:          # First Four / opening-round games
            t = re.findall(r"<strong>(\d+)</strong>\s*(<strong>)?<a href='/cbb/schools/([^/]+)/[^']*'>([^<]*)</a>\s*<a href='/cbb/boxscores/(\d{4}-\d{2}-\d{2})[^']*'>(\d+)</a>", p)
            site = re.search(r"<small>at ([^<]+)</small>", p)
            if len(t) == 2:
                for x in t: names[x[2]] = html.unescape(x[3])
                w, l = (t[0], t[1]) if int(t[0][5]) >= int(t[1][5]) else (t[1], t[0])
                out.append([reg, -1, int(w[0]), w[2], int(w[5]), int(l[0]), l[2], int(l[5]), w[4], html.unescape(site.group(1)) if site else ''])
        rounds = body.split('<div class="round">')[1:]
        for ri, rd in enumerate(rounds):
            for gm in rd.split('<!-- game -->')[1:]:
                teams = re.findall(r'<div( class="winner")?> <!-- team -->(.*?)</div>', gm, re.S)
                if len(teams) < 2: continue
                tt = []
                for win, body2 in teams[:2]:
                    seed = re.search(r'<span>(\d+)</span>', body2)
                    a = re.findall(r'<a href="([^"]+)">([^<]*)</a>', body2)
                    slug = next((re.search(r'/schools/([^/]+)/', u).group(1) for u, _ in a if '/schools/' in u), None)
                    nm = next((html.unescape(t) for u, t in a if '/schools/' in u), '')
                    sc = next((int(t) for u, t in a if '/boxscores/' in u and t.strip().isdigit()), None)
                    if slug: names[slug] = nm
                    tt.append((int(seed.group(1)) if seed else 0, slug, sc, bool(win)))
                date = re.search(r'/boxscores/(\d{4}-\d{2}-\d{2})', gm); site = re.search(r'>at ([^<]+)</a>', gm)
                if tt[0][1] is None or tt[1][1] is None: continue
                if tt[1][3] and not tt[0][3]: tt.reverse()      # winner first
                out.append([reg, ri, tt[0][0], tt[0][1], tt[0][2], tt[1][0], tt[1][1], tt[1][2], date.group(1) if date else '', html.unescape(site.group(1)) if site else ''])
    return dict(regions=regions, games=out, names=names)


R = dict(ratings={}, polls={}, coaches={}, ncaa={})
for kind, fn in (('ratings', ratings), ('polls', polls), ('coaches', coaches), ('ncaa', ncaa)):
    for f in sorted(glob.glob(os.path.join(src, kind, '*.html'))):
        y = os.path.basename(f)[:4]; h = open(f, encoding='utf8').read()
        if not h: continue
        v = fn(h)
        if v and (not isinstance(v, dict) or v.get('games') or v.get('ranks')): R[kind][y] = v
    print(kind, len(R[kind]), 'seasons', min(R[kind], default=''), max(R[kind], default=''))
json.dump(R, open(outp, 'w', encoding='utf8'), separators=(',', ':'))
