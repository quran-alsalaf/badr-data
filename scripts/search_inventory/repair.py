"""Prototype: repair words broken by Word->PDF Arabic ligature extraction, measured on held-out 'uni' PDFs."""
import json, re, unicodedata, collections, itertools
import fitz
rows = [r for r in json.load(open('q.json')) if 'pages' in r and r['k'] == 'transcript']
DIAC = re.compile(r'[ً-ٰٟـ]')
def words(r):
    doc = fitz.open('pdfs/' + r['url'].rsplit('/', 1)[-1])
    t = ''.join(p.get_text(flags=fitz.TEXTFLAGS_TEXT & ~fitz.TEXT_PRESERVE_LIGATURES) for p in doc)
    return re.findall(r'[ء-ي]{2,}', DIAC.sub('', unicodedata.normalize('NFKC', t)))
vocab = collections.Counter()
for r in rows:
    if r['enc'] == 'pres': vocab.update(words(r))
FIX = [('هللا', 'الله'), ('اهلل', 'الله')]
def cands(w):
    out = {w}
    for a, b in FIX: out.add(w.replace(a, b))
    # lam-alif family: ال<->لا, اإل -> الإ, األ -> الأ
    out.add(w.replace('اإل', 'الإ').replace('األ', 'الأ').replace('اآل', 'الآ'))
    base = set(out)
    for x in base:
        for i in range(len(x) - 1):
            out.add(x[:i] + x[i+1] + x[i] + x[i+2:])          # swap pair
        for i, c in enumerate(x):
            if c == 'ه' and 0 < i: out.add(x[:i] + x[i+1:])  # shadda shown as ه
    lvl1 = set(out)
    for x in lvl1:
        for i in range(len(x) - 1):
            out.add(x[:i] + x[i+1] + x[i] + x[i+2:])
    return out
def repair(w):
    if vocab[w] >= 3: return w
    best = max(cands(w), key=lambda c: vocab[c])
    return best if vocab[best] >= 3 else w
tot = kb = ka = 0
samples = []
for r in rows:
    if r['enc'] != 'uni': continue
    for w in words(r):
        tot += 1; kb += vocab[w] >= 3
        f = repair(w); ka += vocab[f] >= 3
        if f != w and len(samples) < 40: samples.append(f'{w}->{f}')
print('uni words', tot, 'known before %.2f after %.2f' % (kb/tot, ka/tot))
print(' '.join(samples))
