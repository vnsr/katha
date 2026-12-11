#!/usr/bin/env python3
"""Build Katha's data files from the plain-text sources.

    python3 tools/build.py            # writes data/*.json and sw.js

Sources:
  content/series.txt     the ten-volume plan
  content/learn.txt      interactive sessions
  content/explore.txt    gods, timelines, places, festivals, glossary, trees
  content/characters.txt who's who (appearances are found in the chapters)
  content/festival_dates.txt  festival dates for the calendar and data/festivals.ics
  manuscript/volN/*.md   chapters of every volume marked "status: ready"

The pilgrim map (data/map.json) is drawn by tools/make_map.mjs when Node is available
(run `npm install` in tools/ once).
"""
import json, re, sys, glob, os, math, shutil, subprocess, unicodedata, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = open(os.path.join(ROOT, 'VERSION')).read().strip()
WPM = 230          # reading speed for "min" estimates
WORDS_PER_PAGE = 250  # trade-paperback page estimate
errors = []

def err(msg):
    errors.append(msg)

def slug(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')

def kv(line):
    k, _, v = line.partition(':')
    return k.strip(), v.strip()

# ---------------------------------------------------------------- series
def parse_series():
    txt = open(os.path.join(ROOT, 'content/series.txt'), encoding='utf-8').read()
    head, *blocks = re.split(r'^=== vol (\d+)\s*$', txt, flags=re.M)
    series = {}
    for line in head.splitlines():
        if line.strip() and not line.startswith('#') and ':' in line:
            k, v = kv(line); series[k] = v
    vols = []
    for i in range(0, len(blocks), 2):
        n = int(blocks[i]); body = blocks[i + 1]
        v = {'n': n, 'chapters': []}
        for line in body.splitlines():
            if not line.strip() or line.startswith('#'):
                continue
            if line.startswith('ch:'):
                num, title, teaser = [p.strip() for p in line[3:].split('|')]
                v['chapters'].append({'num': num, 'title': title, 'teaser': teaser})
            else:
                k, val = kv(line); v[k] = val
        vols.append(v)
    series['volumes'] = vols
    return series

# ---------------------------------------------------------------- manuscript
FM = re.compile(r'^---\n(.*?)\n---\n', re.S)

def parse_quiz(block, where):
    qs = []; cur = None
    for line in block.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith('?'):
            cur = {'q': s[1:].strip(), 'o': [], 'a': None, 'why': ''}; qs.append(cur)
        elif s.startswith('- ') and cur:
            cur['o'].append(s[2:].strip())
        elif s.startswith('* ') and cur:
            cur['a'] = len(cur['o']); cur['o'].append(s[2:].strip())
        elif s.startswith('=') and cur:
            cur['why'] = s[1:].strip()
        else:
            err(f'{where}: stray quiz line: {s[:60]}')
    for q in qs:
        if q['a'] is None or len(q['o']) < 2:
            err(f"{where}: quiz question lacks a correct answer or options: {q['q'][:60]}")
    return qs

def words_of(md):
    plain = re.sub(r'[*_>#:`\[\]]', ' ', md)
    return len(re.findall(r"[A-Za-zÀ-ɏऀ-ॿ']+", plain))

def parse_manuscript(n):
    files = sorted(glob.glob(os.path.join(ROOT, f'manuscript/vol{n}/*.md')))
    sections = []
    for f in files:
        raw = open(f, encoding='utf-8').read().replace('\r\n', '\n')
        m = FM.match(raw)
        if not m:
            err(f'{f}: missing front matter'); continue
        meta = dict(kv(l) for l in m.group(1).splitlines() if ':' in l)
        body = raw[m.end():]
        quiz = []
        qm = re.search(r'^:::quiz\s*\n(.*?)^:::\s*$', body, flags=re.S | re.M)
        if qm:
            quiz = parse_quiz(qm.group(1), os.path.basename(f))
            body = body[:qm.start()] + body[qm.end():]
        body = body.strip() + '\n'
        # basic structure checks
        opens = len(re.findall(r'^:::[a-z]+', body, flags=re.M))
        closes = len(re.findall(r'^:::\s*$', body, flags=re.M))
        if opens != closes:
            err(f'{os.path.basename(f)}: {opens} callouts opened but {closes} closed')
        w = words_of(body)
        sections.append({
            'id': meta.get('id'), 'kind': meta.get('kind', 'chapter'),
            'num': meta.get('num', ''), 'part': meta.get('part', ''),
            'title': meta.get('title', ''), 'era': meta.get('era', ''),
            'teaser': meta.get('teaser', ''), 'words': w,
            'mins': max(1, round(w / WPM)), 'md': body, 'quiz': quiz,
        })
    ids = [s['id'] for s in sections]
    if len(ids) != len(set(ids)):
        err(f'vol{n}: duplicate section ids')
    return sections

# ---------------------------------------------------------------- learn
def parse_learn():
    txt = open(os.path.join(ROOT, 'content/learn.txt'), encoding='utf-8').read()
    tracks, sessions = [], []
    for blk in re.split(r'^=== ', txt, flags=re.M)[1:]:
        header, _, body = blk.partition('\n')
        kind, ident = header.split()
        if kind == 'track':
            t = {'id': ident}
            for line in body.splitlines():
                if line.strip() and not line.startswith('#'):
                    k, v = kv(line); t[k] = v
            t['sessions'] = []; tracks.append(t)
            continue
        meta_part, *steps_raw = re.split(r'^--- ', body, flags=re.M)
        s = {'id': ident, 'steps': []}
        for line in meta_part.splitlines():
            if line.strip() and not line.startswith('#'):
                k, v = kv(line); s[k] = int(v) if k in ('mins', 'xp') else v
        for st in steps_raw:
            first, _, rest = st.partition('\n')
            typ, _, title = first.partition(':')
            typ = typ.strip(); title = title.strip(); rest = rest.strip('\n')
            step = {'t': typ}
            if typ == 'card':
                step.update(title=title, body=rest)
            elif typ == 'reveal':
                lines = rest.split('\n')
                step.update(prompt=title, body=lines[0], answer='\n'.join(lines[1:]).strip())
            elif typ == 'mcq':
                opts, a, why = [], None, ''
                for l in rest.splitlines():
                    if l.startswith('* '): a = len(opts); opts.append(l[2:])
                    elif l.startswith('- '): opts.append(l[2:])
                    elif l.startswith('why:'): why = l[4:].strip()
                if a is None: err(f'{ident}: mcq without answer: {title[:50]}')
                step.update(q=title, o=opts, a=a, why=why)
            elif typ == 'tf':
                d = dict(kv(l) for l in rest.splitlines() if ':' in l)
                if d.get('answer') not in ('true', 'false'): err(f'{ident}: tf without answer')
                step.update(q=title, a=d.get('answer') == 'true', why=d.get('why', ''))
            elif typ == 'order':
                items = [l.strip() for l in rest.splitlines() if l.strip()]
                step.update(prompt=title, items=items)
            elif typ == 'match':
                pairs = [[p.strip() for p in l.split(' = ', 1)] for l in rest.splitlines() if ' = ' in l]
                step.update(prompt=title, pairs=pairs)
            elif typ == 'reflect':
                step.update(prompt=title)
            elif typ == 'summary':
                step.update(points=[l[2:].strip() for l in rest.splitlines() if l.startswith('- ')])
            else:
                err(f'{ident}: unknown step type {typ}')
            s['steps'].append(step)
        sessions.append(s)
    tmap = {t['id']: t for t in tracks}
    for s in sessions:
        if s.get('track') not in tmap: err(f"{s['id']}: unknown track")
        else: tmap[s['track']]['sessions'].append(s['id'])
    return {'tracks': tracks, 'sessions': sessions}

# ---------------------------------------------------------------- explore
def parse_explore():
    txt = open(os.path.join(ROOT, 'content/explore.txt'), encoding='utf-8').read()
    out = {'deities': [], 'trees': []}
    # line tables
    sections = re.split(r'^## (\w+)\s*$', txt, flags=re.M)
    pre = sections[0]
    tables = {}
    for i in range(1, len(sections), 2):
        name = sections[i]; body = sections[i + 1]
        body = body.split('\n=== ')[0]  # stop at next block
        rows = [l for l in body.splitlines() if l.strip() and not l.startswith('#') and not l.startswith('===')]
        tables[name] = [[c.strip() for c in r.split('|')] for r in rows]
    cols = {
        'avatars': ['name', 'dev', 'form', 'yuga', 'deed', 'ref'],
        'mythic': ['when', 'title', 'text', 'ref'],
        'history': ['year', 'title', 'text'],
        'places': ['name', 'cat', 'loc', 'deity', 'note', 'ref', 'geo'],
        'festivals': ['name', 'month', 'approx', 'months', 'deity', 'story', 'how', 'ref'],
        'glossary': ['term', 'dev', 'meaning'],
        'seeds': ['title', 'text', 'ref'],
    }
    for k, c in cols.items():
        rows = []
        for r in tables.get(k, []):
            if len(r) != len(c):
                err(f'explore {k}: expected {len(c)} columns, got {len(r)}: {r[0][:40]}')
                continue
            d = dict(zip(c, r))
            if k == 'festivals':
                d['months'] = [int(x) for x in d['months'].split(',')]
            if k == 'places':
                try:
                    d['lat'], d['lon'] = (round(float(x), 4) for x in d.pop('geo').split(','))
                except ValueError:
                    err(f'explore places: bad lat,lon for {d["name"]}'); continue
                d['id'] = slug(d['name'])
            rows.append(d)
        out[k] = rows
    # deity and tree blocks
    for blk in re.split(r'^=== ', txt, flags=re.M)[1:]:
        header, _, body = blk.partition('\n')
        kind, ident = header.split()
        body = body.split('\n## ')[0]
        if kind == 'deity':
            d = {'id': ident}
            for line in body.splitlines():
                if line.strip() and not line.startswith('#') and ':' in line:
                    k, v = kv(line); d[k] = v
            d['stories'] = [dict(zip(['ref', 'label'], [x.strip() for x in s.split('|', 1)]))
                            for s in d.get('stories', '').split(';') if s.strip()]
            out['deities'].append(d)
        elif kind == 'tree':
            meta, nodes = {}, []
            for line in body.splitlines():
                if not line.strip() or line.startswith('#'):
                    continue
                if line.lstrip().startswith('- '):
                    depth = (len(line) - len(line.lstrip())) // 2
                    nodes.append([depth, line.strip()[2:]])
                elif ':' in line:
                    k, v = kv(line); meta[k] = v
            out['trees'].append({'id': ident, **meta, 'nodes': nodes})
    return out

# ---------------------------------------------------------------- who's who
STORY_KINDS = ('prologue', 'chapter', 'interlude', 'epilogue')

def parse_characters(story_secs, explore):
    rows = []
    for line in open(os.path.join(ROOT, 'content/characters.txt'), encoding='utf-8'):
        line = line.rstrip('\n')
        if not line.strip() or line.startswith('#'):
            continue
        parts = [c.strip() for c in line.split('|')]
        if len(parts) != 4:
            err(f'characters: expected 4 columns: {line[:50]}'); continue
        name, aliases, group, desc = parts
        rows.append({'id': slug(name), 'name': name, 'group': group, 'desc': desc,
                     'aliases': [a.strip() for a in aliases.split(',') if a.strip()]})
    # only the story itself counts, not the boxes that name sources and festivals
    bodies = [(sid, re.sub(r'^:::\w+.*?^:::[ \t]*$', '', md, flags=re.S | re.M)) for sid, md in story_secs]
    deity_by_name = {d['name']: d['id'] for d in explore['deities']}
    for c in rows:
        pats = sorted([c['name']] + c['aliases'], key=len, reverse=True)
        rx = re.compile(r'(?<![\w-])(?:' + '|'.join(re.escape(x) for x in pats) + r')(?![\w-])'
                        r'(?! (?:Purana|Upapurana|Yuga|Samhita|Upanishad|Sukta|Khanda|Stotram))')
        c['refs'] = [[sid, n] for sid, body in bodies if (n := len(rx.findall(body)))]
        if not c['refs']:
            err(f"characters: {c['name']} appears in no chapter")
        if c['name'] in deity_by_name:
            c['deity'] = deity_by_name[c['name']]
    groups = {'gods', 'goddesses', 'sages', 'mortals', 'asuras', 'beings', 'frame'}
    for c in rows:
        if c['group'] not in groups:
            err(f"characters: {c['name']} has unknown group {c['group']}")
    if len({c['id'] for c in rows}) != len(rows):
        err('characters: duplicate names')
    return rows

# ---------------------------------------------------------------- festival dates and calendar file
def parse_festival_dates(explore):
    by_name = {f['name']: f for f in explore['festivals']}
    source = ''
    for line in open(os.path.join(ROOT, 'content/festival_dates.txt'), encoding='utf-8'):
        line = line.rstrip('\n')
        if line.startswith('source:'):
            source = line.split(':', 1)[1].strip(); continue
        if not line.strip() or line.startswith('#'):
            continue
        parts = [c.strip() for c in line.split('|')]
        if len(parts) != 3 or parts[0] not in by_name:
            err(f'festival_dates: unknown festival or bad line: {line[:60]}'); continue
        name, dates, note = parts
        occ = []
        for part in dates.split(';'):
            part = part.strip(); main = None
            if '@' in part:
                part, main = part.split('@')
            s, _, e = part.partition('..')
            e = e or s
            try:
                ds, de = datetime.date.fromisoformat(s), datetime.date.fromisoformat(e)
                dm = datetime.date.fromisoformat(main) if main else ds
            except ValueError:
                err(f'festival_dates: bad date in {name}: {part}'); continue
            if not ds <= dm <= de:
                err(f'festival_dates: {name}: dates out of order'); continue
            occ.append({'s': s, 'e': e, 'main': dm.isoformat()})
        by_name[name]['dates'] = occ
        if note:
            by_name[name]['note'] = note
    return source

def ics_text(s):
    return s.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n')

def ics_fold(line):
    out, cur = [], b''
    for ch in line:
        b = ch.encode('utf-8')
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode('utf-8')); cur = b''
        cur += b
    out.append(cur.decode('utf-8'))
    return '\r\n '.join(out)

def write_ics(explore):
    stamp = '20261201T000000Z'   # fixed, so rebuilding does not change the file
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Katha//Festival calendar//EN', 'CALSCALE:GREGORIAN',
             'METHOD:PUBLISH', 'X-WR-CALNAME:Katha festivals', 'X-WR-TIMEZONE:Asia/Kolkata']
    n = 0
    for f in explore['festivals']:
        for o in f.get('dates', []):
            end = datetime.date.fromisoformat(o['e']) + datetime.timedelta(days=1)
            desc = f['story'] + ' ' + f['how']
            if o['s'] != o['e']:
                desc += ' Main day: ' + datetime.date.fromisoformat(o['main']).strftime('%-d %B') + '.'
            if f.get('note'):
                desc += ' ' + f['note'] + '.'
            lines += ['BEGIN:VEVENT', f"UID:{slug(f['name'])}-{o['s']}@katha", f'DTSTAMP:{stamp}',
                      f"DTSTART;VALUE=DATE:{o['s'].replace('-', '')}", f"DTEND;VALUE=DATE:{end.strftime('%Y%m%d')}",
                      'SUMMARY:' + ics_text(f['name'].replace(' · ', ' / ')), 'DESCRIPTION:' + ics_text(desc),
                      'TRANSP:TRANSPARENT', 'END:VEVENT']
            n += 1
    lines.append('END:VCALENDAR')
    open(os.path.join(ROOT, 'data/festivals.ics'), 'w', encoding='utf-8', newline='').write(
        '\r\n'.join(ics_fold(l) for l in lines) + '\r\n')
    return n

# ---------------------------------------------------------------- main
def main():
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    series = parse_series()
    vol_files = []
    total_words = 0
    story_secs = []
    for v in series['volumes']:
        if v.get('status') in ('ready', 'writing'):
            secs = parse_manuscript(v['n'])
            if not secs:
                err(f"vol {v['n']} is marked {v.get('status')} but has no manuscript"); continue
            words = sum(s['words'] for s in secs)
            total_words += words
            v['words'] = words
            v['pages'] = math.ceil(words / WORDS_PER_PAGE)
            plan = v['chapters']
            v['chapters'] = [{'id': s['id'], 'kind': s['kind'], 'num': s['num'], 'title': s['title'],
                              'part': s['part'], 'teaser': s['teaser'], 'mins': s['mins'],
                              'words': s['words'], 'quiz': len(s['quiz'])} for s in secs]
            if v['status'] == 'writing':
                done = {c['num'] for c in v['chapters'] if c['kind'] == 'chapter'}
                rank = {'front': 0, 'prologue': 1, 'chapter': 2, 'interlude': 2, 'epilogue': 3, 'back': 4}
                # written sections keep their file order; an interlude sorts just after the chapter before it
                last = 0.0
                for c in v['chapters']:
                    if c['kind'] == 'chapter' and str(c['num']).isdigit():
                        last = float(c['num'])
                    c['_k'] = last if c['kind'] == 'chapter' else last + 0.5
                v['chapters'] += [{'num': c['num'], 'title': c['title'], 'teaser': c['teaser'], 'kind': 'chapter',
                                   'planned': True, '_k': float(c['num'])}
                                  for c in plan if c['num'] not in done]
                v['chapters'].sort(key=lambda c: (rank.get(c['kind'], 2), c['_k']))
                for c in v['chapters']:
                    c.pop('_k', None)
            story_secs += [(s['id'], s['md']) for s in secs if s['kind'] in STORY_KINDS]
            fn = f"data/vol{v['n']}.json"
            json.dump({'n': v['n'], 'title': v['title'], 'sections': secs},
                      open(os.path.join(ROOT, fn), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            vol_files.append(fn)
            print(f"vol {v['n']} ({v['status']}): {len(secs)} sections, {words:,} words ≈ {v['pages']} pages")
    series['version'] = VERSION
    learn = parse_learn()
    explore = parse_explore()
    explore['characters'] = parse_characters(story_secs, explore)
    explore['meta'] = {'festival_source': parse_festival_dates(explore)}
    if len({p['id'] for p in explore['places']}) != len(explore['places']):
        err('explore places: duplicate ids')
    for name, obj in (('series', series), ('learn', learn), ('explore', explore)):
        json.dump(obj, open(os.path.join(ROOT, f'data/{name}.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, separators=(',', ':'))
    print(f"learn: {len(learn['tracks'])} tracks, {len(learn['sessions'])} sessions, "
          f"{sum(len(s['steps']) for s in learn['sessions'])} steps")
    print('explore: ' + ', '.join(f'{k} {len(v)}' for k, v in explore.items() if k != 'meta'))
    print(f"festival calendar: {write_ics(explore)} events in data/festivals.ics")
    # pilgrim map (needs Node + tools/node_modules; otherwise the committed data/map.json is checked)
    if shutil.which('node') and os.path.isdir(os.path.join(ROOT, 'tools/node_modules/d3-geo')):
        subprocess.run(['node', os.path.join(ROOT, 'tools/make_map.mjs')], check=True)
    try:
        mp = json.load(open(os.path.join(ROOT, 'data/map.json'), encoding='utf-8'))
        missing = [p['id'] for p in explore['places'] if p['id'] not in mp['pins'] and p['id'] not in mp['off']]
        if missing:
            err('map.json is out of date (run `npm install` in tools/ and build again): ' + ', '.join(missing))
    except FileNotFoundError:
        err('data/map.json is missing (run `npm install` in tools/ and build again)')
    # cross-check references
    ready = {c['id'] for v in series['volumes'] if v.get('status') == 'ready' for c in v['chapters']}
    in_progress = {v['n'] for v in series['volumes'] if v.get('status') == 'writing'}
    sess_ids = {s['id'] for s in learn['sessions']}
    def check_ref(ref, where):
        if not ref: return
        if re.fullmatch(r'vol\d+', ref) or ref in sess_ids: return
        if re.fullmatch(r'v\d+[a-z]\d+', ref):
            vn = int(re.match(r'v(\d+)', ref).group(1))
            vol = next(v for v in series['volumes'] if v['n'] == vn)
            if vol.get('status') == 'ready' and ref not in ready and vn not in in_progress:
                err(f'{where}: reference {ref} not found in manuscript')
            return
        err(f'{where}: bad reference {ref}')
    for d in explore['deities']:
        for s in d['stories']: check_ref(s['ref'], d['id'])
    for k in ('avatars', 'mythic', 'places', 'festivals', 'seeds'):
        for r in explore[k]: check_ref(r.get('ref'), f'{k}:{r.get("name") or r.get("title")}')
    for t in explore['trees']: check_ref(t.get('ref'), 'tree ' + t['id'])
    # service worker
    assets = ['./', 'index.html', 'manifest.webmanifest', 'icon-180.png', 'icon-192.png', 'icon-512.png',
              'data/series.json', 'data/learn.json', 'data/explore.json', 'data/map.json', 'data/festivals.ics'] + vol_files
    sw = open(os.path.join(ROOT, 'tools/sw.template.js'), encoding='utf-8').read()
    # the cache name carries a hash of every cached file, so any change to the content reaches installed phones
    import hashlib
    digest = hashlib.sha256()
    for a in assets:
        if a != './':
            digest.update(a.encode() + b'\0' + open(os.path.join(ROOT, a), 'rb').read())
    build_id = digest.hexdigest()[:10]
    sw = sw.replace('__VERSION__', f'{VERSION}-{build_id}').replace('__ASSETS__', json.dumps(assets))
    open(os.path.join(ROOT, 'sw.js'), 'w', encoding='utf-8').write(sw)
    print(f'version {VERSION} (cache {build_id}); total manuscript words {total_words:,}')
    if errors:
        print('\nPROBLEMS:'); [print(' -', e) for e in errors]; sys.exit(1)
    print('OK')

if __name__ == '__main__':
    main()
