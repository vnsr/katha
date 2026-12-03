#!/usr/bin/env python3
"""Write manuscript/SERIES_PLAN.md from data/series.json (run tools/build.py first)."""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = json.load(open(os.path.join(ROOT, 'data/series.json'), encoding='utf-8'))
out = [f"# {s['series']}: the ten-volume plan", '', f"*{s['series_tag']}*", '', s['series_intro'], '']
for v in s['volumes']:
    status = f"**Written** · {v.get('words', 0):,} words · {v.get('print_pages', v.get('pages', ''))} pages in print" if v['status'] == 'ready' else '*Planned*'
    out += [f"## Volume {v['n']}: {v['title']}", '', f"*{v['subtitle']}* · {v['era']} · {status}", '', f"> {v['tagline']}", '', v['synopsis'], '']
    for c in v['chapters']:
        lbl = f"Chapter {c['num']}" if c.get('kind', 'chapter') == 'chapter' else c['num']
        out.append(f"- **{lbl}: {c['title']}**" + (f" — {c['teaser']}" if c.get('teaser') else ''))
    out.append('')
open(os.path.join(ROOT, 'manuscript/SERIES_PLAN.md'), 'w', encoding='utf-8').write('\n'.join(out))
print('SERIES_PLAN.md written')
