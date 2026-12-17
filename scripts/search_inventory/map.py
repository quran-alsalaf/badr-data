"""Map each transcript PDF to the audio lessons it covers.

Rule: a transcript posted at id X with range a-b covers the last (b-a+1) audio lessons
in the same channel posted before X that no transcript covers yet.
A transcript with no range covers all uncovered audio since the previous book/matn/transcript post.
"""
import json, sys, collections

rows = sorted(json.load(open(sys.argv[1])), key=lambda r: (r['ch'], r['id']))
out = []
for ch in sorted({r['ch'] for r in rows}):
    seq = [r for r in rows if r['ch'] == ch]
    for i, r in enumerate(seq):
        if r['k'] != 'transcript':
            continue
        before = [x for x in seq[:i] if x['k'] == 'audio' and 'by' not in x]
        if r.get('rng'):
            n = r['rng'][1] - r['rng'][0] + 1
            lo, hi = r['rng']
            byn = {}
            for x in before:
                if x['num'] is not None and lo <= x['num'] <= hi: byn[x['num']] = x
            pos = before[-n:]
            pos_ok = len(pos) == n and [x['num'] for x in pos] == list(range(lo, hi + 1))
            got = pos if pos_ok or len(byn) != n else sorted(byn.values(), key=lambda x: x['id'])
            note = '' if len(got) == n else f'short {len(got)}/{n}'
        else:
            # since last document boundary
            j = i - 1
            while j >= 0 and seq[j]['k'] not in ('transcript', 'matn', 'book', 'sharh_book'):
                j -= 1
            got = [x for x in seq[j + 1:i] if x['k'] == 'audio' and 'by' not in x]
            note = 'no-range'
        for x in got:
            x['by'] = r['id']
        r['covers'] = [x['id'] for x in got]
        r['note'] = note
        nums = [x['num'] for x in got]
        if r.get('rng') and nums and (nums[0], nums[-1]) != tuple(r['rng']):
            r['note'] += f' nums {nums[0]}..{nums[-1]}'
        out.append(r)

json.dump(rows, open(sys.argv[2], 'w'), ensure_ascii=False)
for r in out:
    if r['note']:
        print(r['ch'][:12], r['id'], r.get('rng'), len(r['covers']), r['note'], '|', r['title'][:60])
print()
aud = [r for r in rows if r['k'] == 'audio']
cov = [r for r in aud if 'by' in r]
print('audio', len(aud), 'covered', len(cov), 'hours %.0f / %.0f' % (sum(r['dur'] for r in cov) / 3600, sum(r['dur'] for r in aud) / 3600))
for ch in sorted({r['ch'] for r in aud}):
    a = [r for r in aud if r['ch'] == ch]
    c = [r for r in a if 'by' in r]
    print(ch.ljust(16), len(a), len(c), '%.0fh %.0fh' % (sum(r['dur'] for r in a) / 3600, sum(r['dur'] for r in c) / 3600))
