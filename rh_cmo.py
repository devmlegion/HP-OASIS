"""First-entry institutional RP regulation acceptance and medical ID delivery."""
from datetime import date,datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from html import escape
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from uuid import uuid4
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

def publish(png,url=None,opener=urlopen):
    url=url or webhook_url("IDENTIFICACAO_MEDICA")
    filename="identificacao-cmo.png"
    payload={"username":"Hospital do Sul – Identificação Médica / CMO","embeds":[{"title":"🪪 Identificação Funcional","color":0x3983C9,"image":{"url":"attachment://"+filename}}],"allowed_mentions":{"parse":[]},"attachments":[{"id":0,"filename":filename}]}
    boundary="hp_"+uuid4().hex
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n'.encode()+json.dumps(payload,ensure_ascii=False).encode()+f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; filename="{filename}"\r\nContent-Type: image/png\r\n\r\n'.encode()+png+f'\r\n--{boundary}--\r\n'.encode())
    req=Request(url,data=body,headers={"Content-Type":"multipart/form-data; boundary="+boundary,"User-Agent":"HP-OASIS-RP/1.0"},method="POST")
    with opener(req,timeout=8) as response:result=json.loads(response.read())
    mid=str(result.get("id",""))
    if not re.fullmatch(r"[0-9]{17,20}",mid) or not any(a.get("filename")==filename for a in result.get("attachments",[])):
        raise ValueError("Publicação não confirmada.")
    return mid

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
        mid=publisher(png,url=url) if publisher is publish else publisher(png)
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
