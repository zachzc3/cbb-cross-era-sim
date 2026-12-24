"""Weekly refresh of the current season: results, Elo, ratings, AP poll, coaches and, once it is over, the NCAA bracket.
Works from a fresh clone.

python3 -I scripts/refresh.py              # check, then update the site files
python3 -I scripts/refresh.py --dry-run    # check and report, change nothing

Standard library only. Everything is built in raw/stage and checked there; the site files are only written if every
check passes. Only the season meta.json calls lastSeason is read. Earlier seasons come from this repo and never change,
and neither do the Elo settings, which build.py picks from every season at once.

- Results: ESPN's scoreboard, every day of the season so far (fetch_espn.py), checked against Sports-Reference's records.
- Ratings, AP poll, coaches: this season's three Sports-Reference pages (parse_sr.py). They can run a day or two behind,
  so later wins and losses are added from the results. If a page can't be read, the published figures are kept.
- Conferences' records against everyone else (conf_nonconf.json): this season's are counted from the results.
- NCAA bracket: Sports-Reference's page, added when all 67 games have been played. Until then tournament games are only
  marked as NCAA games.

Exit code 0: updated, or nothing new (the last line says which). Anything else: nothing was changed.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STAGE = os.path.join(ROOT, 'raw', 'stage')
RAW = os.path.join(STAGE, 'raw')
SR = 'https://www.sports-reference.com/cbb/'
BRACKET = 67                # games in the NCAA Tournament
MAX_OFF = 10                # teams whose record may differ from Sports-Reference's (it leaves out the odd game)
MAX_CHANGED = 25            # published results that may change or vanish in one run


def fail(msg):
    raise SystemExit(f'STOPPED, nothing changed: {msg}')


def load(f):
    return json.load(open(os.path.join(ROOT, f), encoding='utf8'))


def save(f, o):
    p = os.path.join(STAGE, f)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, 'w', encoding='utf8'), separators=(',', ':'))


def season_of(d):
    return d // 10000 + (d // 100 % 100 >= 7)


def espn_games(season, by_espn):
    """Finished games of the season with a Division I team: [date, home, away, hs, as, neutral, kind, home rank, away rank]."""
    first = date(season - 1, 10, 25)
    last = min(date.today(), date(season, 4, 20))
    out = os.path.join(RAW, 'espn')
    r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'fetch_espn.py'), out, f'{first:%Y%m%d}', f'{last:%Y%m%d}'],
                       capture_output=True, text=True, timeout=1500)
    if r.returncode:
        fail('fetch_espn.py failed: ' + r.stderr.strip()[-300:])
    names = json.load(open(os.path.join(out, 'teams.json'), encoding='utf8'))
    games, late = {}, []
    d = first
    while d <= last:
        day = f'{d:%Y%m%d}'
        f = os.path.join(out, 'days', day + '.json')
        if not os.path.exists(f):
            fail(f'could not read the ESPN scoreboard of {day} (site.api.espn.com)')
        for g in json.load(open(f, encoding='utf8')):
            h, a = (by_espn.get(i) or '~' + (names.get(i) or ['?'])[0] for i in (g[5], g[7]))
            if h[0] == '~' == a[0]:
                continue
            if not g[11] or g[6] is None or g[8] is None or g[6] == g[8]:
                if d < date.today() and (g[6] or g[8]):
                    late.append(f'{day} {a} at {h}')
                continue
            note, kind = g[4].upper(), ''
            if g[1] == 3:
                kind = 'n' if note.startswith('NCAA ') else 'i' if 'NIT' in note and 'TIP' not in note else 'p'
            elif g[3] and d.month == 3 and note:
                kind = 'c'
            games[day, frozenset((h, a)), g[6] + g[8]] = [int(day), h, a, g[6], g[8], 1 if kind == 'n' else g[2], kind, g[9], g[10]]
        d += timedelta(days=1)
    for x in late:
        print('Not finished on ESPN, left out:', x)
    return sorted(games.values(), key=lambda g: (g[0], g[1], g[2]))


def sports_reference(season, bracket):
    """This season's Sports-Reference pages through parse_sr.py: {ratings, polls, coaches, ncaa}, a part missing if unread."""
    src = os.path.join(RAW, 'sr')
    jobs = [(k, f'seasons/men/{season}-{k}.html') for k in ('ratings', 'polls', 'coaches')]
    if bracket:
        jobs.append(('ncaa', f'postseason/men/{season}-ncaa.html'))
    for kind, path in jobs:
        os.makedirs(os.path.join(src, kind))
        err = None
        for wait in (3.5, 15, 30):
            time.sleep(wait)        # Sports-Reference asks for no more than 20 requests a minute
            try:
                req = urllib.request.Request(SR + path, headers={'User-Agent': 'sports-history-data-builder/1.0'})
                page = urllib.request.urlopen(req, timeout=60).read()
                open(os.path.join(src, kind, f'{season}.html'), 'wb').write(page)
                err = None
                break
            except Exception as e:
                err = e
                if getattr(e, 'code', 0) in (403, 404, 429):
                    break           # refused: don't push
        if err:
            print(f'Sports-Reference could not be read ({SR}{path}: {err})')
            break
    out = os.path.join(RAW, 'sr_parsed.json')
    r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'parse_sr.py'), src, out], capture_output=True, text=True, timeout=300)
    if r.returncode:
        fail('parse_sr.py failed: ' + r.stderr.strip()[-300:])
    P = json.load(open(out, encoding='utf8'))
    return {k: v[str(season)] for k, v in P.items() if str(season) in v}


def process_bracket(b):
    """The bracket in ncaa.json's form and {slug: [seed, result, wins, losses]}; the same steps as build.py."""
    gs = b['games']
    nr = max((g[1] for g in gs if g[0] != 'national' and g[1] >= 0), default=-1) + 1
    gr = lambda g: -1 if g[1] < 0 else (g[1] if g[0] != 'national' else nr + g[1])
    mx = max(map(gr, gs))
    lost, wins, losses, seed, out = {}, Counter(), Counter(), {}, []
    for g in sorted(gs, key=gr):
        r = gr(g)
        seed.setdefault(g[3], g[2])
        seed.setdefault(g[6], g[5])
        lost[g[6]] = 1 if r < 0 else max(2, 7 - (mx - r))
        wins[g[3]] += 1
        losses[g[6]] += 1
        out.append([g[0], r, *g[2:10], ''])
    champ = next((g[3] for g in gs if gr(g) == mx and g[3] not in lost), None)
    res = {s: [seed[s], 8 if s == champ else lost.get(s, 0), wins[s], losses[s]] for s in seed}
    return dict(regions=b['regions'], nr=nr, mx=mx, champ=champ, games=out, field=len(seed)), res


def tally(games, through=99999999):
    rec = defaultdict(lambda: [0, 0])
    for g in games:
        if g[0] <= through:
            home = g[3] > g[4]
            rec[g[1]][not home] += 1
            rec[g[2]][home] += 1
    return rec


def elo(games, start, meta):
    """Run the season's Division I games; adds [home Elo, away Elo, home change] to each. {slug: [Elo after each game]}."""
    cur, path, into = dict(start), defaultdict(list), {}
    for g in games:
        if g[1][0] == '~' or g[2][0] == '~':
            continue
        eh, ea = cur[g[1]], cur[g[2]]
        dif = eh - ea + (0 if g[5] else meta['HFA'])
        p = 1 / (1 + 10 ** (-dif / 400))
        won = g[3] > g[4]
        ch = meta['K'] * ((abs(g[3] - g[4]) + 3) ** 0.8) / (7.5 + 0.006 * (dif if won else -dif)) * (won - p)
        if g[6] == 'n':
            into.setdefault(g[1], eh)
            into.setdefault(g[2], ea)
        cur[g[1]], cur[g[2]] = eh + ch, ea - ch
        path[g[1]].append(cur[g[1]])
        path[g[2]].append(cur[g[2]])
        g += [round(eh), round(ea), round(ch, 1)]
    return path, into


def outside(games, conf, names):
    """Each conference's record outside its regular-season conference games: {conference: [wins, losses, name]}. Conference
    tournament games count, as in the older seasons (overall minus conference record on Sports-Reference)."""
    rec = {c: [0, 0] for c in names}
    for g in games:
        h, a = conf.get(g[1]), conf.get(g[2])
        if h == a and g[6] != 'c':
            continue
        won = g[3] > g[4]
        if h in rec:
            rec[h][not won] += 1
        if a in rec:
            rec[a][won] += 1
    return {c: [*r, c] for c, r in rec.items() if sum(r)}


def next_version(html):
    old = re.search(r"const DATA_V='([^']+)'", html).group(1)
    v = max(f'{date.today():%Y%m%d}', old[:8])
    return next(v + c for c in 'abcdefghijklmnopqrstuvwxyz' if v + c > old)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(RAW)
    meta, teams, seasons, polls, ncaa = (load(f + '.json') for f in ('meta', 'teams', 'seasons', 'polls', 'ncaa'))
    cur = meta['lastSeason']
    gfile = f'games/{(cur - 1) // 10 * 10}.json'
    stored = load(gfile)
    past = [g for g in stored if season_of(g[0]) != cur]
    old_rows = {r['id']: r for r in seasons if r['s'] == cur}
    index = {t['id']: i for i, t in enumerate(teams)}
    others = {n: i for i, n in enumerate(meta['others'])}
    name = lambda i: teams[i]['id'] if i >= 0 else '~' + meta['others'][-1 - i]
    old = {(g[0], frozenset((name(g[1]), name(g[2])))): g for g in stored if season_of(g[0]) == cur}

    # results
    by_espn = {t['espn']: t['id'] for t in teams if t['id'] in old_rows and t.get('espn')}
    if len(by_espn) != len(old_rows):
        fail(f'{len(old_rows) - len(by_espn)} teams of this season have no ESPN id in teams.json')
    print('Reading ESPN, one page a day of the season', flush=True)
    games = espn_games(cur, by_espn)
    # ESPN sometimes renames a non-Division I school; the published name stays
    opponent = {(d, i): next(iter(k - {i})) for (d, k) in old for i in k if i[0] != '~' and next(iter(k - {i}))[0] == '~'}
    twice = Counter((g[0], t) for g in games for t in g[1:3])
    for g in games:
        for n, t in ((1, g[2]), (2, g[1])):
            if g[n][0] == '~' and (g[0], frozenset(g[1:3])) not in old and twice[g[0], t] == 1:
                g[n] = opponent.get((g[0], t), g[n])
    new = {(g[0], frozenset(g[1:3])): g for g in games}
    line = lambda g: f'{g[0]}  {g[2]} {g[4]} at {g[1]} {g[3]}' + (' (neutral)' if g[5] else '') + (f' [{g[6]}]' if g[6] else '')
    was = lambda g: line([g[0], name(g[1]), name(g[2]), *g[3:]])
    added = [g for k, g in new.items() if k not in old]
    changed = [(k, g) for k, g in new.items() if k in old and (name(old[k][1]), *old[k][3:7]) != (g[1], *g[3:7])]
    gone = [k for k in old if k not in new]
    if len(gone) + len(changed) > MAX_CHANGED:
        fail(f'{len(changed)} published results would change and {len(gone)} would vanish, e.g. '
             + '; '.join(was(old[k]) for k in (gone + [k for k, _ in changed])[:4]))

    # ratings, poll, coaches, bracket
    print('Reading Sports-Reference', flush=True)
    played = sum(g[6] == 'n' for g in games)
    P = sports_reference(cur, played >= BRACKET and str(cur) not in ncaa)
    clean = lambda s: (s or '').replace('\ufffd', '\u2013')
    if 'ratings' in P:
        keys = ('id', 'nm', 'cf', 'w', 'l', 'pf', 'pa', 'sos', 'off', 'df', 'srs')
        base = [dict(zip(keys, r), nm=clean(r[1]), s=cur) for r in P['ratings']]
        if {r['id'] for r in base} != set(old_rows) or len(base) != len(old_rows):
            fail(f"Sports-Reference's Division I list changed: {sorted({r['id'] for r in base} ^ set(old_rows))[:8]}")
        if any(r[k] is None for r in base for k in keys):
            fail("figures are missing from Sports-Reference's ratings page")
    else:
        base = [dict(r) for r in old_rows.values()]

    # the last day those records include, then add the games after it
    days = sorted({g[0] for g in games})
    def off(day):
        rec = tally(games, day)
        return [r['id'] for r in base if rec[r['id']] != [r['w'], r['l']]]
    through = min(reversed(days[-30:]), key=lambda d: len(off(d)))
    differ = off(through)
    if len(differ) > MAX_OFF:
        fail(f'{len(differ)} team records differ from Sports-Reference, e.g. {differ[:6]}')
    later = tally([g for g in games if g[0] > through])

    if 'polls' in P:
        prev = polls.get(str(cur), {}).get('w', [])
        if len(P['polls']['weeks']) < len(prev):
            fail('the AP poll page has fewer weeks than the published poll')
        unknown = set(P['polls']['ranks']) - set(old_rows)
        if unknown:
            fail(f'the AP poll has unknown teams: {sorted(unknown)}')
        polls[str(cur)] = dict(w=P['polls']['weeks'], r=P['polls']['ranks'])
    poll = polls.get(str(cur), {'w': [], 'r': {}})
    coach = defaultdict(list)
    for c in P.get('coaches', []):
        coach[c[1]].append([c[0], c[2] or 0, c[3] or 0])
    use_coaches = len(coach) >= 0.95 * len(old_rows)
    if 'coaches' in P and not use_coaches:
        print('The coaches page is incomplete, so the published coaches are kept')

    result = {}
    if P.get('ncaa'):
        gs = P['ncaa']['games']
        if len(gs) == BRACKET and all(g[4] is not None and g[7] is not None for g in gs):
            b, result = process_bracket(P['ncaa'])
            if not b['champ'] or b['nr'] != 4 or b['mx'] != 5 or set(result) - set(old_rows):
                fail('the NCAA bracket page could not be understood')
            tagged = {frozenset(g[1:3]) for g in games if g[6] == 'n'}
            if {frozenset((g[3], g[6])) for g in gs} != tagged:
                fail("ESPN's NCAA Tournament games differ from Sports-Reference's bracket")
            ncaa[str(cur)] = b
        else:
            print('The NCAA bracket page is not complete yet')
    elif str(cur) in ncaa:
        result = {i: [r['sd'], r['nr'], r['nw'], r['nl']] for i, r in old_rows.items() if 'nr' in r}

    # Elo
    start = {i: r['e0'] for i, r in old_rows.items() if 'e0' in r}
    missing = {t for g in games for t in g[1:3] if g[1][0] != '~' != g[2][0]} - set(start)
    if missing:
        fail(f'no starting Elo for {sorted(missing)}')
    path, into = elo(games, start, meta)
    first_new = min([g[0] for g in added] + [k[0] for k, _ in changed] + [k[0] for k in gone], default=99999999)
    drift = [k for k, g in new.items() if k in old and k[0] < first_new and len(g) > 9 and abs(g[9] - old[k][9]) > 1]
    if drift:
        fail(f'Elo no longer matches the published ratings before {first_new} ({len(drift)} games)')

    # season rows, in build.py's order of fields
    count = Counter(t for g in games for t in g[1:3])
    rows, moves = [], []
    for r in base:
        i, before = r['id'], old_rows[r['id']]
        co = [list(c) for c in (coach[i] if use_coaches and coach[i] else before.get('co', []))]
        w, l = later[i]
        if len(co) == 1 and co[0][1:] == [r['w'], r['l']]:
            co[0][1:] = [r['w'] + w, r['l'] + l]
        if [c[0] for c in co] != [c[0] for c in before.get('co', [])]:
            moves.append(f"{r['nm']}: {', '.join(c[0] for c in before.get('co', [])) or 'none'} -> {', '.join(c[0] for c in co)}")
        row = {k: r[k] for k in ('id', 's', 'nm', 'cf', 'w', 'l', 'pf', 'pa', 'sos', 'off', 'df', 'srs')}
        row.update(w=r['w'] + w, l=r['l'] + l)
        e = path.get(i)
        if e:
            row.update(e0=start[i], e1=round(e[-1], 1), pk=round(max(e), 1), lo=round(min(e), 1))
        elif 'e0' in before:
            row['e0'] = before['e0']
        rk = poll['r'].get(i)
        if rk:
            on = [x for x in rk if x]
            fin = len(poll['w']) - 1 if poll['w'][-1].lower()[:4] in ('fina', 'post') else None
            row.update(ap0=rk[0] if poll['w'][0].lower().startswith('pre') else 0, ap=rk[fin] if fin is not None and len(rk) > fin else 0,
                       apb=min(on) if on else 0, ap1=rk.count(1), apw=len(on))
        if i in result:
            row.update(zip(('sd', 'nr', 'nw', 'nl'), result[i]))
        if i in into:
            row['et'] = round(into[i], 1)
        if co:
            row['co'] = co
        row['g'] = count[i]
        rows.append(row)
    if sum('co' in r for r in rows) < sum('co' in r for r in old_rows.values()):
        fail('some teams would lose their coach')

    # write the stage
    def idx(t):
        if t[0] != '~':
            return index[t]
        if t[1:] not in others:
            others[t[1:]] = len(others)
            meta['others'].append(t[1:])
        return -1 - others[t[1:]]
    known = len(others)
    out = [[g[0], idx(g[1]), idx(g[2]), *g[3:]] for g in games]
    first = next((n for n, g in enumerate(stored) if season_of(g[0]) == cur), len(stored))
    if stored[:first] != past:
        fail(f'{gfile} is not in date order')
    meta['games'] += len(out) - len(old)
    meta['lastDate'] = str(max(g[0] for g in games))
    pf = [r['pf'] for r in rows if r['pf']]
    meta['mu'][str(cur)] = round(sum(pf) / len(pf), 2)
    data = {gfile: past + out, 'seasons.json': [r for r in seasons if r['s'] != cur] + rows, 'polls.json': polls, 'ncaa.json': ncaa,
            'meta.json': meta}
    away = load('conf_nonconf.json')
    now = outside(games, {r['id']: r['cf'] for r in rows}, list(away))
    data['conf_nonconf.json'] = {c: {**{y: v for y, v in seasons_.items() if y != str(cur)}, **({str(cur): now[c]} if c in now else {})}
                                 for c, seasons_ in away.items()}
    where = [n for n, r in enumerate(seasons) if r['s'] == cur]
    if where != list(range(len(seasons) - len(old_rows), len(seasons))):
        fail('seasons.json does not end with the current season')
    for f, o in data.items():
        save(f, o)
    update = [f for f in data if json.load(open(os.path.join(STAGE, f), encoding='utf8')) != load(f)]

    print('\n=== Report ===')
    print(f'New games: {len(added)}' + (f', {min(g[0] for g in added)} to {max(g[0] for g in added)}' if added else ''))
    for g in added[-8:]:
        print('  ' + line(g))
    for k, g in changed:
        print(f'Corrected: {was(old[k])}  ->  {line(g)}')
    for k in gone:
        print(f'Removed: {was(old[k])}')
    if len(others) > known:
        print('New non-Division I opponents:', ', '.join(meta['others'][known:]))
    src = 'Sports-Reference' if 'ratings' in P else 'the published records'
    print(f'Records match {src} through {through}' + (f", except {', '.join(differ)}" if differ else ''))
    print(f"AP poll: {poll['w'][-1] if poll['w'] else 'none'}")
    print(f'Coaches: {len(moves)} changes')
    for m in moves:
        print('  ' + m)
    if str(cur) in ncaa:
        print(f"NCAA champion: {ncaa[str(cur)]['champ']}")
        if len(poll['w']) and poll['w'][-1].lower()[:4] in ('fina', 'post'):
            print('SEASON OVER: the bracket and the final poll are in')
    if not update:
        print(f"\nNOTHING NEW: data already runs through {meta['lastDate']}")
        return
    page = os.path.join(ROOT, 'index.html')
    html = open(page, encoding='utf8', newline='').read()
    v = next_version(html)
    html, n = re.subn(r"const DATA_V='[^']+'", f"const DATA_V='{v}'", html)
    if n != 1:
        fail('DATA_V was not found once in index.html')
    if args.dry_run:
        print(f"\nDRY RUN: would update {', '.join(update)} through {meta['lastDate']}, DATA_V {v}")
        return
    for f in update:
        shutil.copyfile(os.path.join(STAGE, f), os.path.join(ROOT, f))
    open(page, 'w', encoding='utf8', newline='').write(html)
    print(f"\nUPDATED: games through {meta['lastDate']}, DATA_V {v}")


if __name__ == '__main__':
    main()
