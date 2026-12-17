import json, glob, re, sys, collections

AR = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
posts_dir = sys.argv[1]

def lead_num(t):
    t = (t or '').translate(AR).strip()
    m = re.match(r'^\s*(\d{1,3})(?!\d)', t)
    if m: return int(m.group(1))
    m = re.search(r'[\(\s](\d{1,3})\s*(?:/\s*\d+)?\s*\)?\s*(?:[-–]|$|\()', t)
    if m: return int(m.group(1))
    m = re.search(r'(\d{1,3})\s*/\s*\d{1,3}', t)
    if m: return int(m.group(1))
    return None

def kind_doc(name, cap):
    s = (name or '') + ' ' + (cap or '')
    if 'جدول' in s: return 'schedule'
    if 'اختبار' in s: return 'exam'
    r = rng(s)
    if 'تفريغ' in s or r: return 'transcript'
    if re.search(r'(^|\s|_)(متن|كتاب)', s) and 'شرح' not in s: return 'matn'
    if 'شرح' in s: return 'sharh_book'
    return 'book'

def rng(s):
    s = s.translate(AR).replace('_', ' ')
    m = re.search(r'(\d{1,3})\s*(?:-|–|إلى|الى|لى)\s*(\d{1,3})(?!\d)', s)
    if m and int(m.group(1)) <= int(m.group(2)) and int(m.group(2)) < 400:
        return (int(m.group(1)), int(m.group(2)))
    m = re.search(r'(?:الدرس|[^\d])\s*(\d{1,3})(?:\s*\.pdf|\s*$)', s)
    if 'تفريغ' in s and m: return (int(m.group(1)), int(m.group(1)))
    return None

rows = []
for f in sorted(glob.glob(posts_dir + '/*.json')):
    for p in json.load(open(f)):
        pid = int(p['id'].split('/')[-1])
        cap = (p['text'] or '').strip().split('\n')[0]
        for m in p['media']:
            if m['kind'] == 'audio':
                t = m['title'] or cap or m['name'] or ''
                n = lead_num(t)
                if n is None: n = lead_num(m['name'])
                rows.append(dict(ch=p['channel'], id=pid, k='audio', title=t, num=n, dur=m['duration'] or 0, url=m['url']))
            elif m['kind'] == 'document':
                rows.append(dict(ch=p['channel'], id=pid, k=kind_doc(m['name'], cap), title=(m['name'] or '') + ' | ' + cap,
                                 rng=rng((m['name'] or '') + ' ' + cap), size=m['size'], url=m['url']))
            elif m['kind'] == 'video':
                rows.append(dict(ch=p['channel'], id=pid, k='video', title=cap))

json.dump(rows, open(sys.argv[2], 'w'), ensure_ascii=False, indent=0)
for r in sorted(rows, key=lambda r: (r['ch'], r['id'])):
    if r['k'] in ('audio', 'transcript', 'sharh_book', 'matn', 'book'):
        print(r['ch'][:10], r['id'], r['k'][:5], r.get('num') or r.get('rng') or '', round(r.get('dur', 0) / 60) if r['k'] == 'audio' else '', r['title'][:70])
