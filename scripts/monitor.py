import re, json, urllib.request, datetime, pathlib, sys, os, time
from concurrent.futures import ThreadPoolExecutor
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
def request(url, headers=None):
    for attempt in range(2):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"TarkovPromoTracker/1.1",**(headers or {})})
            with urllib.request.urlopen(req,timeout=12) as response:
                return response.read(4000000)
        except Exception:
            if attempt: raise
            time.sleep(1)

def extract_post(body, stamp, source, now):
    # Reuse the conservative parser; preserve the actual source URL.
    from html import escape
    html='<div class="tgme_widget_message" data-post="escapefromtarkovEN/1"><time datetime="'+escape(stamp,quote=True)+'"></time><div class="tgme_widget_message_text">'+escape(body).replace("\n","<br>")+'</div></div>'
    for row in parse(html,now):
        row["source"]=source
        yield row

def collect(name, kind, target, now):
    rows=[]
    if kind=="telegram":
        html=request(target)
        if not BeautifulSoup(html,"html.parser").select(".tgme_widget_message"): raise ValueError("No posts")
        rows=list(parse(html,now))
    elif kind=="x":
        token=os.getenv("X_BEARER_TOKEN")
        if not token: return [],"要API設定"
        if os.getenv("X_API_ENABLED", "").lower() != "true": return [],"トークン設定済み・有料API停止中"
        from urllib.parse import urlencode
        headers={"Authorization":"Bearer "+token}
        user=json.loads(request("https://api.x.com/2/users/by/username/"+target,headers))["data"]["id"]
        query=urlencode({"tweet.fields":"created_at","max_results":10,"exclude":"retweets,replies"})
        posts=json.loads(request("https://api.x.com/2/users/"+user+"/tweets?"+query,headers))
        if posts.get("errors"): raise ValueError("API error")
        for post in posts.get("data",[]):
            rows.extend(extract_post(post["text"],post["created_at"],"https://x.com/"+target+"/status/"+post["id"],now))
    elif kind=="discord":
        token=os.getenv("DISCORD_BOT_TOKEN")
        if not token or not target: return [],"要Bot権限・チャンネル設定"
        posts=json.loads(request("https://discord.com/api/v10/channels/"+target+"/messages?limit=50",{"Authorization":"Bot "+token}))
        if not isinstance(posts,list): raise ValueError("API error")
        # Only explicitly allowlisted announcement authors may publish codes.
        authors=set(os.getenv("DISCORD_TRUSTED_AUTHOR_IDS","").split(","))-{""}
        if not authors: return [],"要公式投稿者ID設定"
        for post in posts:
            if post.get("author",{}).get("id") in authors:
                rows.extend(extract_post(post["content"],post["timestamp"],"https://discord.com/channels/"+os.getenv("DISCORD_GUILD_ID","@me")+"/"+target+"/"+post["id"],now))
    elif kind=="website":
        soup=BeautifulSoup(request(target),"html.parser")
        if not soup.get_text(strip=True): raise ValueError("Empty page")
        # No automatic registration without a dated, attributable announcement.
        return [],"公開ページ取得・コード自動判定未対応"
    elif kind=="twitch":
        return [],"要配信チャット接続設定"
    else:
        return [],"要公認配信者リスト設定"
    return rows,"取得成功"

def main():
    now=datetime.datetime.now(UTC)
    sources=[("Nikita公式X","x","nikgeneburn"),("タルコフ公式X","x","tarkov"),("BSG公式X","x","bstategames"),("Arena公式X","x","tarkovarena"),("公式Telegram","telegram",URL),("公式Discord","discord",os.getenv("DISCORD_CHANNEL_ID","")),("公式Twitch","twitch","battlestategames"),("公式サイト","website","https://www.escapefromtarkov.com/"),("公認ストリーマー","streamer","")]
    def run(item):
        name,kind,target=item
        try:
            rows,status=collect(name,kind,target,now)
        except Exception as exc:
            rows,status=[], "取得失敗 ("+type(exc).__name__+")"
        return rows,dict(name=name,status=status,checked=now.isoformat(),count=len(rows))
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(run,sources))
    rows=sorted([row for group,_ in results for row in group],key=lambda r:not r["limited"])
    pathlib.Path("monitor-status.json").write_text(json.dumps({"sources":[status for _,status in results]},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    p=pathlib.Path("codes.json")
    data=json.loads(p.read_text(encoding="utf-8"))
    known={x["code"].upper() for x in data["codes"]}
    added=0
    for row in rows:
        if row["code"] not in known:
            data["codes"].append(row); known.add(row["code"]); added+=1
    if added: p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("New codes:",added)
if __name__=="__main__":
    test() if "--test" in sys.argv else main()
