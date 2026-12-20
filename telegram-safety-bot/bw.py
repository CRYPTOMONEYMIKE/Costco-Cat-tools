import safety_tools as ST, json
a='BwWK17cbHxwWBKZkUYvzxLcNQ1YVyaFezduWbtm2de6s'
for prog in ['TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA','TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb']:
  r,e=ST.rpc2('getTokenAccountsByOwner',[a,{'programId':prog},{'encoding':'jsonParsed'}],timeout=20,tries=3)
  vals=((r or {}).get('value') or [])
  print(prog[:6], e, 'token accounts', len(vals))
  rows=[]
  for v in vals:
    i=v['account']['data']['parsed']['info']
    rows.append((i['mint'], i['tokenAmount']['uiAmount']))
  rows.sort(key=lambda x: -(x[1] or 0))
  for m,u in rows[:8]: print('  ', m, u)
