import re, json, urllib.request, urllib.error, datetime, pathlib, sys, os, time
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
    # Paid API safety and cursor behavior: always mock external requests.
    from unittest.mock import patch
    with patch.dict(os.environ,{"X_BEARER_TOKEN":"test"},clear=True),patch(__name__+".x_request") as req:
        assert collect_x("tarkov",now,{})[1]=="トークン設定済み・有料API停止中"
        req.assert_not_called()
    state={}
    post=lambda pid:{"id":str(pid),"text":"test","created_at":now.isoformat()}
    replies=[{"data":{"id":"7"}},{"data":[post(10)],"meta":{"result_count":1,"next_token":"next"}},{"data":[post(9)],"meta":{"result_count":1}},{"data":[],"meta":{"result_count":0}}]
    with patch.dict(os.environ,{"X_BEARER_TOKEN":"test","X_API_ENABLED":"true"},clear=True),patch(__name__+".x_request",side_effect=replies) as req,patch(__name__+".extract_post",return_value=[]):
        assert collect_x("tarkov",now,state)[1]=="一部取得・残りを次回確認"
        assert "since_id" not in state
        assert collect_x("tarkov",now,state)[1]=="取得成功" and state["since_id"]=="10"
        assert "pagination_token=next" in req.call_args.args[0]
        assert collect_x("tarkov",now,state)[1]=="取得成功"
        assert "since_id=10" in req.call_args.args[0] and req.call_count==4
    print("Parser and X API guard/cursor tests passed")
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

def x_request(url, token):
    # Deliberately no automatic retries for a billable endpoint.
    req=urllib.request.Request(url, headers={"User-Agent":"TarkovPromoTracker/1.1","Authorization":"Bearer "+token})
    with urllib.request.urlopen(req, timeout=12) as response:
        result=json.loads(response.read(4000000))
    if not isinstance(result,dict) or result.get("errors"):
        raise ValueError("X API response error")
    return result

def collect_x(target, now, state):
    token=os.getenv("X_BEARER_TOKEN")
    if not token: return [],"要API設定"
    if os.getenv("X_API_ENABLED", "").lower() != "true":
        return [],"トークン設定済み・有料API停止中"
    from urllib.parse import urlencode
    if not state.get("user_id"):
        user=x_request("https://api.x.com/2/users/by/username/"+target,token)["data"]
        state["user_id"]=user["id"]
    # Cache the account ID, use the last completed cursor, and cap each run to one
    # timeline page. Never advance the cursor while a backlog remains.
    pending=state.get("pending")
    if not pending:
        pending={"start_time":(now-datetime.timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ"),"since_id":state.get("since_id"),"highest":None,"pagination_token":None}
    params={"tweet.fields":"created_at","max_results":10,"exclude":"retweets"}
    if pending.get("since_id"): params["since_id"]=pending["since_id"]
    else: params["start_time"]=pending["start_time"]
    if pending.get("pagination_token"): params["pagination_token"]=pending["pagination_token"]
    try:
        result=x_request("https://api.x.com/2/users/"+state["user_id"]+"/tweets?"+urlencode(params),token)
    except urllib.error.HTTPError as exc:
        if exc.code==400 and pending.get("pagination_token"):
            # Rebuild the same confirmed interval on the next scheduled run.
            state.pop("pending",None)
        raise
    meta=result.get("meta")
    posts=result.get("data",[])
    if not isinstance(meta,dict) or not isinstance(posts,list) or meta.get("result_count")!=len(posts):
        raise ValueError("Incomplete X API response")
    rows=[]
    for post in posts:
        pid=post["id"]
        rows.extend(extract_post(post["text"],post["created_at"],"https://x.com/"+target+"/status/"+pid,now))
        pending["highest"]=str(max(int(pid),int(pending["highest"] or 0)))
    state["fetched_posts"]=len(posts)
    if meta.get("next_token"):
        pending["pagination_token"]=meta["next_token"]
        state["pending"]=pending
        return rows,"一部取得・残りを次回確認"
    if pending.get("highest"): state["since_id"]=pending["highest"]
    state.pop("pending",None)
    return rows,"取得成功"

def collect(name, kind, target, now, state=None):
    rows=[]
    if kind=="telegram":
        html=request(target)
        if not BeautifulSoup(html,"html.parser").select(".tgme_widget_message"): raise ValueError("No posts")
        rows=list(parse(html,now))
    elif kind=="x":
        return collect_x(target, now, state if state is not None else {})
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
    status_path=pathlib.Path("monitor-status.json")
    previous=json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {"sources":[]}
    previous_sources={item["name"]:item for item in previous.get("sources",[])}
    x_state=previous.get("x_state",{})
    def run(item):
        name,kind,target=item
        state=x_state.setdefault(target,{}) if kind=="x" else None
        if state is not None: state.pop("fetched_posts",None)
        try:
            rows,status=collect(name,kind,target,now,state)
        except urllib.error.HTTPError as exc:
            rows,status=[], f"取得失敗 (HTTP {exc.code})"
        except Exception as exc:
            rows,status=[], "取得失敗 ("+type(exc).__name__+")"
        old=previous_sources.get(name,{})
        last_success=now.isoformat() if status=="取得成功" else old.get("last_success")
        if not last_success and old.get("status")=="取得成功": last_success=old.get("checked")
        record=dict(name=name,status=status,checked=now.isoformat(),count=len(rows),last_success=last_success)
        if state is not None and "fetched_posts" in state: record["fetched_posts"]=state["fetched_posts"]
        return rows,record
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(run,sources))
    rows=sorted([row for group,_ in results for row in group],key=lambda r:not r["limited"])
    pathlib.Path("monitor-status.json").write_text(json.dumps({"sources":[status for _,status in results],"x_state":x_state},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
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
