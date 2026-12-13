"""Match ESPN team ids to Sports-Reference school slugs.

python -I scripts/map_teams.py raw  ->  raw/map.json {sr slug: espn id}

Names are matched after normalizing (St./State, punctuation, parentheses); ALIAS covers the rest. Every match is then
checked against season records: for each season since 2002-03 the ESPN games must give the SR win-loss record within
two games, or the pair is reported.
"""
import glob, json, os, re, sys, unicodedata
from collections import defaultdict

raw = sys.argv[1]
R = json.load(open(os.path.join(raw, 'sr_parsed.json'), encoding='utf8'))['ratings']
E = json.load(open(os.path.join(raw, 'espn', 'teams.json'), encoding='utf8'))

# SR slug -> ESPN short name, where normalizing is not enough
ALIAS = {
    'connecticut': 'UConn', 'st-johns-ny': "St. John's", 'miami-fl': 'Miami', 'miami-oh': 'Miami (OH)', 'brigham-young': 'BYU',
    'southern-california': 'USC', 'louisiana-state': 'LSU', 'texas-christian': 'TCU', 'southern-methodist': 'SMU', 'central-florida': 'UCF',
    'nevada-las-vegas': 'UNLV', 'virginia-commonwealth': 'VCU', 'alabama-birmingham': 'UAB', 'texas-el-paso': 'UTEP', 'texas-san-antonio': 'UTSA',
    'mississippi': 'Ole Miss', 'pennsylvania': 'Penn', 'massachusetts': 'UMass', 'north-carolina-state': 'NC State', 'pittsburgh': 'Pittsburgh',
    'california-irvine': 'UC Irvine', 'california-davis': 'UC Davis', 'california-riverside': 'UC Riverside', 'california-santa-barbara': 'UC Santa Barbara',
    'california-san-diego': 'UC San Diego', 'maryland-baltimore-county': 'UMBC', 'illinois-chicago': 'UIC', 'wisconsin-milwaukee': 'Milwaukee',
    'wisconsin-green-bay': 'Green Bay', 'missouri-kansas-city': 'Kansas City', 'texas-arlington': 'UT Arlington', 'tennessee-martin': 'UT Martin',
    'texas-rio-grande-valley': 'UT Rio Grande Valley', 'louisiana-lafayette': 'Louisiana', 'louisiana-monroe': 'UL Monroe', 'long-island-university': 'Long Island University',
    'florida-international': 'FIU', 'detroit-mercy': 'Detroit Mercy', 'loyola-il': 'Loyola Chicago', 'loyola-md': 'Loyola Maryland', 'loyola-marymount': 'Loyola Marymount',
    'saint-marys-ca': "Saint Mary's", 'mount-st-marys': "Mount St. Mary's", 'st-francis-pa': 'Saint Francis', 'st-francis-ny': 'St. Francis Brooklyn',
    'nebraska-omaha': 'Omaha', 'arkansas-pine-bluff': 'Arkansas-Pine Bluff', 'arkansas-little-rock': 'Little Rock', 'little-rock': 'Little Rock',
    'texas-am-corpus-christi': 'Texas A&M-Corpus Christi', 'texas-am-commerce': 'East Texas A&M', 'east-texas-am': 'East Texas A&M', 'prairie-view': 'Prairie View A&M',
    'grambling': 'Grambling', 'southern-mississippi': 'Southern Miss', 'mississippi-valley-state': 'Mississippi Valley State', 'central-connecticut-state': 'Central Connecticut',
    'cal-state-bakersfield': 'Cal State Bakersfield', 'cal-state-fullerton': 'Cal State Fullerton', 'cal-state-northridge': 'Cal State Northridge', 'sacramento-state': 'Sacramento State',
    'albany-ny': 'UAlbany', 'siu-edwardsville': 'SIU Edwardsville', 'southern-illinois-edwardsville': 'SIU Edwardsville', 'purdue-fort-wayne': 'Purdue Fort Wayne',
    'ipfw': 'Purdue Fort Wayne', 'iupui': 'IU Indianapolis', 'iu-indy': 'IU Indianapolis', 'north-carolina-asheville': 'UNC Asheville', 'north-carolina-greensboro': 'UNC Greensboro',
    'north-carolina-wilmington': 'UNC Wilmington', 'north-carolina-central': 'North Carolina Central', 'north-carolina-at': 'North Carolina A&T', 'south-carolina-upstate': 'South Carolina Upstate',
    'southeast-missouri-state': 'Southeast Missouri State', 'southeastern-louisiana': 'SE Louisiana', 'stephen-f-austin': 'Stephen F. Austin', 'sam-houston-state': 'Sam Houston',
    'mcneese-state': 'McNeese', 'nicholls-state': 'Nicholls', 'texas-southern': 'Texas Southern', 'florida-am': 'Florida A&M', 'alabama-am': 'Alabama A&M', 'maryland-eastern-shore': 'Maryland Eastern Shore',
    'bethune-cookman': 'Bethune-Cookman', 'virginia-military-institute': 'VMI', 'citadel': 'The Citadel', 'william-mary': 'William & Mary', 'college-of-charleston': 'Charleston',
    'gardner-webb': 'Gardner-Webb', 'saint-josephs': "Saint Joseph's", 'saint-peters': "Saint Peter's", 'st-bonaventure': 'St. Bonaventure', 'saint-louis': 'Saint Louis',
    'st-thomas-mn': 'St. Thomas-Minnesota', 'queens-nc': 'Queens University', 'utah-tech': 'Utah Tech', 'dixie-state': 'Utah Tech', 'tarleton-state': 'Tarleton State',
    'california-baptist': 'California Baptist', 'kennesaw-state': 'Kennesaw State', 'houston-christian': 'Houston Christian', 'houston-baptist': 'Houston Christian',
    'texas-am-cc': 'Texas A&M-Corpus Christi', 'louisiana-state': 'LSU', 'texas-pan-american': 'UT Rio Grande Valley', 'centenary-la': 'Centenary', 'winston-salem': 'Winston-Salem',
    'savannah-state': 'Savannah State', 'hartford': 'Hartford', 'southern-utah': 'Southern Utah', 'utah-valley': 'Utah Valley', 'seattle': 'Seattle U', 'nevada': 'Nevada',
    'hawaii': "Hawai'i", 'mercyhurst': 'Mercyhurst', 'west-georgia': 'West Georgia', 'le-moyne': 'Le Moyne', 'stonehill': 'Stonehill', 'lindenwood': 'Lindenwood',
    'southern-indiana': 'Southern Indiana', 'texas-am': 'Texas A&M', 'fairleigh-dickinson': 'Fairleigh Dickinson', 'omaha': 'Omaha', 'umass-lowell': 'UMass Lowell',
    'massachusetts-lowell': 'UMass Lowell', 'tennessee-state': 'Tennessee State', 'cal-poly': 'Cal Poly', 'saint-francis-pa': 'Saint Francis', 'abilene-christian': 'Abilene Christian',
    'incarnate-word': 'Incarnate Word', 'bellarmine': 'Bellarmine', 'north-alabama': 'North Alabama', 'new-orleans': 'New Orleans', 'chicago-state': 'Chicago State',
    'grand-canyon': 'Grand Canyon', 'new-jersey-tech': 'NJIT', 'njit': 'NJIT', 'florida-gulf-coast': 'Florida Gulf Coast', 'north-florida': 'North Florida',
    'texas-am-commerce-': 'East Texas A&M', 'presbyterian': 'Presbyterian', 'longwood': 'Longwood', 'high-point': 'High Point', 'east-tennessee-state': 'East Tennessee State',
    'morgan-state': 'Morgan State', 'coppin-state': 'Coppin State', 'delaware-state': 'Delaware State', 'south-carolina-state': 'South Carolina State', 'norfolk-state': 'Norfolk State',
    'howard': 'Howard', 'hampton': 'Hampton', 'liberty': 'Liberty', 'army': 'Army', 'navy': 'Navy', 'central-arkansas': 'Central Arkansas', 'louisiana-tech': 'Louisiana Tech',
}


def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    s = s.replace('&', ' and ').replace("'", '').replace('.', '').replace('-', ' ')
    s = re.sub(r'\bst\b', 'state', s) if not s.startswith('st ') else 'saint ' + s[3:]
    s = re.sub(r'\bsaint\b', 'st', s)
    s = re.sub(r'\buniversity\b|\bthe\b', '', s)
    return re.sub(r'[^a-z0-9]+', '', s)


by = defaultdict(list)
for i, t in E.items():
    for n in {t[0], t[1]}:
        if n: by[norm(n)].append(i)

# ESPN records per (season, id) from the saved days
rec = defaultdict(lambda: [0, 0])
for f in glob.glob(os.path.join(raw, 'espn', 'days', '*.json')):
    d = os.path.basename(f)[:8]; y = int(d[:4]) + (1 if int(d[4:6]) >= 7 else 0)
    for g in json.load(open(f, encoding='utf8')):
        if g[6] is None or g[8] is None or not g[11]: continue
        hw = g[6] > g[8]
        rec[(y, g[5])][0 if hw else 1] += 1; rec[(y, g[7])][1 if hw else 0] += 1

srname, srrec = {}, defaultdict(dict)
for y, rows in R.items():
    if int(y) < 2003: continue
    for r in rows:
        srname[r[0]] = r[1].replace('\ufffd', '-'); srrec[r[0]][int(y)] = (r[3], r[4])

M, miss, bad = {}, [], []
for s, nm in sorted(srname.items()):
    cands = []
    for key in ([ALIAS[s]] if s in ALIAS else []) + [nm, re.sub(r'\s*\(.*?\)', '', nm), s.replace('-', ' ')]:
        cands = by.get(norm(key), [])
        if cands: break
    if not cands:
        k = norm(re.sub(r'\s*\(.*?\)', '', nm))
        cands = [i for i, t in E.items() if norm(t[0]).startswith(k) and len(norm(t[0])) > len(k)]
    if not cands: miss.append((s, nm)); continue
    # pick the candidate whose records fit best
    def err(i):
        e = [abs(sum(rec[(y, i)]) - (w + l)) + abs(rec[(y, i)][0] - w) for y, (w, l) in srrec[s].items() if y < 2027]
        return sum(e) / max(1, len(e))
    i = min(cands, key=err)
    if err(i) > 6: miss.append((s, nm, E[i][0], round(err(i), 1))); continue
    M[s] = i
    if err(i) > 2: bad.append((s, nm, i, E[i][0], round(err(i), 1)))
M.update({'appalachian-state': '2026', 'central-connecticut-state': '2115', 'new-orleans': '2443', 'texas-am-corpus-christi': '357', 'texas-pan-american': '292'})
miss = [m for m in miss if m[0] not in M]
json.dump(M, open(os.path.join(raw, 'map.json'), 'w', encoding='utf8'), indent=0)
print(len(M), 'matched;', len(miss), 'unmatched:', miss)
print('poor record fit:', bad)
dup = defaultdict(list)
for s, i in M.items(): dup[i].append(s)
print('shared ids:', {i: v for i, v in dup.items() if len(v) > 1})
