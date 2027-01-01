"""Draft transport: only used with mocked HTTP until migration and cutover.
Receipt checks compare the actual grouped text and bars, not certificate rules.
"""
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request

from rh_patient_grouped import snowflake
from rh_patient_grouped_delivery import decode_response
from rh_course_grouped import render_payload
from discord_documents import components_url

GUILD="1438686157268451420"
CHANNEL="1560380190507663360"

class NotSent(Exception): pass
class Uncertain(Exception): pass

def shape(components):
    if not isinstance(components,list) or len(components)!=1 or components[0].get("type")!=17:
        raise ValueError("Invalid grouped container")
    if components[0].get("accent_color") is not None:
        raise ValueError("Unexpected accent")
    result=[]
    for c in components[0]["components"]:
        if c.get("type")==10 and isinstance(c.get("content"),str):
            result.append((10,c["content"]))
        elif c.get("type")==12 and isinstance(c.get("items"),list) and len(c["items"])==1:
            item=c["items"][0]
            result.append((12,item["media"]["url"],item.get("description")))
        else:
            raise ValueError("Unexpected component")
    return result

def acknowledged(result,payload,webhook_id,mid=None):
    try:
        return (
            snowflake(result.get("id")) and (mid is None or result["id"]==mid)
            and result.get("channel_id")==CHANNEL and result.get("webhook_id")==webhook_id
            and bool(result.get("flags",0)&32768) and result.get("attachments")==[]
            and not result.get("embeds") and not result.get("content")
            and shape(result["components"])==shape(payload["components"])
        )
    except (TypeError,ValueError,KeyError,AttributeError):
        return False

def prepared(reservation,event,*,visual=None):
    """Use only the reserved snapshot; all other sections are last confirmed."""
    if reservation["estado"]!="reservado": raise ValueError("Unavailable reservation")
    employee=reservation["funcionario_discord_id"]; number=reservation["pagina"]
    snap=reservation["snapshot"]
    if snap["id"]!=reservation["solicitacao_id"]: raise ValueError("Snapshot mismatch")
    old=[(x["row"],x["event"]) for x in reservation["anteriores"]]
    pos=reservation["posicao"]-1
    if type(pos) is not int or pos<0 or pos>len(old): raise ValueError("Invalid position")
    if pos<len(old) and old[pos][0]["id"]!=snap["id"]: raise ValueError("Position mismatch")
    if any(r["id"]==snap["id"] for i,(r,_) in enumerate(old) if i!=pos):
        raise ValueError("Duplicate request")
    new=list(old); new[pos:pos+1]=[(snap,event)]
    mid=reservation["mensagem_anterior"]
    if bool(old)!=bool(mid): raise ValueError("Unconfirmed page")
    previous=render_payload(old,employee,number,visual=visual) if old else None
    return render_payload(new,employee,number,visual=visual),previous

def send(url,mid,payload,previous,*,opener):
    """No default network opener. Caller must supply a verified no-redirect opener.
    Distinguishes a pre-write failure from uncertain POST or PATCH.
    Never retries a write here.
    """
    try:
        p=urlsplit(url)
        m=re.fullmatch(r"/api(?:/v[0-9]+)?/webhooks/([1-9][0-9]{16,19})/[A-Za-z0-9_-]+/?",p.path)
        if p.scheme!="https" or p.netloc not in ("discord.com","discordapp.com") or p.fragment or p.query not in ("","wait=true") or not m:
            raise ValueError("Invalid webhook")
        base=urlunsplit((p.scheme,p.netloc,p.path.rstrip("/"),"",""))
        wid=m.group(1)
        headers={"User-Agent":"HP-OASIS-RP/1.0","Content-Type":"application/json"}
        meta=decode_response(opener,Request(base,headers=headers),10)
        if (meta.get("id"),meta.get("guild_id"),meta.get("channel_id"))!=(wid,GUILD,CHANNEL):
            raise ValueError("Wrong webhook destination")
        if mid:
            if not snowflake(mid) or previous is None: raise ValueError("Unconfirmed previous message")
            dest=base+"/messages/"+mid
            old=decode_response(opener,Request(dest,headers=headers),10)
            if not acknowledged(old,previous,wid,mid): raise ValueError("Previous message differs")
            if acknowledged(old,payload,wid,mid): return mid
        else:
            if previous is not None: raise ValueError("Missing previous message")
            dest=base+"?wait=true"
        request=Request(components_url(dest),data=json.dumps(payload,ensure_ascii=False).encode(),headers=headers,method="PATCH" if mid else "POST")
    except Exception as exc:
        raise NotSent("Publication not started; verify destination and prior receipt") from None
    try:
        result=decode_response(opener,request,18)
        if not acknowledged(result,payload,wid,mid): raise ValueError("Unexpected receipt")
        return result["id"]
    except HTTPError as exc:
        # Only an explicit rejection can be retried. All other writes are uncertain.
        if exc.code in (400,401,403,404,405,413,415,422,429):
            raise NotSent("Discord rejected publication") from None
        raise Uncertain("Publication requires reconciliation") from None
    except Exception:
        raise Uncertain("Publication requires reconciliation") from None
