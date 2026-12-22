import lookalike_v2 as L, sys
N=int(sys.argv[1])
rows=[l.split(',')[1].strip() for l in open('top-1m-cisco.csv')][:N]
hits=[]
for d in rows:
    r=L.lookalike_v2(d)
    if r and r.get('lookalike'): hits.append((d, r['brand'], r['matches'][0]['kind']))
print(len(rows), 'flagged', len(hits))
for h in hits: print(h)
