"""First-entry institutional RP regulation acceptance and medical ID delivery."""
from datetime import date,datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from html import escape
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit,urlunsplit,unquote
from uuid import uuid4,UUID
import base64,hashlib,json,re
import fitz
from rh_identity import synchronize
from supabase_repository import SupabaseRepository,RepositoryError
from rh_cmo_documents import FONTS,font_file,render_identification
from discord_documents import webhook_url
from training_documents import place_text

VERSION=1
HASH="851663e21f7d1607c66fd0c923c38e95dddee6a753f6810bf44ee7991d7c1677"
REGULATION=Path(__file__).resolve().parent/"assets/pdf/cmo/regulamento-v1.txt"
EXCLUSIVE={
 "276886226378686464":("Diretor",{"diretor"}),
 "1004495605269282926":("Diretora",{"diretora"}),
 "387730677656846364":("WindSong",{"instrutor_aeromedico","instrutor_socorrista","medico_especialista","psicologo","obstetra","pediatra","cirurgiao","anestesista","medico_administrativo","coordenador_medico"}),
 "1102231796919316511":("Oooh Baby",{"instrutor_aeromedico","instrutor_socorrista","medico_especialista","psicologo","obstetra","pediatra","cirurgiao","anestesista","medico_administrativo","coordenador_medico"}),
}
for _uid, _font in (("791253232269262888","Mrs Saint Delafield"),("1250863760394948659","Allison")):
    EXCLUSIVE[_uid]=(_font,EXCLUSIVE["387730677656846364"][1])

def regulation():
    b=REGULATION.read_bytes()
    if hashlib.sha256(b).hexdigest()!=HASH:raise RepositoryError("Regulamento oficial indisponível.")
    return b.decode("utf-8")

def rpc(repo,uid,action,**kwargs):
    data=repo._request("rpc/hp_rh_cmo_v1",payload={"p_func":uid,"p_acao":action,**kwargs})
    if data is not None and (not isinstance(data,dict) or data.get("funcionario_discord_id")!=uid or data.get("regulamento_hash")!=HASH or data.get("regulamento_versao")!=VERSION or not data.get("assinado_em")):
        raise RepositoryError("Identificação funcional divergente.")
    return data

def signed(actor,repo=None):
    return rpc(repo or SupabaseRepository(),actor["discord_id"],"consultar")

def require_signed(actor,repo=None):
    if not signed(actor,repo):raise PermissionError("Assine o regulamento oficial para acessar o SIS-HPSUL.")

def choices(person):
    uid=person["discord_id"];role=person["cargo_codigo"]
    exclusive=EXCLUSIVE.get(uid)
    if exclusive and role in exclusive[1]:return [exclusive[0]]
    if role in ("diretor","diretora"):raise PermissionError("Identidade da Direção inválida.")
    return list(FONTS)

def registration(person):
    city=str(person.get("id_cidade") or "")
    if person.get("situacao") not in ("ativo","ausente") or not person.get("data_admissao") or not city.isdigit() or not 1<=int(city)<=99999:
        raise PermissionError("Confira seu cadastro e sua data de admissão com o RH.")
    if date.fromisoformat(person["data_admissao"])>datetime.now(ZoneInfo("America/Sao_Paulo")).date():raise PermissionError("Data de admissão inválida.")
    return "CMO - OASIS"+str(int(city)).zfill(5)

def preview(name,font):
    path=font_file(font)
    if not path.is_file():raise RepositoryError("Fonte oficial de assinatura indisponível.")
    ft=fitz.Font(fontfile=str(path))
    if any(not ft.has_glyph(ord(c)) for c in name if not c.isspace()):raise ValueError("Nome incompatível com a fonte.")
    with fitz.open() as d:
        p=d.new_page(width=340,height=75);p.insert_font(fontname="preview",fontfile=str(path))
        size=min(36,310/max(ft.text_length(name,fontsize=1),.01))
        p.insert_text((170-ft.text_length(name,fontsize=size)/2,45),name,fontsize=size,fontname="preview",color=(0,0,0))
        return "data:image/png;base64,"+base64.b64encode(p.get_pixmap(alpha=False).tobytes("png")).decode()

def preview_person(actor,repo):
    if actor.get("rh_direction") is not True:raise PermissionError("Homologação exclusiva da Direção.")
    rows=repo._request("rh_funcionarios",{"discord_id":"eq."+actor["discord_id"],"select":"discord_id,nome,id_cidade,data_admissao,cargo_codigo,situacao","limit":1})
    if not isinstance(rows,list) or len(rows)!=1 or rows[0].get("cargo_codigo") not in ("diretor","diretora"):
        raise PermissionError("Cadastro da Direção não localizado.")
    return rows[0]

def gate(actor,repo=None,preview_mode=False):
    repo=repo or SupabaseRepository()
    person=preview_person(actor,repo) if preview_mode else synchronize(actor,repo)
    code=registration(person)
    opts=choices(person);previews=[preview(person["nome"],f) for f in opts]
    name=escape(person["nome"]);day=date.fromisoformat(person["data_admissao"]).strftime("%d/%m/%Y")
    notice='<p><strong>Homologação:</strong> a assinatura e a imagem são demonstrativas. Nada será registrado nem publicado.</p><p><a href="/painel?homologacao=1" style="color:#8bd1ff">Entrar no painel de homologação</a></p>' if preview_mode else ""
    # Embedded strings can never close script tags: options are static and previews are base64.
    options="".join('<option value="'+escape(v,quote=True)+'">'+escape(v)+'</option>' for v in opts)
    imgs=json.dumps(dict(zip(opts,previews)),ensure_ascii=True).replace("<","\\u003c")
    return f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SIS-HPSUL — Regulamento Oficial</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#071b30;color:#edf5ff;font:15px system-ui,sans-serif}}main{{max-width:740px;margin:18px auto;padding:20px;border:1px solid #34536e;border-radius:16px;background:#102b45}}header{{display:flex;align-items:center;gap:14px}}img.logo{{width:92px;max-width:25%}}h1{{font-size:21px;margin:0}}p{{line-height:1.45}}.rules{{max-height:35vh;overflow:auto;padding:16px;border-radius:10px;background:#0a2035;white-space:pre-wrap;line-height:1.55}}label{{display:block;margin:12px 0}}select,button{{width:100%;padding:12px;border:0;border-radius:8px;font:inherit}}button{{background:#42b2f2;color:#071b30;font-weight:700}}button:disabled{{opacity:.45}}#signature{{display:block;max-width:100%;height:74px;object-fit:contain;background:white;border-radius:8px;margin:10px 0}}@media(max-width:600px){{main{{margin:8px;padding:12px}}h1{{font-size:18px}}}}
    </style><main><header><img class="logo" src="/logo.png" alt="Hospital do Sul"><div><h1>REGULAMENTO OFICIAL</h1><small>OASIS Roleplay · SIS-HPSUL</small></div></header><p><strong>{name}</strong><br>Registro: {escape(code)}<br>Admissão: {day}</p>{notice}<div class="rules" tabindex="0">{escape(regulation())}</div><form id="sign"><h2 style="font-size:18px">Assine o contrato</h2><label>Fonte da assinatura<select id="font" required><option value="">Selecione</option>{options}</select></label><img hidden id="signature" alt="Prévia da assinatura"><label><input type="checkbox" id="accepted" required> Li e aceito o regulamento oficial do Hospital do Sul.</label><button id="submit" disabled>Confirmar assinatura</button><p role="status" id="status"></p></form></main><script>
    const previews={imgs};const font=document.getElementById("font"),accepted=document.getElementById("accepted"),button=document.getElementById("submit"),signature=document.getElementById("signature"),status=document.getElementById("status");function refresh(){{signature.hidden=!font.value;signature.style.display=font.value?"block":"none";if(font.value)signature.src=previews[font.value];button.disabled=!font.value||!accepted.checked;}}font.addEventListener("change",refresh);accepted.addEventListener("change",refresh);if(font.options.length===2)font.selectedIndex=1;refresh();document.getElementById("sign").addEventListener("submit",async e=>{{e.preventDefault();if(button.disabled)return;button.disabled=true;status.textContent="Registrando assinatura…";try{{const r=await fetch("/api/rh/cmo",{{method:"POST",headers:{{"Content-Type":"application/json"}},body:JSON.stringify({{action:"sign",font:font.value,accepted:accepted.checked,version:1,hash:"{HASH}"}})}});const d=await r.json();if(!r.ok||!d.ok)throw Error(d.message||"Não foi possível assinar.");if(d.preview){{const image=document.createElement("img");image.src=d.preview;image.alt="Prévia da identificação funcional";image.style.cssText="width:100%;height:auto;margin-top:12px";status.replaceChildren(document.createTextNode("Prévia gerada. Nenhuma assinatura registrada."),image);button.disabled=false;return;}}sessionStorage.setItem("hpSessionStarted","1");location.replace("/painel");}}catch(e){{status.textContent=e.message;refresh();}}}});
    </script></html>"""

def identification_acknowledged(result, filename):
    """Accept a Discord image embed even when the API omits top-level attachments."""
    if not isinstance(result,dict):return False
    mid=str(result.get("id",""))
    if not re.fullmatch(r"[0-9]{17,20}",mid):return False
    if any(isinstance(a,dict) and a.get("filename")==filename for a in (result.get("attachments") or [])):
        return True
    for embed in result.get("embeds") or []:
        if not isinstance(embed,dict) or embed.get("title")!="🪪 Identificação Funcional":continue
        img=embed.get("image") or {}
        if not isinstance(img,dict):continue
        for key in ("url","proxy_url"):
            value=img.get(key)
            if not isinstance(value,str):continue
            try:parsed=urlsplit(value)
            except ValueError:continue
            if (parsed.scheme=="https" and parsed.netloc in ("cdn.discordapp.com","media.discordapp.net")
                and re.fullmatch(r"/attachments/[0-9]{17,20}/[0-9]{17,20}/"+re.escape(filename),unquote(parsed.path))):
                return True
    return False

def publish(png,url=None,opener=urlopen,registration=None,cycle_id=None):
    url=url or webhook_url("IDENTIFICACAO_MEDICA")
    endpoint=urlsplit(url)
    # Waiting for Discord's message object is mandatory; never fire and forget.
    url=urlunsplit((endpoint.scheme,endpoint.netloc,endpoint.path,"wait=true",""))
    # The name is an internal correlation key; the displayed title and card
    # image remain exactly the same. Legacy messages are not modified.
    if registration is not None and not re.fullmatch(r"CMO - OASIS[0-9]{5}",str(registration)):
        raise ValueError("Registro CMO inválido.")
    filename="identificacao-cmo.png" if registration is None else "identificacao-cmo-"+registration.split()[-1].lower()+".png"
    if cycle_id is not None:
        if registration is None:raise ValueError("Registro CMO inválido.")
        try:cycle_id=str(UUID(str(cycle_id)))
        except (ValueError,TypeError,AttributeError):raise ValueError("Ciclo CMO inválido.") from None
        filename=filename[:-4]+"-"+cycle_id+".png"
    payload={"username":"Hospital do Sul – Identificação Médica / CMO","embeds":[{"title":"🪪 Identificação Funcional","color":0x3983C9,"image":{"url":"attachment://"+filename}}],"allowed_mentions":{"parse":[]},"attachments":[{"id":0,"filename":filename}]}
    boundary="hp_"+uuid4().hex
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n'.encode()+json.dumps(payload,ensure_ascii=False).encode()+f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; filename="{filename}"\r\nContent-Type: image/png\r\n\r\n'.encode()+png+f'\r\n--{boundary}--\r\n'.encode())
    req=Request(url,data=body,headers={"Content-Type":"multipart/form-data; boundary="+boundary,"User-Agent":"HP-OASIS-RP/1.0"},method="POST")
    with opener(req,timeout=8) as response:result=json.loads(response.read())
    mid=str(result.get("id","")) if isinstance(result,dict) else ""
    if identification_acknowledged(result,filename):return mid
    if not re.fullmatch(r"[0-9]{17,20}",mid):raise ValueError("Publicação não confirmada.")
    # POST returned a message ID, but not sufficient evidence of the image.
    # Read precisely that message, never send a second POST.
    read_url=urlunsplit((endpoint.scheme,endpoint.netloc,endpoint.path.rstrip("/")+"/messages/"+mid,"",""))
    try:
        with opener(Request(read_url,method="GET",headers={"User-Agent":"HP-OASIS-RP/1.0"}),timeout=8) as response:
            confirmed=json.loads(response.read())
        if str(confirmed.get("id",""))==mid and identification_acknowledged(confirmed,filename):return mid
    except Exception:
        # The POST might already have succeeded. Never classify GET failures
        # as a definitive upload refusal or retry automatically.
        pass
    raise ValueError("Publicação não confirmada.")

def delivery(repo,actor,row,publisher=publish):
    if row.get("publicado_em") or row.get("entrega_incerta"):return row
    uid=actor["discord_id"]
    try:
        _,png=render_identification(row)
        url=webhook_url("IDENTIFICACAO_MEDICA") if publisher is publish else None
    except Exception:return row
    token=str(uuid4())
    claimed=rpc(repo,uid,"claim",p_token=token)
    if not claimed or claimed.get("entrega_token")!=token:return claimed or row
    if any(claimed.get(k)!=row.get(k) for k in ("nome","id_cidade","registro","fonte","data_admissao")):
        raise RepositoryError("Identificação divergente.")
    mid=None;uncertain=False
    try:
        mid=publisher(png,url=url,registration=row["registro"]) if publisher is publish else publisher(png)
        if not re.fullmatch(r"[0-9]{17,20}",str(mid or "")):mid=None;uncertain=True
    except HTTPError as e:uncertain=not 400<=e.code<500
    except Exception:uncertain=True
    return rpc(repo,uid,"entrega",p_token=token,p_msg=mid,p_incerto=uncertain)

def action(payload,actor,repo=None,preview_mode=False):
    if set(payload)!={"action","font","accepted","version","hash"} or payload.get("action")!="sign" or payload.get("accepted") is not True or payload.get("version")!=VERSION or payload.get("hash")!=HASH:
        raise ValueError("Confirme a leitura do regulamento oficial.")
    repo=repo or SupabaseRepository();person=preview_person(actor,repo) if preview_mode else synchronize(actor,repo);code=registration(person)
    font=payload["font"]
    if font not in choices(person):raise PermissionError("Fonte não autorizada.")
    # Validate card before accepting a permanent signature.
    _,png=render_identification({"nome":person["nome"],"id_cidade":person["id_cidade"],"data_admissao":person["data_admissao"],"registro":code,"fonte":font})
    if preview_mode:return {"ok":True,"publicado":False,"preview":"data:image/png;base64,"+base64.b64encode(png).decode("ascii")}
    row=rpc(repo,actor["discord_id"],"assinar",p_fonte=font,p_versao=VERSION,p_hash=HASH,p_texto=regulation())
    if not row:raise RepositoryError("Assinatura não confirmada.")
    try:row=delivery(repo,actor,row)
    except RepositoryError:pass
    return {"ok":True,"publicado":bool(row and row.get("publicado_em"))}


def cycle_rpc(repo,uid,action,**kwargs):
    data=repo._request("rpc/hp_rh_cmo_ciclo_v2",payload={"p_func":uid,"p_acao":action,**kwargs})
    allowed={"sem_contrato","original","aguardando_readmissao","bloqueado","readmissao","remocao_pendente","removido","sem_mensagem"}
    if not isinstance(data,dict) or data.get("estado") not in allowed:
        raise RepositoryError("Ciclo da identificação funcional não confirmado.")
    if data["estado"]=="readmissao":
        card=data.get("card")
        if not isinstance(card,dict) or card.get("funcionario_discord_id")!=uid:
            raise RepositoryError("Readmissão divergente.")
        try:UUID(str(card["admissao_id"]))
        except (ValueError,TypeError,KeyError):raise RepositoryError("Readmissão divergente.") from None
    return data

def remove_cycle_message(repo,uid,exoneracao,opener=urlopen):
    """Delete only confirmed past messages; receipt is separate from the original contract."""
    for _ in range(5):
        state=cycle_rpc(repo,uid,"remover_consultar",p_exoneracao=exoneracao)
        if state["estado"]=="sem_mensagem":return "Identificação funcional removida do Discord ou não publicada. Contrato preservado."
        if state["estado"]!="remocao_pendente":return "Nenhuma identificação removida: situação funcional não confirmada."
        mid=state.get("mensagem")
        if not isinstance(mid,str) or not re.fullmatch(r"[0-9]{17,20}",mid):
            return "Identificação com entrega não confirmada; confira o Discord antes de emitir novamente."
        try:
            url=webhook_url("IDENTIFICACAO_MEDICA").split("?",1)[0].rstrip("/")+"/messages/"+mid
            req=Request(url,method="DELETE",headers={"User-Agent":"HP-OASIS-RP/1.0"})
            with opener(req,timeout=8) as response:
                if response.status!=204:return "Remoção da identificação não confirmada. Tente novamente."
        except HTTPError as e:
            try:missing=e.code==404 and json.loads(e.read(4096)).get("code")==10008
            except Exception:missing=False
            if not missing:return "Remoção da identificação não confirmada. Tente novamente."
        except Exception:return "Remoção da identificação não confirmada. Tente novamente."
        recorded=cycle_rpc(repo,uid,"remover_confirmar",p_exoneracao=exoneracao,p_msg=mid)
        if recorded["estado"] not in ("removido","sem_mensagem"):
            return "Remoção da identificação ainda não registrada. Tente novamente."
    return "Confira a situação das identificações anteriores."

def deliver_readmission(repo,actor,card,publisher=publish):
    if card.get("publicado_em") or card.get("entrega_incerta"):return card
    uid=actor["discord_id"]
    try:
        _,png=render_identification(card)
        url=webhook_url("IDENTIFICACAO_MEDICA") if publisher is publish else None
    except Exception:return card
    token=str(uuid4());aid=card["admissao_id"]
    state=cycle_rpc(repo,uid,"claim",p_admissao=aid,p_token=token)
    claimed=state.get("card",{})
    if state["estado"]!="readmissao" or claimed.get("entrega_token")!=token:return claimed or card
    if any(claimed.get(k)!=card.get(k) for k in ("admissao_id","nome","id_cidade","registro","fonte","data_admissao")):
        raise RepositoryError("Identificação de readmissão divergente.")
    mid=None;uncertain=False
    try:
        mid=publisher(png,url=url,registration=card["registro"],cycle_id=aid) if publisher is publish else publisher(png)
        if not re.fullmatch(r"[0-9]{17,20}",str(mid or "")):mid=None;uncertain=True
    except HTTPError as e:uncertain=not 400<=e.code<500
    except Exception:uncertain=True
    state=cycle_rpc(repo,uid,"entrega",p_admissao=aid,p_token=token,p_msg=mid,p_incerto=uncertain)
    return state.get("card",card)

def ensure_card(repo,actor,original):
    """Called only on an authenticated production panel entry; no new signature."""
    uid=actor["discord_id"]
    state=cycle_rpc(repo,uid,"status")
    if state["estado"]=="original":return delivery(repo,actor,original)
    if state["estado"]=="remocao_pendente":
        if not state.get("mensagem"):return original
        ex=state.get("exoneracao_id")
        try:ex=str(UUID(str(ex)))
        except (ValueError,TypeError,AttributeError):raise RepositoryError("Exoneração divergente.") from None
        remove_cycle_message(repo,uid,ex)
        state=cycle_rpc(repo,uid,"status")
    if state["estado"]=="readmissao":
        card=state["card"]
        if card.get("fonte")!=original.get("fonte"):raise RepositoryError("Assinatura de readmissão divergente.")
        return deliver_readmission(repo,actor,card)
    return original

def removal_status(repo,mid,history=False):
    state=repo._request("rpc/hp_rh_cmo_remocao_estado_v1",payload={"p_id":mid,"p_historico":history})
    if state not in ("pendente","removido","nao_publicado","indisponivel"):
        raise RepositoryError("Estado de remoção da identificação não confirmado.")
    return state

def remove_exonerated_card(repo, movement, opener=urlopen):
    if movement.get("tipo")!="exoneracao" or movement.get("situacao_discord")!="conferido" or movement.get("retificada"):
        return ""
    uid=movement["funcionario_discord_id"]
    people=repo._request("rh_funcionarios",{"discord_id":"eq."+uid,"select":"discord_id,situacao","limit":2})
    if not isinstance(people,list) or len(people)!=1 or people[0].get("discord_id")!=uid or people[0].get("situacao")!="exonerado":
        return "Identificação funcional preservada: exoneração não confirmada no cadastro."
    try:ex=str(UUID(str(movement["id"])))
    except (ValueError,TypeError,KeyError):raise RepositoryError("Exoneração divergente.") from None
    before=removal_status(repo,ex)
    if before=="removido":return "Documento de Informação Médica já removido. Contrato preservado."
    if before=="nao_publicado":return "Identificação não publicada. Contrato preservado."
    if before=="indisponivel":return "Exoneração antiga ou indisponível."
    message=remove_cycle_message(repo,uid,ex,opener)
    after=removal_status(repo,ex)
    if after=="removido":return "Documento de Informação Médica REMOVIDO. Contrato preservado."
    if after=="nao_publicado":return "Identificação não publicada. Contrato preservado."
    return message
