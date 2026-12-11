#!/usr/bin/env python3
"""Render a ready volume of The Sanatana Saga as a print-style PDF (WeasyPrint) and an EPUB (pandoc).

    python3 tools/make_book.py 1 OUTDIR [FONTDIR]

Needs: weasyprint, pandoc, playwright + Chrome (for the cover image). Run tools/build.py first.
Fonts: Crimson Text, Source Sans 3 and Tiro Devanagari Sanskrit (pass FONTDIR if not installed).
"""
import json, os, re, sys, html, subprocess, tempfile, asyncio

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'books')
FONTDIR = sys.argv[3] if len(sys.argv) > 3 else ''
os.makedirs(OUT, exist_ok=True)

series = json.load(open(os.path.join(ROOT, 'data/series.json'), encoding='utf-8'))
vol = json.load(open(os.path.join(ROOT, f'data/vol{N}.json'), encoding='utf-8'))
explore = json.load(open(os.path.join(ROOT, 'data/explore.json'), encoding='utf-8'))
V = next(v for v in series['volumes'] if v['n'] == N)
NEXT = next((v for v in series['volumes'] if v['n'] == N + 1), None)
WORDS = ['One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten']
CALLOUT = {'roots': 'Roots', 'today': 'Living today', 'word': 'Word', 'remember': 'Remember', 'aside': 'Did you know?'}
esc = lambda s: html.escape(str(s or ''), quote=True)

# ------------------------------------------------------------------ markdown (mirrors the app's renderer)
def inline(s):
    s = esc(s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(^|[^*\w])\*(?!\s)(.+?)\*(?!\*)', r'\1<em>\2</em>', s)
    s = re.sub(r'([ऀ-ॿ][ऀ-ॿ\s]*[ऀ-ॿ]|[ऀ-ॿ])', r'<span class="deva">\1</span>', s)
    return s

_DROPCAP = re.compile(r'^(\s*<p>)((?:&quot;|&#34;|&#39;|&ldquo;|&lsquo;|&#8220;|&#8216;|["\'\u201c\u2018(])*)([A-Za-z0-9])')

def dropcap(h):
    """Wrap the first letter (and any opening quote) of the first paragraph in a span.
    WeasyPrint does not shorten the first line for a floated ::first-letter, so the cap is a real element."""
    return _DROPCAP.sub(lambda m: f'{m.group(1)}<span class="dropcap">{m.group(2)}{m.group(3)}</span>', h, count=1)

def md(src):
    lines = (src or '').replace('\r', '').split('\n')
    out, para, lst, quote = [], [], None, []
    def fP():
        nonlocal para
        if para: out.append('<p>' + inline(' '.join(para)) + '</p>'); para = []
    def fL():
        nonlocal lst
        if lst: out.append(f'<{lst[0]}>' + ''.join('<li>' + inline(i) + '</li>' for i in lst[1]) + f'</{lst[0]}>'); lst = None
    def fQ():
        nonlocal quote
        if quote: out.append('<blockquote>' + ''.join('<p>' + inline(q) + '</p>' for q in quote if q) + '</blockquote>'); quote = []
    def fA(): fP(); fL(); fQ()
    i = 0
    while i < len(lines):
        raw = lines[i]; l = raw.rstrip()
        m = re.match(r'^:::(\w+)\s*(.*)$', l)
        if m:
            fA(); inner = []; i += 1
            while i < len(lines) and not re.match(r'^:::\s*$', lines[i]): inner.append(lines[i]); i += 1
            label = CALLOUT.get(m.group(1), m.group(1)) + (' · ' + esc(m.group(2)) if m.group(2) else '')
            out.append(f'<aside class="callout c-{m.group(1)}"><div class="c-label">{label}</div>{md(chr(10).join(inner))}</aside>')
            i += 1; continue
        if not l.strip(): fA(); i += 1; continue
        if l.strip() in ('* * *', '***', '❖'): fA(); out.append('<div class="scene">❖</div>'); i += 1; continue
        h = re.match(r'^(#{1,4})\s+(.*)$', l)
        if h: fA(); lv = min(4, len(h.group(1)) + 2); out.append(f'<h{lv}>{inline(h.group(2))}</h{lv}>'); i += 1; continue
        if l.startswith('>'): fP(); fL(); quote.append(re.sub(r'^>\s?', '', l)); i += 1; continue
        li = re.match(r'^\s*[-*]\s+(.*)$', l); ol = re.match(r'^\s*\d+[.)]\s+(.*)$', l)
        if li or ol:
            fP(); fQ(); t = 'ul' if li else 'ol'
            if not lst or lst[0] != t: fL(); lst = [t, []]
            lst[1].append((li or ol).group(1)); i += 1; continue
        fL(); fQ(); para.append(l.strip()); i += 1
    fA()
    return '\n'.join(out)

def quiz_html(qs):
    if not qs: return ''
    items = ''.join(f'<li><p class="q">{inline(q["q"])}</p><ol class="opts" type="a">' + ''.join(f'<li>{inline(o)}</li>' for o in q['o']) + '</ol></li>' for q in qs)
    ans = ' '.join(f'<b>{k + 1}.</b> ({"abcdefgh"[q["a"]]}) {inline(q["why"])}' for k, q in enumerate(qs))
    return f'<div class="quiz"><h3>Test yourself</h3><ol class="qs">{items}</ol><p class="answers"><b>Answers.</b> {ans}</p></div>'

# ------------------------------------------------------------------ cover art (same motif as the app)
def motif_svg(m, size=260):
    """The volume's emblem, drawn as in the app (index.html, MOTIF), in gold."""
    import math
    f = lambda x: f'{x:.1f}'
    M = {
        'trident': '<path d="M50 8V92M30 14c0 22 9 30 20 30s20-8 20-30M30 14l-4 6m4-6 4 6M70 14l-4 6m4-6 4 6M50 8l-4 7m4-7 4 7" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><path d="M42 58h16l-16 14h16z" fill="none" stroke="currentColor" stroke-width="2"/><path d="M14 30a14 14 0 1 0 14-16 11 11 0 1 1-14 16z" fill="currentColor"/>',
        'lamp': '<path d="M22 62q28 30 56 0z" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round"/><path d="M50 22c10 14 10 26 0 34-10-8-10-20 0-34z" fill="currentColor"/><path d="M50 8v6M30 18l4 5M70 18l-4 5M20 36h6M74 36h6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M30 86h40" stroke="currentColor" stroke-width="2"/>',
        'om': '<circle cx="50" cy="50" r="38" fill="none" stroke="currentColor" stroke-width="1.6"/><text x="50" y="68" text-anchor="middle" font-size="50" fill="currentColor" font-family="Tiro Devanagari Sanskrit,Noto Serif Devanagari,serif">ॐ</text>',
        'bow': '<path d="M34 10Q78 50 34 90" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/><path d="M34 10V90" stroke="currentColor" stroke-width="1.2"/><path d="M14 50H88M88 50l-8-5M88 50l-8 5M14 50l-5-5M14 50l-5 5M20 50l-5-5M20 50l-5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
        'mace': '<circle cx="50" cy="30" r="17" fill="none" stroke="currentColor" stroke-width="2.4"/><path d="M50 13v34M36 22q14 8 28 0M36 38q14-8 28 0" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M50 47V88" stroke="currentColor" stroke-width="4" stroke-linecap="round"/><circle cx="50" cy="6" r="3" fill="currentColor"/><path d="M42 70h16M42 78h16" stroke="currentColor" stroke-width="1.6"/>',
        'dice': '<g transform="rotate(-14 36 46)"><rect x="18" y="28" width="34" height="34" rx="6" fill="none" stroke="currentColor" stroke-width="2.4"/><circle cx="27" cy="37" r="2.8" fill="currentColor"/><circle cx="35" cy="45" r="2.8" fill="currentColor"/><circle cx="43" cy="53" r="2.8" fill="currentColor"/></g><g transform="rotate(12 64 60)"><rect x="47" y="43" width="34" height="34" rx="6" fill="none" stroke="currentColor" stroke-width="2.4"/><circle cx="56" cy="52" r="2.8" fill="currentColor"/><circle cx="72" cy="52" r="2.8" fill="currentColor"/><circle cx="56" cy="68" r="2.8" fill="currentColor"/><circle cx="72" cy="68" r="2.8" fill="currentColor"/></g>',
    }
    M['churn'] = ('<path d="M50 16 L64 76 L36 76 Z" fill="none" stroke="currentColor" stroke-width="1.6"/>'
                  '<ellipse cx="50" cy="38" rx="20" ry="4.5" fill="none" stroke="currentColor" stroke-width="1.6"/>'
                  '<ellipse cx="50" cy="52" rx="23" ry="5" fill="none" stroke="currentColor" stroke-width="1.6"/>'
                  '<ellipse cx="50" cy="66" rx="26" ry="5.5" fill="none" stroke="currentColor" stroke-width="1.6"/>'
                  '<path d="M4 82q7.7-6 15.3 0t15.3 0 15.3 0 15.3 0 15.3 0 15.3 0M4 91q7.7-6 15.3 0t15.3 0 15.3 0 15.3 0 15.3 0 15.3 0" fill="none" stroke="currentColor" stroke-width="1.6"/>'
                  '<circle cx="50" cy="10" r="4" fill="currentColor"/>')
    p = lambda r, t: f'{f(50 + r * math.cos(t))} {f(50 + r * math.sin(t))}'
    M['discus'] = ('<circle cx="50" cy="50" r="27" fill="none" stroke="currentColor" stroke-width="2.4"/><circle cx="50" cy="50" r="7" fill="currentColor"/>'
                   + ''.join(f'<path d="M50 50L{p(27, i * math.pi / 6)}" stroke="currentColor" stroke-width="1.6"/>' for i in range(12))
                   + ''.join(f'<path d="M{p(29, i * math.pi / 12)}L{p(37, i * math.pi / 12 + math.pi / 24)}L{p(29, (i + 1) * math.pi / 12)}" fill="none" stroke="currentColor" stroke-width="1.6"/>' for i in range(24)))
    M['flute'] = ('<path d="M14 74L84 42" stroke="currentColor" stroke-width="7" stroke-linecap="round"/>'
                  + ''.join(f'<circle cx="{40 + i * 8}" cy="{62 - i * 3.65:.2f}" r="1.6" fill="#0b1320"/>' for i in range(5))
                  + '<ellipse cx="64" cy="22" rx="9" ry="14" transform="rotate(25 64 22)" fill="none" stroke="currentColor" stroke-width="2"/><ellipse cx="64" cy="22" rx="4" ry="6.5" transform="rotate(25 64 22)" fill="currentColor"/><path d="M60 35Q55 50 50 58" fill="none" stroke="currentColor" stroke-width="1.6"/>')
    M['wheel'] = ('<circle cx="50" cy="50" r="36" fill="none" stroke="currentColor" stroke-width="3"/><circle cx="50" cy="50" r="30" fill="none" stroke="currentColor" stroke-width="1.4"/><circle cx="50" cy="50" r="8" fill="none" stroke="currentColor" stroke-width="2.4"/>'
                  + ''.join(f'<path d="M{p(8, i * math.pi / 4)}L{p(30, i * math.pi / 4)}" stroke="currentColor" stroke-width="2"/>' for i in range(8)))
    art = M.get(m, M['churn']).replace('currentColor', '#e9c46a')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="{size}" height="{size}">{art}</svg>'

def cover_html(standalone=False):
    body = f'''<div class="cv">
  <div class="cv-frame"></div>
  <div class="cv-series">{esc(series["series"])}</div>
  <div class="cv-vol">Volume {WORDS[N - 1]}</div>
  <div class="cv-art">{motif_svg(V["motif"])}</div>
  <div class="cv-title">{esc(V["title"])}</div>
  <div class="cv-sub">{esc(V["subtitle"])}</div>
  <div class="cv-tag">{esc(series["series_tag"])}</div>
</div>'''
    css = f'''.cv{{position:relative;width:100%;height:100%;box-sizing:border-box;background:radial-gradient(120% 80% at 50% 32%, {V["c1"]}, {V["c2"]});color:#f6ead2;text-align:center;font-family:"Crimson Text",serif;padding:12% 10% 9%;display:flex;flex-direction:column;align-items:center}}
.cv-frame{{position:absolute;left:5%;right:5%;top:3.6%;bottom:3.6%;border:1.5px solid rgba(233,196,106,.7);border-radius:6px}}
.cv-series{{font-family:"Source Sans 3",sans-serif;letter-spacing:.32em;text-transform:uppercase;color:#e9c46a;font-size:{"34px" if standalone else "8.5pt"};font-weight:600}}
.cv-vol{{font-family:"Source Sans 3",sans-serif;letter-spacing:.25em;text-transform:uppercase;font-size:{"28px" if standalone else "7.5pt"};margin-top:.6em;opacity:.85}}
.cv-art{{margin-top:{"140px" if standalone else "0.55in"}}} .cv-art svg{{width:{"640px" if standalone else "2.1in"};height:auto}}
.cv-title{{font-size:{"150px" if standalone else "38pt"};font-weight:700;line-height:1;margin-top:auto}}
.cv-sub{{font-size:{"44px" if standalone else "12pt"};font-style:italic;margin-top:.45em;opacity:.92}}
.cv-tag{{font-family:"Source Sans 3",sans-serif;font-size:{"26px" if standalone else "7pt"};letter-spacing:.08em;margin-top:2.2em;opacity:.75}}'''
    return body, css

# ------------------------------------------------------------------ assemble HTML
def font_faces():
    faces = ''
    if FONTDIR:
        for fam, fn, style in (('Tiro Devanagari Sanskrit', 'TiroDevanagariSanskrit-Regular.ttf', 'normal'),
                               ('Tiro Devanagari Sanskrit', 'TiroDevanagariSanskrit-Italic.ttf', 'italic')):
            p = os.path.join(FONTDIR, fn)
            if os.path.exists(p): faces += f'@font-face{{font-family:"{fam}";src:url("file://{p}");font-style:{style}}}\n'
    return faces

def build_html():
    secs = vol['sections']
    cover_body, cover_css = cover_html()
    parts_seen, body = set(), []
    toc = []
    for s in secs:
        label = f'Chapter {s["num"]}' if s['kind'] == 'chapter' else s['num'] if s['kind'] in ('prologue', 'epilogue', 'interlude') else ''
        toc.append((s, label))
    body.append(f'<section class="cover">{cover_body}</section>')
    body.append(f'''<section class="titlepage"><div class="tp-series">{esc(series["series"])}</div><div class="tp-vol">Volume {WORDS[N-1]}</div>
      <h1 class="tp-title">{esc(V["title"])}</h1><div class="tp-sub">{esc(V["subtitle"])}</div><div class="tp-orn">❖</div>
      <div class="tp-tag">{esc(series["series_tag"])}</div></section>''')
    body.append(f'''<section class="copyright"><p><b>{esc(series["series"])}</b>, Volume {N}: <i>{esc(V["title"])}. {esc(V["subtitle"])}</i></p>
      <p>Edition 1.0, {esc(series.get("version",""))}. Also available inside the Katha app, with interactive quizzes, flashcards and learning sessions.</p>
      <p>The stories in this book are retold from the Vedas, the Mahabharata, the Ramayana and the Puranas. The retelling, dialogue and notes were written with the help of an AI model and checked against the classical sources listed at the end of the book.</p>
      <p>Sanskrit names are given in their most familiar English spellings. Where the sources disagree, the boxes marked <i>Roots</i> say so.</p>
      <p class="small">Set in Crimson Text, Source Sans 3 and Tiro Devanagari Sanskrit.</p></section>''')
    toc_items = ''.join(f'<li class="toc-{s["kind"]}"><a href="#{s["id"]}"><span class="tl">{esc(lbl + " · ") if lbl else ""}{esc(s["title"])}</span></a></li>' for s, lbl in toc)
    toc_items += '<li class="toc-back"><a href="#glossary"><span class="tl">Glossary</span></a></li><li class="toc-back"><a href="#family"><span class="tl">The Family of Creation</span></a></li><li class="toc-back"><a href="#timeline"><span class="tl">The Order of the Stories</span></a></li>'
    if NEXT: toc_items += f'<li class="toc-back"><a href="#next"><span class="tl">Coming next: Volume {NEXT["n"]}</span></a></li>'
    body.append(f'<section class="toc"><h2 class="toc-h">Contents</h2><ol>{toc_items}</ol></section>')
    for s, lbl in toc:
        part = s['part']
        if s['kind'] in ('chapter', 'interlude') and part and part not in parts_seen and '·' in part:
            parts_seen.add(part)
            pl, pt = [x.strip() for x in part.split('·', 1)]
            body.append(f'<section class="partpage"><div class="pp-label">{esc(pl)}</div><div class="pp-title">{esc(pt)}</div><div class="pp-orn">❖ ❖ ❖</div></section>')
        if s['kind'] in ('chapter', 'prologue', 'epilogue', 'interlude'):
            body.append(f'''<section class="opener" id="{s["id"]}"><div class="op-num">{esc(lbl)}</div><h1 class="op-title">{esc(s["title"])}</h1>
              <div class="op-era">{esc(s["era"])}</div><div class="op-orn">❖</div><div class="op-teaser">{esc(s["teaser"])}</div></section>''')
            body.append(f'<section class="chapter" data-title="{esc(s["title"])}"><div class="prose">{dropcap(md(s["md"]))}</div>{quiz_html(s["quiz"])}</section>')
        else:
            body.append(f'<section class="plain" id="{s["id"]}" data-title="{esc(s["title"])}"><h1 class="plain-h">{esc(s["title"])}</h1><div class="plain-era">{esc(s["era"])}</div><div class="prose">{md(s["md"])}</div></section>')
    # glossary
    gl = ''.join(f'<div class="gi"><b>{esc(g["term"])}</b> <span class="deva">{esc(g["dev"])}</span> {inline(g["meaning"])}</div>' for g in explore['glossary'])
    body.append(f'<section class="plain" id="glossary" data-title="Glossary"><h1 class="plain-h">Glossary</h1><div class="plain-era">Sanskrit words used in this volume and the series</div><div class="gloss">{gl}</div></section>')
    # family tree
    tree = next(t for t in explore['trees'] if t['id'] == 'kashyapa')
    def tree_html(nodes):
        h, depth = '<ul>', 0
        for k, (d, label) in enumerate(nodes):
            if k:
                if d > depth: h += '<ul>' * (d - depth)
                else:
                    h += '</li>'
                    if d < depth: h += '</ul></li>' * (depth - d)
            h += f'<li>{inline(label)}'; depth = d
        return h + '</li>' + '</ul></li>' * depth + '</ul>'
    body.append(f'<section class="plain" id="family" data-title="The Family of Creation"><h1 class="plain-h">The Family of Creation</h1><div class="plain-era">Who is whose child in Volume One. Genealogies differ between texts; this follows the most common versions.</div><div class="tree">{tree_html(tree["nodes"])}</div></section>')
    # timeline
    tl = ''.join(f'<div class="tli"><div class="tlw">{esc(m["when"])}</div><div><b>{esc(m["title"])}</b>: {esc(m["text"])}</div></div>' for m in explore['mythic'])
    body.append(f'<section class="plain" id="timeline" data-title="The Order of the Stories"><h1 class="plain-h">The Order of the Stories</h1><div class="plain-era">The traditional order of the whole saga. Puranic time is a wheel, and the texts do not always agree.</div><div class="timeline">{tl}</div></section>')
    if NEXT:
        chs = ''.join(f'<li><b>{esc(c["title"])}</b>: {esc(c["teaser"])}</li>' for c in NEXT['chapters'])
        body.append(f'<section class="plain" id="next" data-title="Coming next"><h1 class="plain-h">Coming next</h1><div class="plain-era">Volume {WORDS[NEXT["n"]-1]}: {esc(NEXT["title"])}. {esc(NEXT["subtitle"])}</div><p class="tagline">{esc(NEXT["tagline"])}</p><div class="prose"><p>{esc(NEXT["synopsis"])}</p></div><ol class="nextch">{chs}</ol></section>')
    css = CSS.replace("/*FACES*/", font_faces()).replace("\"THE CHURNING\"", "\"" + V["title"].upper() + "\"") + cover_css
    page = f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{esc(series["series"])} · Volume {N}: {esc(V["title"])}</title><style>{css}</style></head><body>{"".join(body)}</body></html>'
    try:  # typographer's quotes in the printed book; the source text keeps plain ASCII quotes
        import smartypants
        page = page.replace('&#x27;', "'").replace('&#39;', "'")
        page = smartypants.smartypants(page, smartypants.Attr.q | smartypants.Attr.w | smartypants.Attr.u)
    except ImportError:
        pass
    return page

CSS = r'''/*FACES*/
@page { size: 5.5in 8.5in; margin: 0.72in 0.62in 0.8in 0.62in;
  @bottom-center { content: counter(page); font-family: "Crimson Text", serif; font-size: 9.5pt; color: #555; } }
@page :left { margin-left: 0.62in; margin-right: 0.82in; @top-left { content: "THE CHURNING"; font-family: "Source Sans 3", sans-serif; font-size: 7pt; letter-spacing: .18em; color: #8a6a3a; } }
@page :right { margin-left: 0.82in; margin-right: 0.62in; @top-right { content: string(chap); font-family: "Source Sans 3", sans-serif; font-size: 7pt; letter-spacing: .12em; color: #8a6a3a; text-transform: uppercase; } }
@page cover { margin: 0; @bottom-center { content: none } @top-left { content: none } @top-right { content: none } }
@page front { @bottom-center { content: none } @top-left { content: none } @top-right { content: none } }
@page opener { @bottom-center { content: none } @top-left { content: none } @top-right { content: none } }
@page part { @bottom-center { content: none } @top-left { content: none } @top-right { content: none } }
@page :blank { @top-left { content: none } @top-right { content: none } @bottom-center { content: none } }
html { font-family: "Crimson Text", "Tiro Devanagari Sanskrit", serif; font-size: 11.6pt; line-height: 1.47; color: #1d1712; hyphens: auto; }
body { margin: 0; }
.deva { font-family: "Tiro Devanagari Sanskrit", serif; font-size: .95em; }
section.cover { page: cover; width: 5.5in; height: 8.5in; break-after: page; }
section.titlepage, section.copyright, section.toc { page: front; break-before: page; }
.titlepage { text-align: center; padding-top: 1.1in; }
.tp-series { font-family: "Source Sans 3", sans-serif; letter-spacing: .3em; text-transform: uppercase; font-size: 8.5pt; color: #8a6a3a; }
.tp-vol { font-family: "Source Sans 3", sans-serif; letter-spacing: .2em; text-transform: uppercase; font-size: 8pt; margin-top: 8pt; color: #555; }
.tp-title { font-size: 34pt; margin: 22pt 0 6pt; line-height: 1.05; }
.tp-sub { font-style: italic; font-size: 13pt; }
.tp-orn { color: #b08a3e; margin: 30pt 0; font-size: 14pt; letter-spacing: .5em; }
.tp-tag { font-size: 10.5pt; color: #555; }
.copyright { font-size: 9pt; line-height: 1.45; padding-top: 3.4in; color: #333; }
.copyright .small { color: #777; font-size: 8pt; }
.toc-h { font-size: 20pt; text-align: center; margin: 0 0 16pt; font-weight: 700; }
.toc ol { list-style: none; padding: 0; margin: 0; }
.toc li { margin: 0 0 5.5pt; font-size: 10.5pt; }
.toc li a { color: inherit; text-decoration: none; display: block; }
.toc li a::after { content: leader('.') target-counter(attr(href), page); }
.toc li.toc-front, .toc li.toc-back { font-style: italic; }
section.partpage { page: part; break-before: right; break-after: page; text-align: center; padding-top: 2.3in; }
.pp-label { font-family: "Source Sans 3", sans-serif; letter-spacing: .3em; text-transform: uppercase; font-size: 9pt; color: #8a6a3a; }
.pp-title { font-size: 30pt; font-weight: 700; margin-top: 10pt; }
.pp-orn { color: #b08a3e; margin-top: 26pt; letter-spacing: .4em; }
section.opener { page: opener; break-before: page; break-after: page; text-align: center; padding-top: 1.55in; }
.op-num { font-family: "Source Sans 3", sans-serif; letter-spacing: .24em; text-transform: uppercase; font-size: 8.5pt; color: #8a6a3a; }
.op-title { font-size: 27pt; line-height: 1.08; margin: 14pt 0 10pt; font-weight: 700; }
.op-era { font-style: italic; color: #555; font-size: 11pt; }
.op-orn { color: #b08a3e; margin: 22pt 0; font-size: 13pt; }
.op-teaser { font-size: 12pt; font-style: italic; margin: 0 .25in; line-height: 1.45; }
section.chapter { string-set: chap attr(data-title); }
section.plain { break-before: page; string-set: chap attr(data-title); }
.plain-h { font-size: 22pt; margin: .3in 0 4pt; line-height: 1.1; text-align: center; }
.plain-era { font-style: italic; text-align: center; color: #555; margin-bottom: 18pt; font-size: 10.5pt; }
.prose p { margin: 0; text-indent: 1.2em; text-align: justify; orphans: 2; widows: 2; }
.prose h3 + p, .prose h4 + p, .prose blockquote + p, .prose aside + p, .prose ul + p, .prose ol + p, .prose .scene + p, .prose > p:first-child { text-indent: 0; }
.dropcap { float: left; font-size: 3.1em; line-height: .8; padding: .08em .08em 0 0; color: #7a2e12; font-weight: 700; }
section.chapter .prose > p:first-child { text-indent: 0; }
.prose h3 { font-size: 12.5pt; text-align: center; margin: 16pt 0 6pt; font-weight: 700; break-after: avoid; }
.prose h4 { font-size: 11.6pt; margin: 12pt 0 4pt; break-after: avoid; }
.prose ul, .prose ol { margin: 6pt 0 8pt; padding-left: 1.3em; }
.prose li { margin: 2pt 0; text-align: left; }
.prose blockquote { margin: 8pt 1.1em; font-style: italic; }
.prose blockquote p { text-indent: 0; margin: 3pt 0; }
.scene { text-align: center; color: #b08a3e; margin: 10pt 0; letter-spacing: .4em; }
aside.callout { font-family: "Source Sans 3", "Tiro Devanagari Sanskrit", sans-serif; font-size: 8.6pt; line-height: 1.42; border-left: 2.5pt solid #b08a3e; background: #f6efe1; padding: 7pt 9pt 6pt; margin: 11pt 0; break-inside: avoid; }
aside.callout p { text-indent: 0; text-align: left; margin: 2pt 0; }
aside.callout ul { margin: 3pt 0; padding-left: 1.1em; }
.c-label { font-weight: 700; letter-spacing: .12em; text-transform: uppercase; font-size: 7pt; color: #7a2e12; margin-bottom: 2pt; }
.c-today { border-left-color: #1f5f5b; } .c-today .c-label { color: #1f5f5b; }
.c-word { border-left-color: #7a2e12; }
.c-remember { background: #efe2cf; border-left-color: #7a2e12; }
.c-aside { border-left-color: #888; } .c-aside .c-label { color: #666; }
.quiz { margin-top: 16pt; padding-top: 10pt; border-top: .6pt solid #c9b48a; font-size: 10pt; line-height: 1.38; }
.quiz h3 { font-family: "Source Sans 3", sans-serif; letter-spacing: .2em; text-transform: uppercase; font-size: 8pt; color: #7a2e12; margin: 0 0 6pt; }
.quiz .qs { padding-left: 1.2em; margin: 0; list-style-type: decimal; }
.quiz .q { margin: 6pt 0 2pt; font-weight: 600; text-indent: 0; }
.quiz .opts { margin: 0 0 2pt; padding-left: 1.3em; list-style-type: lower-alpha; }
.quiz .opts li { margin: 0; }
.quiz .answers { font-size: 8.6pt; color: #444; margin-top: 8pt; text-align: left; }
.gloss { columns: 2; column-gap: 14pt; font-size: 8.8pt; line-height: 1.35; }
.gi { break-inside: avoid; margin: 0 0 4.5pt; }
.gi .deva { color: #7a2e12; }
.tree { font-size: 9.6pt; line-height: 1.35; }
.tree ul { list-style: none; padding-left: 1.1em; margin: 0; border-left: .5pt dashed #b9a57c; }
.tree > ul { border: 0; padding: 0; }
.tree li { margin: 3pt 0; }
.timeline { font-size: 9.6pt; }
.tli { display: flex; gap: 8pt; margin: 0 0 6pt; break-inside: avoid; }
.tlw { flex: none; width: 1.25in; font-family: "Source Sans 3", sans-serif; font-size: 7.5pt; letter-spacing: .06em; text-transform: uppercase; color: #7a2e12; padding-top: 1.5pt; }
.tagline { font-style: italic; text-align: center; font-size: 12pt; margin: 0 .2in 12pt; }
.nextch { font-size: 10pt; padding-left: 1.3em; }
.nextch li { margin: 3pt 0; }
'''

# ------------------------------------------------------------------ EPUB via pandoc
def epub():
    lines = [f'% {V["title"]}: {V["subtitle"]}', f'% {series["series"]} · Volume {N}', '']
    def callout_md(text):
        def repl(m):
            typ, title, inner = m.group(1), m.group(2).strip(), m.group(3).strip('\n')
            label = CALLOUT.get(typ, typ) + (f' · {title}' if title else '')
            return '\n'.join(['> **' + label + '**', '>'] + ['> ' + l if l.strip() else '>' for l in inner.split('\n')]) + '\n'
        return re.sub(r'^:::(\w+)[ \t]*([^\n]*)\n(.*?)^:::[ \t]*$', repl, text, flags=re.S | re.M)
    for s in vol['sections']:
        lbl = f'Chapter {s["num"]}: ' if s['kind'] == 'chapter' else (s['num'] + ': ' if s['kind'] in ('prologue', 'epilogue', 'interlude') else '')
        src_md = s['md'].split('\n')
        for k in range(len(src_md) - 1):  # keep verse lines apart: hard line break inside a quoted block
            if src_md[k].startswith('> ') and src_md[k + 1].startswith('> '):
                src_md[k] += '\\'
        lines += [f'# {lbl}{s["title"]}', '', f'*{s["era"]}*', '', callout_md('\n'.join(src_md)), '']
        if s['quiz']:
            lines += ['## Test yourself', '']
            for k, q in enumerate(s['quiz']):
                lines += [f'{k + 1}. {q["q"]}', ''] + [f'    {"abcdefgh"[j]}) {o}' for j, o in enumerate(q['o'])] + ['']
            lines += ['**Answers.** ' + ' '.join(f'{k + 1}. ({"abcdefgh"[q["a"]]}) {q["why"]}' for k, q in enumerate(s['quiz'])), '']
    lines += ['# Glossary', ''] + [f'**{g["term"]}** ({g["dev"]}): {g["meaning"]}\n' for g in explore['glossary']]
    src = os.path.join(OUT, f'_vol{N}.md'); open(src, 'w', encoding='utf-8').write('\n'.join(lines))
    css = os.path.join(OUT, '_epub.css')
    open(css, 'w').write('body{font-family:serif;line-height:1.5} blockquote{background:#f6efe1;border-left:3px solid #b08a3e;margin:1em 0;padding:.4em .9em;font-family:sans-serif;font-size:.9em} h1{text-align:center;margin-top:2em} h1+p em{display:block;text-align:center;color:#666}')
    name = f'{series["series"].replace(" ", "_")}_Vol{N}_{V["title"].replace(" ", "_")}'
    dst = os.path.join(OUT, name + '.epub')
    cmd = ['pandoc', src, '-o', dst, '--toc', '--toc-depth=1', '--split-level=1', f'--css={css}',
           '--metadata', f'title={V["title"]}', '--metadata', f'subtitle={V["subtitle"]}',
           '--metadata', f'author={series["series"]}', '--metadata', 'lang=en']
    cover = os.path.join(OUT, '_cover.png')
    if os.path.exists(cover): cmd.append(f'--epub-cover-image={cover}')
    subprocess.run(cmd, check=True)
    if not os.environ.get("KEEP_MD"): os.remove(src); os.remove(css)
    return dst

async def cover_png():
    from playwright.async_api import async_playwright
    body, css = cover_html(standalone=True)
    page_html = f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{{margin:0;width:1600px;height:2400px}}{css}</style></head><body>{body}</body></html>'
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        pg = await b.new_page(viewport={'width': 1600, 'height': 2400})
        await pg.set_content(page_html); await pg.wait_for_timeout(300)
        await pg.screenshot(path=os.path.join(OUT, '_cover.png'))
        await b.close()

if __name__ == '__main__':
    from weasyprint import HTML
    name = f'{series["series"].replace(" ", "_")}_Vol{N}_{V["title"].replace(" ", "_")}'
    doc = HTML(string=build_html(), base_url=ROOT).render()
    pdf = os.path.join(OUT, name + '.pdf')
    doc.write_pdf(pdf)
    print(f'PDF: {pdf} · {len(doc.pages)} pages')
    try:
        asyncio.run(cover_png())
    except Exception as e:
        print('cover image skipped:', e)
    print('EPUB:', epub())
