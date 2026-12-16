import re, json, urllib.request, urllib.error, datetime, pathlib, sys, os, time
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
UTC=datetime.timezone.utc
URL="https://t.me/s/escapefromtarkovEN"
TELEGRAM_CHANNELS={"escapefromtarkoven","escapefromtarkovru","escapefromtarkovarena"}
PROMO_RE=r"promo\s*code|промокод"
AD_RE=r"GearUP|discount|coupon|partner|giveaway|скидк|купон|партн[её]р|розыгрыш"
def parse(html, now, channel="escapefromtarkovEN"):
    if channel.lower() not in TELEGRAM_CHANNELS: raise ValueError("Untrusted Telegram channel")
    soup=BeautifulSoup(html,"html.parser")
    for post in soup.select(".tgme_widget_message"):
        body=post.select_one(".tgme_widget_message_text")
        stamp=post.select_one("time[datetime]")
        ident=post.get("data-post","")
        if not body or not stamp or not re.fullmatch(re.escape(channel)+r"/\d+",ident,re.I): continue
        t=body.get_text("\n",strip=True)
        if not re.search(PROMO_RE,t,re.I) or re.search(AD_RE,t,re.I): continue
        if not re.search(r"launcher|in.game|profile page|all players|Tarcoin|escapefromtarkov\.com|tarkov\.com|лаунчер|в игре|личн\w* кабинет|активир\w*|таркоин",t,re.I): continue
        limited=bool(re.search(r"limited to [\d,.]+ activations|first [\d,.]+ (?:players|users|activations)|first.come.first.served|первых?\s+[\d ,.]+\s+(?:игрок|пользовател|активац)|первым\s+[\d ,.]+\s+(?:игрок|пользовател)|(?:ограничен\w*|лимит)\s+(?:до\s+)?[\d ,.]+\s+активац",t,re.I))
        if not limited and re.search(r"limited|first \d|activation limit|ограничен|лимит|первых?\s+\d|первым\s+\d",t,re.I): continue
        issued=datetime.datetime.fromisoformat(stamp["datetime"].replace("Z","+00:00"))
        if not datetime.timedelta(0)<=now-issued<datetime.timedelta(hours=72): continue
        candidates=set(re.findall(r"(?m)^\s*([A-Z0-9][A-Z0-9-]{5,39})\s*$",t))
        candidates.update(x.get_text(strip=True) for x in body.select("code") if re.fullmatch(r"[A-Z0-9][A-Z0-9-]{5,39}",x.get_text(strip=True)))
        candidates.update(re.findall(r"(?im:promo\s*code|промокод)\s*[:：–—-]\s*([A-Z0-9][A-Z0-9-]{5,39})\b",t))
        if len(candidates)!=1: continue
        code=candidates.pop()
        if code in {"TARKOV","ESCAPEFROMTARKOV","TARKOVARENA","TWITCH","DISCORD","TELEGRAM"}: continue
        arena_only=bool(re.search(r"arena.only|only (?:in|for) arena|только (?:для|в) arena|только (?:для|в) арен",t,re.I))
        pve_only=bool(re.search(r"pve.only|only (?:in|for) pve|только (?:для|в) pve",t,re.I))
        pvp_only=bool(re.search(r"pvp.only|only (?:in|for) pvp|только (?:для|в) pvp",t,re.I))
        arena_tag=bool(re.search(r"#(?:TarkovArena|EscapefromTarkovArena)\b",t,re.I))
        eft_tag=bool(re.search(r"#EscapefromTarkov\b",t,re.I))
        if sum((arena_only,pve_only,pvp_only))>1: continue
        modes=["Arena"] if arena_only else ["PvE"] if pve_only else ["PvP"] if pvp_only else ["Arena"] if channel.lower()=="escapefromtarkovarena" and arena_tag and not eft_tag else ["EFT"] if channel.lower()!="escapefromtarkovarena" and not arena_tag and (eft_tag or "all players" in t.lower() or "все игроки" in t.lower()) else []
        if not modes: continue
        reward=re.search(r"(?:get|получите) ([\d,]+ (?:Tarcoin|таркоин\w*))",t,re.I)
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
    # Distinct official channels and conservative Russian/Arena extraction, plus bounded backfill.
    ru=fixture("Промокод: RUSSIACODE<br>Активируйте в лаунчере.<br>Лимит 100 активаций #EscapefromTarkov").replace("escapefromtarkovEN/123","escapefromtarkovRU/123")
    assert list(parse(ru,now,"escapefromtarkovRU"))[0]["code"]=="RUSSIACODE"
    assert not list(parse(ru,now))
    arena=fixture("Promo code: ARENACODE<br>Redeem in the launcher. First 100 players. #TarkovArena").replace("escapefromtarkovEN/123","escapefromtarkovarena/123")
    assert list(parse(arena,now,"escapefromtarkovarena"))[0]["modes"]==["Arena"]
    older=fixture("Technical update").replace("2026-12-14T12:00:00+00:00","2026-12-10T12:00:00+00:00").replace("/123","/122")
    stats={}
    with patch(__name__+".request",side_effect=[fixture(base),older]) as req:
        rows,status=collect_telegram(URL,now,stats)
        assert status=="取得成功" and len(rows)==1 and stats["fetched_posts"]==2 and req.call_count==2
    # Discord relay: only allowlisted platform crossposts, never member messages.
    def snowflake(dt): return str((int(dt.timestamp()*1000)-1420070400000)<<22)
    gid="1580000000000000001"; cid="1580000000000000002"; origin="1580000000000000003"
    original=snowflake(now-datetime.timedelta(hours=1))
    message={"id":snowflake(now-datetime.timedelta(minutes=5)),"timestamp":(now-datetime.timedelta(minutes=5)).isoformat(),"flags":2,"webhook_id":"1580000000000000004","message_reference":{"guild_id":gid,"channel_id":origin,"message_id":original},"content":"Promo code: DISCORDCODE\nRedeem in the launcher. First 100 players. #EscapefromTarkov"}
    fake={**message,"id":str(int(message["id"])+1),"flags":0}
    untrusted={**message,"id":str(int(message["id"])+2),"message_reference":{**message["message_reference"],"channel_id":"1580000000000000009"}}
    deleted={**message,"id":str(int(message["id"])+3),"flags":10}
    env={"DISCORD_BOT_TOKEN":"test","DISCORD_GUILD_ID":gid,"DISCORD_TRUSTED_CHANNEL_IDS":origin}
    with patch.dict(os.environ,env,clear=True),patch(__name__+".request",side_effect=[json.dumps({"id":cid,"guild_id":gid}),json.dumps([message,fake,untrusted,deleted])]):
        stats={}
        rows,status=collect_discord(cid,now,stats)
        assert status=="取得成功・公式転送分のみ" and len(rows)==1 and rows[0]["code"]=="DISCORDCODE"
        assert rows[0]["source"].endswith("/"+origin+"/"+original) and stats["fetched_posts"]==1 and not stats["text_window_complete"]
    with patch.dict(os.environ,{"DISCORD_BOT_TOKEN":"test","DISCORD_GUILD_ID":gid},clear=True),patch(__name__+".request",side_effect=[json.dumps({"id":cid,"guild_id":gid}),"[]"]):
        stats={}
        assert collect_discord(cid,now,stats)==([],"接続成功・公式転送元ID設定待ち") and stats["api_fetch_ok"]
    # Twitch requests are mocked; no token or live-stream data is required in tests.
    with patch.dict(os.environ,{},clear=True):
        assert collect_twitch("battlestategames",now,{})==([],"要Twitch API設定")
    with patch.dict(os.environ,{"TWITCH_CLIENT_ID":"test","TWITCH_CLIENT_SECRET":"test"},clear=True),patch(__name__+".twitch_app_token",return_value="mock-token"),patch(__name__+".twitch_get",side_effect=[{"data":[{"id":"123","login":"battlestategames"}]},{"data":[{"user_id":"123","type":"live","title":"Promo code announcement","started_at":now.isoformat()}]},{"data":[{"id":"456","user_id":"123","published_at":now.isoformat(),"title":"Promocode","description":""}],"pagination":{}}]):
        stats={}
        rows,status=collect_twitch("battlestategames",now,stats)
        assert not rows and "ライブ配信中" in status and stats["stream_live"] and stats["candidate_count"]==2
        assert stats["api_fetch_ok"] and not stats["chat_checked"] and not stats["video_content_checked"]
    with patch.dict(os.environ,{"TWITCH_CLIENT_ID":"test","TWITCH_CLIENT_SECRET":"test"},clear=True),patch(__name__+".twitch_app_token",return_value="mock-token"),patch(__name__+".twitch_get",side_effect=[{"data":[{"id":"123","login":"battlestategames"}]},{"data":[]},{"data":[],"pagination":{}}]):
        stats={}
        rows,status=collect_twitch("battlestategames",now,stats)
        assert not rows and "オフライン" in status and not stats["stream_live"] and stats["api_fetch_ok"]
    # Event-streamer mentions are leads only, never automatic registrations.
    with patch.dict(os.environ,{},clear=True):
        assert collect_streamers(now,{})==([],"要Twitch API設定")
    def mock_streamer_api(resource,params,*_):
        if resource=="users": return {"data":[{"login":"walker","id":"100"},{"login":"huntpremier","id":"200"}]}
        if resource=="streams": return {"data":[{"user_id":"100","type":"live","game_name":"Escape from Tarkov: Arena","title":"Promo code alert","started_at":now.isoformat()}]}
        if resource=="videos":
            uid=params["user_id"]
            return {"data":[{"id":uid,"user_id":uid,"published_at":now.isoformat(),"title":"Tarkov promo code" if uid=="100" else "Another game's promo code","description":""}],"pagination":{}}
        raise AssertionError(resource)
    with patch.dict(os.environ,{"TWITCH_CLIENT_ID":"test","TWITCH_CLIENT_SECRET":"test"},clear=True),patch.dict(STREAMER_WATCHLIST,{"walker":("test","https://t.me/escapefromtarkovEN/6971"),"huntpremier":("test","https://t.me/escapefromtarkovEN/6971"),"missing":("test","https://t.me/escapefromtarkovEN/6971")},clear=True),patch(__name__+".twitch_app_token",return_value="mock-token"),patch(__name__+".twitch_get",side_effect=mock_streamer_api):
        stats={}
        rows,status=collect_streamers(now,stats)
        assert not rows and "一部取得" in status and stats["channel_count"]==2 and stats["tarkov_live_count"]==1 and stats["candidate_count"]==2
        assert stats["api_fetch_ok"] and not stats["chat_checked"] and not stats["video_content_checked"]
    print("Parser, Telegram backfill, X API guard/cursor, Discord relay, Twitch metadata, and streamer tests passed")
def request(url, headers=None):
    for attempt in range(2):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"TarkovPromoTracker/1.1",**(headers or {})})
            with urllib.request.urlopen(req,timeout=12) as response:
                return response.read(4000000)
        except urllib.error.HTTPError as exc:
            # Respect access denial and server rate limits; do not retry these.
            if attempt or exc.code<500: raise
            time.sleep(1)
        except (urllib.error.URLError,TimeoutError):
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

def collect_telegram(target, now, state):
    from urllib.parse import urlencode, urlsplit
    parsed=urlsplit(target)
    channel=parsed.path.rsplit("/",1)[-1]
    if parsed.scheme!="https" or parsed.hostname!="t.me" or channel.lower() not in TELEGRAM_CHANNELS:
        raise ValueError("Untrusted Telegram channel")
    cutoff=now-datetime.timedelta(hours=72)
    seen=set()
    scanned=[]
    candidates=[]
    media_only=0
    rows=[]
    before=None
    covered=False
    for page in range(3):
        url=target if before is None else target+"?"+urlencode({"before":before})
        soup=BeautifulSoup(request(url),"html.parser")
        entries=[]
        for post in soup.select(".tgme_widget_message"):
            ident=post.get("data-post","")
            stamp=post.select_one("time[datetime]")
            if not stamp or not re.fullmatch(re.escape(channel)+r"/\d+",ident,re.I): continue
            date=datetime.datetime.fromisoformat(stamp["datetime"].replace("Z","+00:00"))
            if date.tzinfo is None or date>now: continue
            entries.append((int(ident.rsplit("/",1)[-1]),ident,date,post))
        if not entries:
            if page==0: raise ValueError("No dated posts")
            break
        ids=[e[0] for e in entries]
        if before is not None and min(ids)>=before: break
        for pid,ident,date,post in entries:
            if pid in seen: continue
            seen.add(pid)
            scanned.append(date)
            if date<cutoff: continue
            body=post.select_one(".tgme_widget_message_text")
            if not body:
                media_only+=1
                continue
            parsed_rows=list(parse(str(post),now,channel))
            rows.extend(parsed_rows)
            if not parsed_rows and re.search(PROMO_RE,body.get_text(" ",strip=True),re.I) and not re.search(AD_RE,body.get_text(" ",strip=True),re.I):
                candidates.append("https://t.me/"+ident)
        if min(e[2] for e in entries)<=cutoff:
            covered=True
            break
        before=min(ids)
    state.update(fetched_posts=len(seen),coverage_from=min(scanned).isoformat(),coverage_to=max(scanned).isoformat(),text_window_complete=covered,unreviewed_candidate_urls=candidates[:20],candidate_count=len(candidates),media_only_posts=media_only)
    return rows,"取得成功" if covered else "一部取得・72時間分の範囲未確認"

def collect_discord(target, now, state):
    # Read-only bot access to the owner's relay channel. Accept only verified
    # Discord Channel Following crossposts from explicitly approved source channels.
    from urllib.parse import urlencode
    token=os.getenv("DISCORD_BOT_TOKEN")
    guild=os.getenv("DISCORD_GUILD_ID")
    if not token or not target or not guild:
        return [],"要Bot権限・チャンネル設定"
    if not all(re.fullmatch(r"\d{17,20}",x) for x in (target,guild)):
        raise ValueError("Invalid Discord ID")
    approved={x.strip() for x in os.getenv("DISCORD_TRUSTED_CHANNEL_IDS","").split(",") if re.fullmatch(r"\d{17,20}",x.strip())}
    headers={"Authorization":"Bot "+token}
    endpoint="https://discord.com/api/v10/channels/"+target
    channel=json.loads(request(endpoint,headers))
    if channel.get("id")!=target or channel.get("guild_id")!=guild:
        raise ValueError("Discord relay channel mismatch")
    if not approved:
        posts=json.loads(request(endpoint+"/messages?limit=1",headers))
        if not isinstance(posts,list): raise ValueError("API error")
        state["api_fetch_ok"]=True
        return [],"接続成功・公式転送元ID設定待ち"
    cutoff=now-datetime.timedelta(hours=72)
    dates=[]
    trusted_dates=[]
    seen=set()
    rows=[]
    candidates=[]
    media=0
    trusted=0
    before=None
    complete=False
    for _ in range(3):
        params={"limit":100}
        if before is not None: params["before"]=before
        posts=json.loads(request(endpoint+"/messages?"+urlencode(params),headers))
        if not isinstance(posts,list): raise ValueError("API error")
        state["api_fetch_ok"]=True
        if not posts:
            complete=True
            break
        ids=[]
        for post in posts:
            pid=post["id"]
            if not re.fullmatch(r"\d{17,20}",pid): raise ValueError("Invalid message ID")
            ids.append(int(pid))
            if pid in seen: continue
            seen.add(pid)
            received=datetime.datetime.fromisoformat(post["timestamp"].replace("Z","+00:00"))
            dates.append(received)
            if received<cutoff or received>now: continue
            flags=post.get("flags",0)
            ref=post.get("message_reference") or {}
            source_channel=ref.get("channel_id","")
            source_guild=ref.get("guild_id","")
            source_message=ref.get("message_id","")
            if not (flags & 2) or flags & 8 or not post.get("webhook_id"):
                continue
            if source_channel not in approved or source_channel==target or not all(re.fullmatch(r"\d{17,20}",x or "") for x in (source_guild,source_message)):
                continue
            # Original publication time from the original message's snowflake.
            issued=datetime.datetime.fromtimestamp(((int(source_message)>>22)+1420070400000)/1000,UTC)
            if not cutoff<=issued<=now: continue
            trusted+=1
            trusted_dates.append(issued)
            source="https://discord.com/channels/"+source_guild+"/"+source_channel+"/"+source_message
            body=post.get("content") or ""
            found=list(extract_post(body,issued.isoformat(),source,now)) if body.strip() else []
            rows.extend(found)
            has_media=bool(post.get("attachments") or post.get("embeds"))
            if has_media: media+=1
            if not found and (has_media or not body.strip() or re.search(PROMO_RE,body,re.I) and not re.search(AD_RE,body,re.I)):
                candidates.append(source)
        if min(dates)<=cutoff or len(posts)<100:
            complete=True
            break
        if before is not None and min(ids)>=int(before): break
        before=str(min(ids))
    state.update(fetched_posts=trusted,relay_messages_scanned=len(seen),relay_scan_complete=complete,
                 text_window_complete=False,unreviewed_candidate_urls=candidates[:20],
                 candidate_count=len(candidates),media_only_posts=media)
    if trusted_dates:
        state.update(coverage_from=min(trusted_dates).isoformat(),coverage_to=max(trusted_dates).isoformat())
    if not complete: return rows,"一部取得・転送チャンネルの取得範囲未確認"
    if not trusted: return rows,"接続成功・公式転送未確認"
    return rows,"取得成功・公式転送分のみ"

def twitch_app_token(client_id, client_secret):
    # Obtain an app token for this execution; never persist it to the repo.
    from urllib.parse import urlencode
    data=urlencode({"client_id":client_id,"client_secret":client_secret,"grant_type":"client_credentials"}).encode("utf-8")
    req=urllib.request.Request("https://id.twitch.tv/oauth2/token",data=data,headers={"Content-Type":"application/x-www-form-urlencoded","User-Agent":"TarkovPromoTracker/1.2"},method="POST")
    with urllib.request.urlopen(req,timeout=12) as res:
        payload=json.loads(res.read(1000000))
    token=payload.get("access_token")
    if not isinstance(token,str) or not token: raise ValueError("Twitch token response")
    return token

def twitch_get(resource, params, client_id, token):
    from urllib.parse import urlencode
    url="https://api.twitch.tv/helix/"+resource+"?"+urlencode(params)
    data=json.loads(request(url,{"Client-Id":client_id,"Authorization":"Bearer "+token}))
    if not isinstance(data,dict) or not isinstance(data.get("data"),list):
        raise ValueError("Invalid Twitch API response")
    return data

def collect_twitch(target, now, state):
    client_id=os.getenv("TWITCH_CLIENT_ID")
    client_secret=os.getenv("TWITCH_CLIENT_SECRET")
    if not client_id or not client_secret: return [],"要Twitch API設定"
    # This collector is restricted to public metadata for the official BSG channel.
    if target!="battlestategames": raise ValueError("Untrusted Twitch channel")
    state.update(video_content_checked=False,chat_checked=False)
    token=twitch_app_token(client_id,client_secret)
    users=twitch_get("users",{"login":target},client_id,token)["data"]
    if len(users)!=1 or users[0].get("login","").lower()!=target: raise ValueError("Official Twitch channel not found")
    uid=users[0]["id"]
    streams=twitch_get("streams",{"user_id":uid},client_id,token)["data"]
    if len(streams)>1 or any(s.get("user_id")!=uid or s.get("type")!="live" for s in streams):
        raise ValueError("Unexpected Twitch stream data")
    state.update(api_fetch_ok=True,stream_live=bool(streams),stream_url="https://www.twitch.tv/"+target)
    candidates=[]
    if streams:
        stream=streams[0]
        state.update(stream_title=stream.get("title",""),stream_started_at=stream.get("started_at"))
        if re.search(PROMO_RE,stream.get("title",""),re.I) and not re.search(AD_RE,stream.get("title",""),re.I):
            candidates.append(state["stream_url"])
    # Public archive metadata only. The title/description may be edited and does
    # not establish that a code was issued at the stream's start or is valid.
    label="ライブ配信中" if streams else "オフライン"
    try:
        data=twitch_get("videos",{"user_id":uid,"first":20,"period":"week","sort":"time","type":"all"},client_id,token)
        cutoff=now-datetime.timedelta(hours=72)
        dates=[]
        recent=0
        for v in data["data"]:
            if v.get("user_id")!=uid or not re.fullmatch(r"\d+",v.get("id","")): continue
            if not v.get("published_at"): continue
            date=datetime.datetime.fromisoformat(v["published_at"].replace("Z","+00:00"))
            if date>now: continue
            dates.append(date)
            if date<cutoff: continue
            recent+=1
            text=(v.get("title") or "")+"\n"+(v.get("description") or "")
            if re.search(PROMO_RE,text,re.I) and not re.search(AD_RE,text,re.I):
                candidates.append("https://www.twitch.tv/videos/"+v["id"])
        state.update(vod_metadata_count=recent,metadata_window_complete=(not data.get("pagination",{}).get("cursor") or bool(dates and min(dates)<=cutoff)))
        if dates: state["latest_vod_published_at"]=max(dates).isoformat()
    except urllib.error.HTTPError as exc:
        state.update(candidate_count=len(candidates),unreviewed_candidate_urls=candidates[:20],metadata_window_complete=False,vod_error="HTTP "+str(exc.code))
        return [],"配信状況取得成功（"+label+"）・アーカイブ取得失敗・映像/チャット未確認"
    except Exception as exc:
        state.update(candidate_count=len(candidates),unreviewed_candidate_urls=candidates[:20],metadata_window_complete=False,vod_error=type(exc).__name__)
        return [],"配信状況取得成功（"+label+"）・アーカイブ取得失敗・映像/チャット未確認"
    state.update(candidate_count=len(candidates),unreviewed_candidate_urls=candidates[:20])
    return [],"配信情報取得成功（"+label+"）・映像/チャット未確認"

# These are channels explicitly linked or creators named in public BSG event
# announcements, not proof of permanent partnership or code-issuing authority.
STREAMER_WATCHLIST={
    "walker":("公式告知で配信URLを案内","https://t.me/escapefromtarkovEN/6971"),
    "huntpremier":("公式告知で配信URLを案内","https://t.me/escapefromtarkovEN/6971"),
    "theburntpeanut":("公式告知で配信URLを案内","https://t.me/escapefromtarkovEN/6777"),
    **{login:("公式イベント参加名掲載・Twitchアカウント名照合","https://t.me/escapefromtarkovEN/6777") for login in
       ("hutchmf","heyyouvideogame","viibiin","gingy","lvndmark","shroud","pestily","stankrat","tigz")}
}
STREAMER_PROMO_RE=r"promo[\s-]*code|redeem[\s-]*code|промокод|プロモコード|引換コード|数量限定コード"
TARKOV_CONTEXT_RE=r"tarkov|escapefromtarkov|タルコフ|тарков"

def collect_streamers(now, state):
    client_id=os.getenv("TWITCH_CLIENT_ID")
    client_secret=os.getenv("TWITCH_CLIENT_SECRET")
    if not client_id or not client_secret: return [],"要Twitch API設定"
    state.update(video_content_checked=False,chat_checked=False,watchlist_size=len(STREAMER_WATCHLIST),
                 watchlist_scope="公式イベント案内・参加者名に基づく限定リスト（恒常公認未確認）")
    token=twitch_app_token(client_id,client_secret)
    result=twitch_get("users",[("login",name) for name in STREAMER_WATCHLIST],client_id,token)["data"]
    by_login={u["login"].lower():u["id"] for u in result if u.get("login","").lower() in STREAMER_WATCHLIST and re.fullmatch(r"\d+",u.get("id",""))}
    if not by_login: raise ValueError("No configured Twitch channels found")
    live=twitch_get("streams",[("user_id",uid) for uid in by_login.values()]+[("first",100)],client_id,token)["data"]
    by_uid={s["user_id"]:s for s in live if s.get("user_id") in by_login.values() and s.get("type")=="live"}
    if len(by_uid)!=len(live): raise ValueError("Unexpected streamer live data")
    state["api_fetch_ok"]=True
    cutoff=now-datetime.timedelta(hours=72)
    def check(item):
        login,basis=item
        rec={"login":login,"url":"https://www.twitch.tv/"+login,"source":basis[1],"basis":basis[0]}
        uid=by_login.get(login)
        if not uid:
            rec.update(status="アカウント未確認",stream_live=None,vod_metadata_complete=False)
            return rec,[]
        stream=by_uid.get(uid)
        tarkov=bool(stream and (re.search(TARKOV_CONTEXT_RE,stream.get("game_name",""),re.I) or re.search(TARKOV_CONTEXT_RE,stream.get("title",""),re.I)))
        rec.update(status="取得成功",stream_live=bool(stream),tarkov_live=tarkov)
        candidates=[]
        if tarkov:
            rec.update(stream_title=stream.get("title",""),stream_started_at=stream.get("started_at"))
            if re.search(STREAMER_PROMO_RE,stream.get("title",""),re.I):
                candidates.append(rec["url"])
        # Use public metadata only, in parallel with bounded per-channel queries.
        try:
            result=twitch_get("videos",{"user_id":uid,"first":10,"period":"week","sort":"time","type":"all"},client_id,token)
            dates=[]
            recent=0
            for v in result["data"]:
                if v.get("user_id")!=uid or not re.fullmatch(r"\d+",v.get("id","")) or not v.get("published_at"): continue
                date=datetime.datetime.fromisoformat(v["published_at"].replace("Z","+00:00"))
                if date>now: continue
                dates.append(date)
                if date<cutoff: continue
                recent+=1
                body=(v.get("title") or "")+"\n"+(v.get("description") or "")
                if re.search(TARKOV_CONTEXT_RE,body,re.I) and re.search(STREAMER_PROMO_RE,body,re.I):
                    candidates.append("https://www.twitch.tv/videos/"+v["id"])
            complete=not result.get("pagination",{}).get("cursor") or bool(dates and min(dates)<=cutoff)
            rec.update(vod_metadata_count=recent,vod_metadata_complete=complete)
            if not complete: rec["status"]="一部取得・VOD範囲未確認"
        except urllib.error.HTTPError as exc:
            rec.update(status="配信情報取得・VOD失敗",vod_error="HTTP "+str(exc.code),vod_metadata_complete=False)
        except Exception as exc:
            rec.update(status="配信情報取得・VOD失敗",vod_error=type(exc).__name__,vod_metadata_complete=False)
        return rec,candidates
    with ThreadPoolExecutor(max_workers=4) as pool:
        checked=list(pool.map(check,STREAMER_WATCHLIST.items()))
    channels=[r for r,_ in checked]
    candidates=list(dict.fromkeys(url for _,group in checked for url in group))
    complete=all(c.get("vod_metadata_complete") for c in channels)
    state.update(channels=channels,channel_count=len(by_login),live_count=sum(bool(c.get("stream_live")) for c in channels),
                 tarkov_live_count=sum(bool(c.get("tarkov_live")) for c in channels),
                 metadata_window_complete=complete,candidate_count=len(candidates),unreviewed_candidate_urls=candidates[:30])
    # Third-party mentions are leads, never verified codes or official statements.
    return [],("配信情報取得成功" if complete else "一部取得・アカウント/VOD範囲未確認")+"（公式イベント関連）・映像/チャット未確認"

def collect(name, kind, target, now, state=None):
    rows=[]
    if kind=="telegram":
        return collect_telegram(target,now,state if state is not None else {})
    elif kind=="x":
        return collect_x(target, now, state if state is not None else {})
    elif kind=="discord":
        return collect_discord(target,now,state if state is not None else {})
    elif kind=="website":
        soup=BeautifulSoup(request(target),"html.parser")
        if not soup.get_text(strip=True): raise ValueError("Empty page")
        # No automatic registration without a dated, attributable announcement.
        return [],"公開ページ取得・コード自動判定未対応"
    elif kind=="twitch":
        return collect_twitch(target,now,state if state is not None else {})
    elif kind=="streamer":
        return collect_streamers(now,state if state is not None else {})
    else:
        return [],"要監視元設定"
    return rows,"取得成功"

def main():
    now=datetime.datetime.now(UTC)
    sources=[("Nikita公式X","x","nikgeneburn"),("タルコフ公式X","x","tarkov"),("BSG公式X","x","bstategames"),("Arena公式X","x","tarkovarena"),("公式Telegram","telegram",URL),("公式Telegram ロシア語","telegram","https://t.me/s/escapefromtarkovRU"),("Arena公式Telegram","telegram","https://t.me/s/escapefromtarkovarena"),("公式Discord","discord",os.getenv("DISCORD_CHANNEL_ID","")),("公式Twitch","twitch","battlestategames"),("公式サイト","website","https://www.escapefromtarkov.com/"),("公認ストリーマー","streamer","")]
    status_path=pathlib.Path("monitor-status.json")
    previous=json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {"sources":[]}
    previous_sources={item["name"]:item for item in previous.get("sources",[])}
    x_state=previous.get("x_state",{})
    def run(item):
        name,kind,target=item
        state=x_state.setdefault(target,{}) if kind=="x" else {} if kind in {"telegram","discord","twitch","streamer"} else None
        if state is not None: state.pop("fetched_posts",None)
        try:
            rows,status=collect(name,kind,target,now,state)
        except urllib.error.HTTPError as exc:
            rows,status=[], f"取得失敗 (HTTP {exc.code})"
        except Exception as exc:
            rows,status=[], "取得失敗 ("+type(exc).__name__+")"
        old=previous_sources.get(name,{})
        last_success=now.isoformat() if status=="取得成功" or kind in {"discord","twitch","streamer"} and state.get("api_fetch_ok") else old.get("last_success")
        if not last_success and old.get("status")=="取得成功": last_success=old.get("checked")
        record=dict(name=name,status=status,checked=now.isoformat(),count=len(rows),last_success=last_success)
        if state is not None and "fetched_posts" in state: record["fetched_posts"]=state["fetched_posts"]
        if kind in {"telegram","discord","twitch","streamer"} and state: record.update(state)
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
