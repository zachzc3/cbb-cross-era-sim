"""Fetch pre-1950 season pages from mcubed.net's men's basketball yearly records.

mcubed.net (Matt's site) collects every game for schools in a set of conferences,
typed in from the schools' media guides. We use it only for seasons before
1949-50, where Sports-Reference has no daily scores.

usage: python -I scripts/fetch_mcubed.py raw/mcubed [last_season]
Saves raw/mcubed/index.html, raw/mcubed/<code>/index.html and
raw/mcubed/<code>/<season>.html. Existing files are skipped.
"""
import os, re, sys, time, urllib.request

BASE = 'https://mcubed.net/ncaab/'
UA = 'Mozilla/5.0 (cbb-cross-era-sim history fetch)'
DELAY = 1.5
out = sys.argv[1]
LAST = int(sys.argv[2]) if len(sys.argv) > 2 else 1949


def get(url, path):
    if os.path.exists(path):
        return open(path, encoding='utf-8', errors='replace').read()
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            body = urllib.request.urlopen(req, timeout=60).read().decode('latin-1')
            break
        except Exception as e:
            print('retry', url, e, flush=True)
            time.sleep(30 * (attempt + 1))
    else:
        print('FAILED', url, flush=True)
        return ''
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(body)
    time.sleep(DELAY)
    return body


idx = get(BASE + 'series/index.shtml', os.path.join(out, 'index.html'))
codes = []
for code, name in re.findall(r'<a href="([a-z0-9]+)/index\.shtml">([^<]+)', idx):
    if code not in [c for c, _ in codes]:
        codes.append((code, name.strip()))
print(len(codes), 'teams', flush=True)

for n, (code, name) in enumerate(codes, 1):
    yi = get(f'{BASE}yearly/{code}/index.shtml', os.path.join(out, code, 'index.html'))
    years = sorted({int(y) for y in re.findall(r'href="(\d{4})\.shtml"', yi)})
    early = [y for y in years if y <= LAST]
    for y in early:
        get(f'{BASE}yearly/{code}/{y}.shtml', os.path.join(out, code, f'{y}.html'))
    print(n, code, name, len(early), 'seasons', flush=True)
print('done', flush=True)
