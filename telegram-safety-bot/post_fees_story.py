
import os,sys,re,json,time
HERE="/workspace/telegram"; os.chdir(HERE); sys.path.insert(0,HERE)
os.environ["DRY_RUN"]="0" if "--live" in sys.argv else "1"
import bot
raw=open("/workspace/research/trading_fees_pack_2026-12-13/telegram_post.md",encoding="utf-8").read()
body=raw.split("\n---\n",1)[1].strip()
body=body.replace("**","")
assert "\\n" not in body and len(body)<4000, len(body)
D="/workspace/research/trading_fees_pack_2026-12-13/"
imgs=[D+"chart1_spot_roundtrip_fees.png",D+"chart2_hidden_fee_stack.png",D+"chart3_perps_and_liquidation.png"]
th=bot.topic_id("crypto_class"); print("thread",th,"len",len(body))
REC=HERE+"/growth_posted.json"; rec=json.load(open(REC)) if os.path.exists(REC) else {}
if "trading_fees_2026-12-13" in rec and "--live" in sys.argv: sys.exit("already posted "+str(rec["trading_fees_2026-12-13"]))
r1=bot.send(body,"fees_story:text",thread=th)
print("text ok",r1.get("ok"),(r1.get("result") or {}).get("message_id"),r1.get("description"))
if not r1.get("ok"): sys.exit(1)
r2=bot.send_photos(imgs,"fees_story:charts",caption="Charts for the fee breakdown above. NFA.",thread=th)
res=r2.get("result"); ids=[m.get("message_id") for m in (res if isinstance(res,list) else [res or {}])]
print("charts ok",r2.get("ok"),ids,r2.get("description"))
if "--live" in sys.argv:
    rec["trading_fees_2026-12-13"]={"text_message_id":(r1.get("result") or {}).get("message_id"),"chart_message_ids":ids,"thread_id":th,"posted_at":time.strftime("%Y-%m-%d %H:%M:%S %Z")}
    json.dump(rec,open(REC,"w"),indent=1)
