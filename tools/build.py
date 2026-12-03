#!/usr/bin/env python3
"""Build Katha's data files from the plain-text sources.

    python3 tools/build.py            # writes data/*.json and sw.js

Sources:
  content/series.txt     the ten-volume plan
  content/learn.txt      interactive sessions
  content/explore.txt    gods, timelines, places, festivals, glossary, trees
  manuscript/volN/*.md   chapters of every volume marked "status: ready"
"""
import json, re, sys, glob, os, math

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = open(os.path.join(ROOT, 'VERSION')).read().strip()
WPM = 230          # reading speed for "min" estimates
WORDS_PER_PAGE = 250  # trade-paperback page estimate
errors = []

def err(msg):
    errors.append(msg)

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
        'places': ['name', 'cat', 'loc', 'deity', 'note', 'ref'],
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

# ---------------------------------------------------------------- main
def main():
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    series = parse_series()
    vol_files = []
    total_words = 0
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
            fn = f"data/vol{v['n']}.json"
            json.dump({'n': v['n'], 'title': v['title'], 'sections': secs},
                      open(os.path.join(ROOT, fn), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            vol_files.append(fn)
            print(f"vol {v['n']} ({v['status']}): {len(secs)} sections, {words:,} words ≈ {v['pages']} pages")
    series['version'] = VERSION
    learn = parse_learn()
    explore = parse_explore()
    for name, obj in (('series', series), ('learn', learn), ('explore', explore)):
        json.dump(obj, open(os.path.join(ROOT, f'data/{name}.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, separators=(',', ':'))
    print(f"learn: {len(learn['tracks'])} tracks, {len(learn['sessions'])} sessions, "
          f"{sum(len(s['steps']) for s in learn['sessions'])} steps")
    print('explore: ' + ', '.join(f'{k} {len(v)}' for k, v in explore.items()))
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
              'data/series.json', 'data/learn.json', 'data/explore.json'] + vol_files
    sw = open(os.path.join(ROOT, 'tools/sw.template.js'), encoding='utf-8').read()
    sw = sw.replace('__VERSION__', VERSION).replace('__ASSETS__', json.dumps(assets))
    open(os.path.join(ROOT, 'sw.js'), 'w', encoding='utf-8').write(sw)
    print(f'version {VERSION}; total manuscript words {total_words:,}')
    if errors:
        print('\nPROBLEMS:'); [print(' -', e) for e in errors]; sys.exit(1)
    print('OK')

if __name__ == '__main__':
    main()
