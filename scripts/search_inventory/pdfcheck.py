"""Download each PDF and measure extractable text: pages, chars/page, Arabic ratio, sample."""
import json, sys, os, re, urllib.request, concurrent.futures as cf
import fitz

rows = json.load(open(sys.argv[1]))
pdf_dir = sys.argv[2]
os.makedirs(pdf_dir, exist_ok=True)
docs = [r for r in rows if r['k'] not in ('audio', 'video')]

def fetch(r):
    path = os.path.join(pdf_dir, r['url'].rsplit('/', 1)[-1])
    if not os.path.exists(path) or os.path.getsize(path) != r['size']:
        req = urllib.request.Request(r['url'], headers={'User-Agent': 'badr-inventory'})
        with urllib.request.urlopen(req, timeout=120) as resp, open(path + '.part', 'wb') as f:
            f.write(resp.read())
        os.replace(path + '.part', path)
    return path

def check(r):
    path = fetch(r)
    doc = fitz.open(path)
    pages = doc.page_count
    texts = [p.get_text() for p in doc]
    imgs = sum(len(p.get_images()) for p in doc)
    allt = ''.join(texts)
    ar = len(re.findall(r'[؀-ۿ]', allt))
    # broken extraction often yields presentation forms (FB50-FEFF) or reversed/isolated letters
    pres = len(re.findall(r'[ﭐ-﷿ﹰ-﻿]', allt))
    empty = sum(1 for t in texts if len(t.strip()) < 30)
    mid = texts[pages // 2] if pages else ''
    sample = re.sub(r'\s+', ' ', mid)[:160]
    r.update(pages=pages, chars=len(allt), ar=ar, pres=pres, empty_pages=empty, imgs=imgs, sample=sample)
    return r

with cf.ThreadPoolExecutor(8) as ex:
    for i, r in enumerate(ex.map(check, docs)):
        print(i, r['ch'][:10], r['id'], r['k'], r['pages'], r['ar'] // max(r['pages'], 1), r['empty_pages'], r['pres'], file=sys.stderr)

json.dump(rows, open(sys.argv[3], 'w'), ensure_ascii=False)
