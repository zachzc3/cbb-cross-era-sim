"""Fetch each program's Sports-Reference school index (every season back to its first).

usage: python -I scripts/fetch_sr_schools.py raw/sr/schools teams.json
Saves raw/sr/schools/<id>.html. Existing files are skipped. Sports-Reference
allows 20 requests a minute, so this waits 3.3 s between requests.
"""
import json, os, sys, time, urllib.request, urllib.error

out, teams = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
UA = 'Mozilla/5.0 (cbb-cross-era-sim history fetch)'
for n, t in enumerate(json.load(open(teams, encoding='utf-8')), 1):
    path = os.path.join(out, t['id'] + '.html')
    if os.path.exists(path):
        continue
    url = f"https://www.sports-reference.com/cbb/schools/{t['id']}/men/"
    while True:
        try:
            body = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60).read().decode('utf-8', 'replace')
            break
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print('429, waiting an hour', flush=True)
                time.sleep(3600)
                continue
            print('HTTP', e.code, url, flush=True)
            body = ''
            break
        except Exception as e:
            print('retry', url, e, flush=True)
            time.sleep(30)
    if body:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(body)
    print(n, t['id'], len(body), flush=True)
    time.sleep(3.3)
print('done', flush=True)
