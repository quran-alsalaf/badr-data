"""Build the lesson-content search index from OCR'd transcripts.

Input:
  transcripts/manifest.json      one entry per transcript PDF: channel, post, url, covers (audio post ids)
  transcripts/ocr/<file>.json    {"pages": [text of each page]}
  state/posts/<channel>.json     catalog posts (lesson titles, media index of each PDF)
Output (transcripts/search/):
  search.sqlite   tables lessons, chunks, and FTS5 trigram index chunks_fts over normalized text
  report.json     per-file split result, for review

Run from pipeline/:  python scripts/search_index/build_index.py
"""
import collections, json, os, re, sqlite3, sys, unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
T = os.path.join(ROOT, 'transcripts')
OUT = os.path.join(T, 'search')

AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
TASHKEEL = re.compile(r'[ً-ٰٟـۖ-ۭ]')
NON_LETTER = re.compile(r'[^ء-ي0-9]+')


def normalize(s: str) -> str:
    """Same rules as the app's normalizeAr, plus punctuation removal. Keep in sync with worker/src/normalize.ts."""
    s = unicodedata.normalize('NFKC', s)
    s = TASHKEEL.sub('', s)
    s = s.translate(str.maketrans({'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ة': 'ه', 'ى': 'ي'}))
    s = s.translate(AR_DIGITS)
    return ' '.join(NON_LETTER.sub(' ', s).split())


# ---------- page cleanup ----------

def arabic_letters(s):
    return len(re.findall(r'[ء-ي]', s))


def clean_pages(pages):
    """Drop running headers/footers (lines repeated on many pages) and decoration/page-number lines."""
    counts = collections.Counter()
    for p in pages:
        for l in set(normalize(x) for x in p.split('\n')):
            if l:
                counts[l] += 1
    repeated = {l for l, c in counts.items() if c >= max(3, len(pages) * 0.3) and len(l) < 60}
    out = []
    for p in pages:
        keep = []
        for l in p.split('\n'):
            l = l.strip()
            if arabic_letters(l) < 3:
                continue
            if normalize(l) in repeated:
                continue
            keep.append(l)
        out.append(keep)
    return out


# ---------- lesson split ----------

HEAD = re.compile(r'^\W*(الدرس|المجلس|اللقاء)\s+[\w\s()]{0,40}\W*$')


def lesson_heads(pages):
    """(page index, line index) of lines that open a lesson, e.g. «الدرس الحادي عشر» or «الدرس (١١)»."""
    heads = []
    for pi, lines in enumerate(pages):
        for li, l in enumerate(lines):
            if len(l) < 45 and HEAD.match(l) and 'من الدرس' not in l:
                # title pages name a range: «الدرس (١) إلى الدرس (٣)», «الدرس (١) و(٢)»
                if pi == 0 and re.search(r'إلى|الى|\)\s*و|والدرس', l):
                    continue
                heads.append((pi, li, l))
    # a title-page heading right before the real one for the same lesson: keep the later
    dedup = []
    for h in heads:
        if dedup and h[0] - dedup[-1][0] <= 1 and sum(len(x) for x in pages[dedup[-1][0]][dedup[-1][1] + 1:]) < 80:
            dedup[-1] = h
        else:
            dedup.append(h)
    return dedup


def split_lessons(pages, covers):
    """Return [(lesson ids, [(page no, text)])]. One segment per lesson when headings match, else one group."""
    heads = lesson_heads(pages)
    flat = [(pi, li) for pi, lines in enumerate(pages) for li in range(len(lines))]
    if len(covers) > 1 and len(heads) == len(covers):
        starts = [flat.index((pi, li)) for pi, li, _ in heads]
        starts[0] = 0  # preface before the first heading belongs to the first lesson
        segs = []
        for k, s in enumerate(starts):
            e = starts[k + 1] if k + 1 < len(starts) else len(flat)
            segs.append(([covers[k]], flat[s:e]))
        mode = 'split'
    else:
        segs = [(list(covers), flat)]
        mode = 'single' if len(covers) == 1 else 'group'
    out = []
    for ids, idx in segs:
        lines = [(pi + 1, pages[pi][li]) for pi, li in idx]
        out.append((ids, lines))
    return out, mode, len(heads)


# ---------- chunks ----------

def chunk(lines, target=450):
    """Group lines into ~target-char passages, cutting at a sentence end when possible."""
    chunks, buf, page = [], [], None
    for pno, l in lines:
        if not buf:
            page = pno
        buf.append(l)
        text = ' '.join(buf)
        if len(text) >= target and re.search(r'[.؟!:؛»)]\s*$', l) or len(text) >= target * 2:
            chunks.append((page, text))
            buf = []
    if buf:
        chunks.append((page, ' '.join(buf)))
    return chunks


def main():
    man = json.load(open(os.path.join(T, 'manifest.json')))
    overrides = json.load(open(os.path.join(os.path.dirname(__file__), 'overrides.json')))
    for m in man:
        key = f"{m['channel']}/{m['post']}"
        if key in overrides:
            m['covers'] = overrides[key]
    posts = {}
    for f in os.listdir(os.path.join(ROOT, 'state', 'posts')):
        for p in json.load(open(os.path.join(ROOT, 'state', 'posts', f))):
            posts[p['id']] = p

    os.makedirs(OUT, exist_ok=True)
    db_path = os.path.join(OUT, 'search.sqlite')
    if os.path.exists(db_path):
        os.remove(db_path)
    db = sqlite3.connect(db_path)
    db.executescript('''
      CREATE TABLE lessons (id TEXT PRIMARY KEY, channel TEXT, title TEXT, duration INTEGER);
      CREATE TABLE chunks (
        id INTEGER PRIMARY KEY, channel TEXT,
        lessons TEXT,          -- JSON list of audio post ids this passage belongs to
        source TEXT,           -- 'transcript' (تفريغ) or 'book' (printed sharh book)
        pdf_post TEXT, pdf_index INTEGER, page INTEGER,
        text TEXT, norm TEXT);
      CREATE VIRTUAL TABLE chunks_fts USING fts5(norm, content='chunks', content_rowid='id', tokenize='trigram');
    ''')
    report = []
    lesson_ids = set()
    for m in man:
        pdf_post = f"tg:{m['channel']}/{m['post']}"
        p = posts.get(pdf_post)
        if not p:
            print('missing post', pdf_post, file=sys.stderr)
            continue
        pdf_index = next(i for i, x in enumerate(p['media']) if x['url'] == m['url'])
        covers = [f"tg:{m['channel']}/{c}" for c in m['covers']]
        if not covers:
            report.append(dict(file=m['file'], mode='skipped'))
            continue
        pages = clean_pages(json.load(open(os.path.join(T, 'ocr', m['file'])))['pages'])
        segs, mode, nheads = split_lessons(pages, covers)
        report.append(dict(file=m['file'], mode=mode, lessons=len(covers), heads=nheads, book=m['kind'] == 'sharh_book'))
        for ids, lines in segs:
            lesson_ids.update(ids)
            for page, text in chunk(lines):
                db.execute('INSERT INTO chunks (channel, lessons, source, pdf_post, pdf_index, page, text, norm) VALUES (?,?,?,?,?,?,?,?)',
                           (m['channel'], json.dumps(ids), 'book' if m['kind'] == 'sharh_book' else 'transcript', pdf_post, pdf_index, page, text, normalize(text)))
    for lid in sorted(lesson_ids):
        p = posts[lid]
        a = next(x for x in p['media'] if x['kind'] == 'audio')
        title = a.get('title') or (p.get('text') or '').strip().split('\n')[0] or a.get('name') or ''
        db.execute('INSERT INTO lessons VALUES (?,?,?,?)', (lid, p['channel'], title, a.get('duration') or 0))
    db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild')")
    db.commit()
    json.dump(report, open(os.path.join(OUT, 'report.json'), 'w'), ensure_ascii=False, indent=1)
    c = collections.Counter(r['mode'] for r in report)
    n = db.execute('SELECT count(*), sum(length(text)) FROM chunks').fetchone()
    print('files', dict(c), 'lessons', len(lesson_ids), 'chunks', n[0], 'chars', n[1])


if __name__ == '__main__':
    main()
