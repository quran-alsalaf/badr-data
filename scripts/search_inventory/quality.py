"""Text quality per PDF: share of words found in a reference vocabulary.

Vocabulary = words from PDFs whose text uses Arabic presentation forms (these decode cleanly with NFKC).
"""
import json, sys, re, unicodedata, collections
import fitz

rows = json.load(open(sys.argv[1]))
docs = [r for r in rows if 'pages' in r]
DIAC = re.compile(r'[ً-ٰٟـ]')

def words_of(r):
    doc = fitz.open('pdfs/' + r['url'].rsplit('/', 1)[-1])
    t = ''.join(p.get_text(flags=fitz.TEXTFLAGS_TEXT & ~fitz.TEXT_PRESERVE_LIGATURES) for p in doc)
    t = DIAC.sub('', unicodedata.normalize('NFKC', t))
    return re.findall(r'[ء-ي]{2,}', t)

def is_pres(r):
    return r['pres'] > r['ar'] * 0.3

W = {r['id'] + hash(r['ch']) * 0: None for r in docs}
cache = {}
vocab = collections.Counter()
for r in docs:
    w = words_of(r)
    cache[(r['ch'], r['id'], r['url'])] = w
    if is_pres(r) and r['k'] == 'transcript':
        vocab.update(w)
good = {w for w, c in vocab.items() if c >= 2}
print('vocab', len(good), file=sys.stderr)

for r in docs:
    w = cache[(r['ch'], r['id'], r['url'])]
    r['words'] = len(w)
    r['known'] = round(sum(1 for x in w if x in good) / max(len(w), 1), 3)
    r['enc'] = 'pres' if is_pres(r) else ('scan' if r['ar'] / max(r['pages'], 1) < 50 else 'uni')

json.dump(rows, open(sys.argv[2], 'w'), ensure_ascii=False)
by = collections.defaultdict(list)
for r in docs:
    if r['k'] == 'transcript':
        by[r['enc']].append(r['known'])
for k, v in by.items():
    v.sort()
    print(k, len(v), 'median known %.2f  min %.2f  max %.2f' % (v[len(v) // 2], v[0], v[-1]))
