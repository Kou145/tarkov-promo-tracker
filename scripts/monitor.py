import re, json, urllib.request, datetime, pathlib, sys
from bs4 import BeautifulSoup
UTC=datetime.timezone.utc
URL="https://t.me/s/escapefromtarkovEN"
def parse(html, now):
    soup=BeautifulSoup(html,"html.parser")
    for post in soup.select(".tgme_widget_message"):
        body=post.select_one(".tgme_widget_message_text")
        stamp=post.select_one("time[datetime]")
        ident=post.get("data-post","")
        if not body or not stamp or not re.fullmatch(r"escapefromtarkovEN/\d+",ident,re.I): continue
        t=body.get_text("\n",strip=True)
        if not re.search(r"promo\s*code",t,re.I) or re.search(r"GearUP|discount|coupon|partner|giveaway",t,re.I): continue
        if not re.search(r"launcher|in.game|profile page|all players|Tarcoin|escapefromtarkov\.com",t,re.I): continue
        limited=bool(re.search(r"limited to [\d,.]+ activations|first [\d,.]+ (?:players|users|activations)|first.come.first.served",t,re.I))
        if not limited and re.search(r"limited|first \d|activation limit",t,re.I): continue
        issued=datetime.datetime.fromisoformat(stamp["datetime"].replace("Z","+00:00"))
        if not datetime.timedelta(0)<=now-issued<datetime.timedelta(hours=72): continue
        candidates=set(re.findall(r"(?m)^\s*([A-Z0-9][A-Z0-9-]{5,39})\s*$",t))
        candidates.update(x.get_text(strip=True) for x in body.select("code") if re.fullmatch(r"[A-Z0-9][A-Z0-9-]{5,39}",x.get_text(strip=True)))
        if len(candidates)!=1: continue
        code=candidates.pop()
        if code in {"TARKOV","ESCAPEFROMTARKOV","TARKOVARENA","TWITCH","DISCORD","TELEGRAM"}: continue
        modes=["Arena"] if re.search(r"arena.only|only (?:in|for) arena",t,re.I) else ["PvE"] if re.search(r"pve.only|only (?:in|for) pve",t,re.I) else ["PvP"] if re.search(r"pvp.only|only (?:in|for) pvp",t,re.I) else ["EFT"] if "#EscapefromTarkov" in t or "all players" in t.lower() else []
        if not modes: continue
        reward=re.search(r"get ([\d,]+ Tarcoin)",t,re.I)
        yield dict(code=code,modes=modes,limited=limited,issued=issued.isoformat(),reward=reward.group(1) if reward else "未確認",expiry="",valid="未確認",updated=now.date().isoformat(),source="https://t.me/"+ident)
def test():
    now=datetime.datetime(2026,12,15,tzinfo=UTC)
    def fixture(t):
        return '<div class="tgme_widget_message" data-post="escapefromtarkovEN/123"><time datetime="2026-12-14T12:00:00+00:00"></time><div class="tgme_widget_message_text">'+t+'</div></div>'
    base="Use the promocode below to get 100 Tarcoin!<br>EXAMPLECODE<br>The promocode is limited to 50,000 activations - redeem it in the launcher! #EscapefromTarkov"
    rows=list(parse(fixture(base),now))
    assert len(rows)==1 and rows[0]["limited"] and rows[0]["reward"]=="100 Tarcoin"
    assert not list(parse(fixture(base+" GearUP"),now))
    assert not list(parse(fixture(base),now+datetime.timedelta(days=4)))
    assert not list(parse(fixture("Technical update<br>EXAMPLECODE"),now))
    print("4 tests passed")
def main():
    now=datetime.datetime.now(UTC)
    req=urllib.request.Request(URL,headers={"User-Agent":"TarkovPromoTracker/1.0"})
    with urllib.request.urlopen(req,timeout=30) as response: html=response.read()
    if not BeautifulSoup(html,"html.parser").select(".tgme_widget_message"): raise RuntimeError("No Telegram posts retrieved")
    p=pathlib.Path("codes.json")
    data=json.loads(p.read_text(encoding="utf-8"))
    known={x["code"].upper() for x in data["codes"]}
    added=0
    for row in parse(html,now):
        if row["code"] not in known:
            data["codes"].append(row); known.add(row["code"]); added+=1
    if added: p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("New codes:",added)
if __name__=="__main__":
    test() if "--test" in sys.argv else main()
