"""96px team logos from ESPN's public logo CDN, as on the CFB site.

python -I scripts/fetch_logos.py <ids.json: [espn id, ...]> logos [cfb logos dir to copy from]
Writes logos/<espn id>.png; ids already present are skipped.
"""
import json, os, shutil, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

ids, out = json.load(open(sys.argv[1], encoding='utf8')), sys.argv[2]
cfb = sys.argv[3] if len(sys.argv) > 3 else None
os.makedirs(out, exist_ok=True)


def one(i):
    f = os.path.join(out, f'{i}.png')
    if os.path.exists(f): return 'have'
    if cfb and os.path.exists(os.path.join(cfb, f'{i}.png')):
        shutil.copy(os.path.join(cfb, f'{i}.png'), f); return 'copied'
    u = f'https://a.espncdn.com/combiner/i?img=/i/teamlogos/ncaa/500/{i}.png&h=96&w=96'
    for a in range(3):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read()
            if len(b) > 200: open(f, 'wb').write(b); return 'got'
            return 'none'
        except Exception:
            time.sleep(3)
    return 'fail'


from collections import Counter
with ThreadPoolExecutor(6) as ex:
    print(Counter(ex.map(one, ids)))
