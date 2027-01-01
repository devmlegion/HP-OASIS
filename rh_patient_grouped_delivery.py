"""Webhook transport for the disabled grouped-publication draft.

No real send until release, migration and visual checks. No bot or topic APIs.
"""
import base64
import hashlib
import json
import os
import re
import secrets
from dataclasses import fields
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit, urlencode, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from uuid import UUID
from rh_patient_grouped import CHANNELS, GROUPS, ICONS, Document, Page, attachment_payload, validate_receipt, snowflake, named_page

GROUP_WEBHOOK = {"psicologia":"PSICOLOGIA","pediatria":"PEDIATRIA","obstetricia":"OBSTETRICIA","exames":"LABORATORIO","segunda_via":"RH"}
GUILD = "1438686157268451420"
SECOND = {"adoption","apprentice","birth","vaccination"}
EXAMS = {"blood","urine","amniocentesis","toxoplasmosis","dna"}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

def safe_open(req, timeout=18):
    return build_opener(NoRedirect()).open(req,timeout=timeout)

def decode_response(opener, req, timeout=18):
    with opener(req,timeout=timeout) as r:
        data=json.loads(r.read(1_000_001))
    if not isinstance(data,dict): raise ValueError("Resposta inválida.")
    return data

def checked_url(url,group,opener):
    p=urlsplit(url)
    m=re.fullmatch(r"/api(?:/v[0-9]+)?/webhooks/([1-9][0-9]{16,19})/[A-Za-z0-9_-]+/?",p.path)
    if p.scheme!="https" or p.netloc not in ("discord.com","discordapp.com") or p.fragment or not m:
        raise ValueError("Webhook inválido.")
    base=urlunsplit((p.scheme,p.netloc,p.path.rstrip("/"),"",""))
    meta=decode_response(opener,Request(base,headers={"User-Agent":"HP-OASIS-RP/1.0"}),10)
    if (meta.get("id"),meta.get("guild_id"),meta.get("channel_id"))!=(m.group(1),GUILD,CHANNELS[group]):
        raise PermissionError("Webhook de destino divergente.")
    return base

def source_for(ticket):
    key=ticket["key"]
    if key not in GROUPS or type(ticket["second"]) is not bool or (ticket["second"] and key not in SECOND):
        raise ValueError("Documento inválido.")
    if ticket["second"] or key=="birth": return "documento",str(UUID(ticket["documento_id"]))
    if key in EXAMS: return "exame",ticket["emission"]
    return "atendimento",str(UUID(ticket["atendimento_id"]))

def decode_page(rows, number, mid):
    if not isinstance(rows,list) or not 1<=len(rows)<=10: raise ValueError("Página inválida.")
    docs=[]
    for row in rows:
        d=Document(**{f.name:(datetime.fromisoformat(row[f.name].replace("Z","+00:00")) if f.name=="issued" else row[f.name]) for f in fields(Document) if f.name!="display_filename"})
        d.validate()
        docs.append(d)
    return Page(number,mid,tuple(docs))

def visual_settings():
    """Only an approved hosted stripe and existing logo emoji may enable the
    visual. No silent fallback to sidebars or a substitute logo."""
    base=os.environ.get("HP_GROUPED_ASSET_BASE","").rstrip("/")
    if not base:
        from discord_auth import Config
        base=Config.load().origin
    logo=os.environ.get("HP_GROUPED_LOGO_EMOJI","")
    p=urlsplit(base)
    if p.scheme!="https" or not re.fullmatch(r"[a-zA-Z0-9.-]+",p.netloc) or p.query or p.fragment or p.path:
        raise ValueError("Endereço das barras visuais não confirmado.")
    if not re.fullmatch(r"<a?:[A-Za-z0-9_]{2,32}:[1-9][0-9]{16,19}>",logo):
        raise ValueError("Logotipo oficial ainda não configurado.")
    return base,logo

def render_payload(reservation,page,*,visual=None):
    from discord_documents import DOCS, DOCUMENT_COLOR, document_color, _plain_text, document_components, message_content, TZ
    rows=reservation["planejado"]
    attachments=attachment_payload(page)
    if reservation["destino"]=="segunda_via":
        row=rows[0]
        title="2ª Via - "+DOCS[row["kind"]][1]
        content=message_content(title,row["details"],datetime.now(TZ))
        return document_components(content,attachments,color=DOCUMENT_COLOR)
    base,logo=visual or visual_settings()
    header=f"{ICONS[reservation['grupo']]} **Documentos Hospitalares**\n**Paciente:** {_plain_text(reservation['nome'])} | {reservation['paciente']}"
    if page.number>1: header+=f"\n-# Continuação {page.number}"
    components=[{"type":10,"content":header}]
    for row,d in zip(rows,page.docs):
        title=DOCS[d.kind][1]
        color=document_color(d.kind,d.second)
        if d.second:title="2ª Via - "+title
        text=f"**{title}**\n**Médico responsável:** {_plain_text(row['details']['doctor'])}\n**Emissão:** {_plain_text(row['details']['issued'])}"
        components.extend([
            {"type":10,"content":text},
            {"type":13,"file":{"url":"attachment://"+d.filename}},
            {"type":12,"items":[{"media":{"url":f"{base}/grouped-bars/{color:06x}.png"},"description":"Identificação visual do documento"}]}
        ])
    components.append({"type":10,"content":f"-# {logo} *Hospital do Sul • SIS-HPSUL*"})
    # A native container restores the familiar proportions without a side
    # accent. The approved color stripes remain under each individual PDF.
    # All decorative media use URLs, not additional attachment slots.
    return {"flags":32768,"components":[{"type":17,"components":components}],"attachments":attachments,"allowed_mentions":{"parse":[]}}

def file_receipt(result):
    """Discord Components V2 may represent files in components rather than the
    top level attachment list. A file URL's CDN id and name must be confirmed."""
    top=result.get("attachments") or []
    if not isinstance(top,list): raise ValueError("Anexos inválidos.")
    out=[]
    def walk(items):
        for c in items:
            if c.get("type")==13:
                f=c.get("file",{})
                p=urlsplit(f.get("url",""))
                m=re.fullmatch(r"/attachments/([0-9]{17,20})/([0-9]{17,20})/([^/]+)",p.path) if p.scheme=="https" and p.netloc in ("cdn.discordapp.com","media.discordapp.net") else None
                name=c.get("name") or (unquote(m.group(3)) if m else None)
                aid=str(f.get("attachment_id") or (m.group(2) if m else ""))
                if not aid and name:
                    matches=[a for a in top if a.get("filename")==name]
                    if len(matches)==1: aid=str(matches[0]["id"])
                if not name and aid:
                    matches=[a for a in top if str(a.get("id"))==aid]
                    if len(matches)==1: name=matches[0]["filename"]
                if not snowflake(aid) or not name or (m and m.group(1)!=result.get("channel_id")):
                    raise ValueError("PDF não confirmado.")
                out.append({"id":aid,"filename":name})
            walk(c.get("components") or [])
    walk(result.get("components") or [])
    if not out: raise ValueError("Componentes de PDF não confirmados.")
    if top and {(str(a.get("id")),a.get("filename")) for a in top}!={(a["id"],a["filename"]) for a in out}:
        raise ValueError("Anexos extras ou divergentes.")
    return {**result,"attachments":out}

def request_for(base,mid,payload,pdf,filename):
    query={"with_components":"true"}
    if not mid: query["wait"]="true"
    url=base+("/messages/"+mid if mid else "")+"?"+urlencode(query)
    boundary="hp_"+secrets.token_hex(18)
    body=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n".encode()
          +json.dumps(payload,ensure_ascii=False).encode()+b"\r\n"
          +f"--{boundary}\r\nContent-Disposition: form-data; name=\"files[0]\"; filename=\"{filename}\"\r\nContent-Type: application/pdf\r\n\r\n".encode()
          +pdf+f"\r\n--{boundary}--\r\n".encode())
    return Request(url,data=body,headers={"Content-Type":"multipart/form-data; boundary="+boundary,"User-Agent":"HP-OASIS-RP/1.0"},method="PATCH" if mid else "POST")

def deliver(reservation,pdf,job,url,settle,*,opener=safe_open,visual=None):
    from discord_documents import MAX_PDF_BYTES
    rid=reservation["reserva_id"]
    dest=reservation["destino"]
    group=reservation["grupo"] if dest=="agrupado" else "segunda_via"
    mid=reservation["mensagem_anterior"]
    # Phase 1: preflight and inspect the old message. No mutation.
    try:
        if reservation["estado"]!="reservado" or CHANNELS[group]!=reservation["canal"]:
            raise ValueError("Reserva divergente.")
        page=decode_page(reservation["planejado"],reservation["numero"] or 1,mid)
        pending=[d for d in page.docs if d.attachment is None]
        if len(pending)!=1 or pending[0].job!=job or hashlib.sha256(pdf).hexdigest()!=pending[0].sha256 or not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:
            raise ValueError("PDF divergente.")
        if any(d.patient!=reservation["paciente"] or d.group!=reservation["grupo"] for d in page.docs):
            raise ValueError("Paciente divergente.")
        base=checked_url(url,group,opener)
        if mid:
            old=decode_page(reservation["anterior"],page.number,mid)
            old_result=file_receipt(decode_response(opener,Request(base+"/messages/"+mid,headers={"User-Agent":"HP-OASIS-RP/1.0"}),10))
            retained={a["id"]:a["filename"] for a in old_result["attachments"]}
            if set(retained)!={d.attachment for d in old.docs}:
                raise ValueError("Anexos anteriores divergentes.")
            old=named_page(old,retained)
            if validate_receipt(old,old_result)!=old:
                raise ValueError("Publicação anterior não confirmada.")
            page=named_page(page,retained)
        else:
            page=named_page(page)
        pending=[d for d in page.docs if d.attachment is None]
        payload=render_payload(reservation,page,visual=visual)
        req=request_for(base,mid,payload,pdf,pending[0].filename)
    except Exception:
        settle(rid,"recusado",None,None)
        return "recusado"
    # Phase 2: exactly one mutation, no retry if delivery may have occurred.
    try:
        raw=decode_response(opener,req)
        if dest=="agrupado":
            roots=raw.get("components") or []
            if len(roots)!=1 or roots[0].get("type")!=17 or roots[0].get("accent_color") is not None:
                raise ValueError("Contêiner visual não confirmado.")
            sent=payload["components"][0]["components"]; received=roots[0].get("components") or []
            if [c["type"] for c in sent]!=[c.get("type") for c in received]:
                raise ValueError("Componentes visuais não confirmados.")
            for a,b in zip(sent,received):
                if a["type"]==10 and a["content"]!=b.get("content"):
                    raise ValueError("Texto não confirmado.")
                if a["type"]==12 and a["items"][0]["media"]["url"]!=b["items"][0]["media"]["url"]:
                    raise ValueError("Barra não confirmada.")
        result=file_receipt(raw)
        if dest=="segunda_via":
            if result.get("channel_id")!=CHANNELS["segunda_via"] or not snowflake(result.get("id")) or len(result["attachments"])!=1 or result["attachments"][0]["filename"]!=pending[0].filename:
                raise ValueError("Recibo de segunda via divergente.")
            att={job:result["attachments"][0]["id"]}
        else:
            verified=validate_receipt(page,result)
            att={d.job:d.attachment for d in verified.docs}
        if settle(rid,"publicado",result["id"],att)=="publicado":return "publicado"
    except HTTPError as exc:
        if exc.code in (400,401,403,404,413,429):
            settle(rid,"recusado",None,None)
            return "recusado"
    except Exception:
        pass
    try: settle(rid,"incerto",None,None)
    except Exception: pass
    return "incerto"

def publish(actor,ticket,pdf,repo,*,opener=safe_open):
    from discord_documents import webhook_url
    if repo is None: raise ValueError("Registro de publicações indisponível.")
    source,ref=source_for(ticket)
    city=ticket["details"]["patient_id"].strip().lstrip("0")
    data={"p_func":actor["discord_id"],"p_fonte":source,"p_referencia":ref,"p_tipo":ticket["key"],
          "p_segunda":ticket["second"],"p_operacao":ticket["emission"],"p_paciente":city,
          "p_dados":ticket["details"],"p_sha":hashlib.sha256(pdf).hexdigest(),"p_arquivo":base64.b64encode(pdf).decode("ascii")}
    receipt=repo._request("rpc/hp_paciente_agrupado_registrar_v1",payload=data)
    if not isinstance(receipt,dict) or receipt.get("sha256")!=data["p_sha"]:
        raise ValueError("PDF já registrado; confira a emissão com a Direção.")
    job=str(UUID(receipt["id"]))
    return process(actor,job,ticket["key"],ticket["second"],pdf,repo,opener=opener)

def resume(actor,job,repo,*,opener=safe_open):
    job=str(UUID(job))
    row=repo._request("rpc/hp_paciente_agrupado_retomar_v1",payload={"p_func":actor["discord_id"],"p_envio":job})
    if not isinstance(row,dict) or row.get("id")!=job: raise ValueError("Registro divergente.")
    pdf=base64.b64decode(row["arquivo"])
    if hashlib.sha256(pdf).hexdigest()!=row["sha256"]: raise ValueError("PDF preservado divergente.")
    return process(actor,job,row["tipo"],row["segunda_via"],pdf,repo,opener=opener)

def process(actor,job,key,second,pdf,repo,*,opener=safe_open):
    from discord_documents import webhook_url
    def settle(rid,state,mid,files):
        return repo._request("rpc/hp_paciente_agrupado_receber_v1",payload={"p_func":actor["discord_id"],"p_reserva":rid,"p_estado":state,"p_mensagem":mid,"p_anexos":files})
    for dest in (["segunda_via","agrupado"] if second else ["agrupado"]):
        try:
            group="segunda_via" if dest=="segunda_via" else GROUPS[key]
            url=webhook_url(GROUP_WEBHOOK[group])
            # Visual preflight occurs before reserve; no post if not approved/configured.
            visual=visual_settings() if dest=="agrupado" else None
            r=repo._request("rpc/hp_paciente_agrupado_reservar_v1",payload={"p_func":actor["discord_id"],"p_envio":job,"p_destino":dest})
            state=r["estado"]
            if state=="reservado":
                state=deliver(r,pdf,job,url,settle,opener=opener,visual=visual)
            if state=="recusado":
                return {"ok":False,"retryable":True,"message":"Envio recusado. PDF preservado; confira a configuração."}
            if state not in ("publicado","ja_disponivel"):
                return {"ok":False,"uncertain":True,"message":"Publicação aguardando conferência da Direção. Não reenvie."}
        except Exception:
            return {"ok":False,"uncertain":True,"message":"Publicação não confirmada. Confira com a Direção."}
    return {"ok":True,"message":"PDF disponível no Discord."}
