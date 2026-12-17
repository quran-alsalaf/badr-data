import json, re, unicodedata, collections, glob
DIAC = re.compile(r'[ً-ٰٟـ]')
def norm(w):
    w = w.translate(str.maketrans('أإآٱ', 'اااا')).replace('ة', 'ه').replace('ى', 'ي')
    return w
def words(t, n=True):
    t = DIAC.sub('', unicodedata.normalize('NFKC', t))
    ws = re.findall(r'[ء-ي]{2,}', t)
    return [norm(w) for w in ws] if n else ws
# vocab from all clean transcripts (normalized)
import fitz
r = [x for x in json.load(open('final.json')) if x.get('enc') == 'pres' and x['k'] == 'transcript']
vocab = collections.Counter()
for x in r:
    d = fitz.open('pdfs/' + x['url'].rsplit('/', 1)[-1])
    for p in d: vocab.update(words(p.get_text(flags=fitz.TEXTFLAGS_TEXT & ~fitz.TEXT_PRESERVE_LIGATURES)))
def known(ws): return sum(vocab[w] >= 3 for w in ws) / max(len(ws), 1)
agg = collections.defaultdict(lambda: [0, 0, 0, 0])
for f in sorted(glob.glob('ocr/*.ocr.txt')):
    base = f[:-8]; kind = base.split('/')[-1].split('_')[0]
    o = words(open(f).read()); g = words(open(base + '.pdf.txt').read())
    if kind == 'gt':
        go, oo = collections.Counter(g), collections.Counter(o)
        hit = sum((go & oo).values())
        agg['gt'][0] += hit; agg['gt'][1] += len(g); agg['gt'][2] += len(o)
        print(base, 'recall %.3f precision %.3f' % (hit / len(g), hit / max(len(o), 1)))
    else:
        print(base, 'known: pdf-text %.2f  ocr %.2f  (words %d/%d)' % (known(g), known(o), len(g), len(o)))
        a = agg[kind]; a[0] += known(g) * len(o); a[1] += known(o) * len(o); a[2] += len(o)
g = agg['gt']; print('\nGT recall %.3f precision %.3f' % (g[0] / g[1], g[0] / g[2]))
for k in ('uni', 'scan'):
    a = agg[k]; print(k, 'known pdf-text %.2f -> ocr %.2f' % (a[0] / a[2], a[1] / a[2]))
