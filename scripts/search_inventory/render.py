import json, fitz, os, random
random.seed(7)
r = [x for x in json.load(open('final.json')) if 'enc' in x]
pick = []
pres = [x for x in r if x['k']=='transcript' and x['enc']=='pres']
uni = [x for x in r if x['k']=='transcript' and x['enc']=='uni']
for x in random.sample(pres, 3): pick.append((x, 'gt'))
for ch in ('adeiat_adhkar','aemal_alqulub','fiqhalhajj','Alashbal1'):
    pick.append((random.choice([x for x in uni if x['ch']==ch]), 'uni'))
pick.append(([x for x in r if x['k']=='sharh_book'][0], 'scan'))
os.makedirs('ocr', exist_ok=True)
man = []
for x, g in pick:
    doc = fitz.open('pdfs/' + x['url'].rsplit('/',1)[-1])
    for pn in random.sample(range(1, doc.page_count), 3):
        name = f"ocr/{g}_{x['ch']}_{x['id']}_p{pn}"
        doc[pn].get_pixmap(dpi=300).save(name + '.png')
        open(name + '.pdf.txt', 'w').write(doc[pn].get_text(flags=fitz.TEXTFLAGS_TEXT & ~fitz.TEXT_PRESERVE_LIGATURES))
        man.append(name)
        print(name, x['title'][:50])
json.dump(man, open('ocr/manifest.json','w'))
