"""Temporary, restricted inspection of existing webhook publications.
No bot, no webhook secret exposure, no delete path. Off until explicitly enabled.
"""
import hashlib
import os
import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlsplit, unquote
from urllib.request import Request
from rh_patient_grouped import CHANNELS, GROUPS, snowflake
from rh_patient_grouped_delivery import GUILD, GROUP_WEBHOOK, checked_url, decode_response, safe_open

MIGRATION_MESSAGES = {'1583869534325186760': ('psicologia', '1582358683617071184'), '1584559091886460928': ('psicologia', '1582358683617071184'), '1585082976230838363': ('psicologia', '1582358683617071184'), '1585083651094347929': ('psicologia', '1582358683617071184'), '1585104765178609836': ('psicologia', '1582358683617071184'), '1585798229486997625': ('psicologia', '1582358683617071184'), '1586544406998028338': ('psicologia', '1582358683617071184'), '1587222939210752070': ('psicologia', '1582358683617071184'), '1587233716302905508': ('psicologia', '1582358683617071184'), '1587268536185655297': ('psicologia', '1582358683617071184'), '1582514309383192676': ('pediatria', '1582373337961599118'), '1586138573227434059': ('pediatria', '1582373337961599118'), '1587607295561441343': ('pediatria', '1582373337961599118'), '1587820150055374962': ('pediatria', '1582373337961599118')}
MIGRATION_ENABLED = False

def normalized(value):
    return " ".join(unicodedata.normalize("NFKC",value).casefold().replace("–","-").replace("—","-").split())

def plain(value):
    return re.sub(r"\\([\\`*_~|<>\[\]()])",r"\1",value.replace("**","")).strip()

def parse_message(message, group, mid, *, second=False):
    from discord_documents import DOCS
    if message.get("id")!=mid or message.get("channel_id")!=CHANNELS[group]:
        raise ValueError("Mensagem ou canal divergente.")
    lines=[]
    def append(value):
        if isinstance(value,str): lines.extend(plain(x) for x in value.splitlines())
    append(message.get("content"))
    files=list(message.get("attachments") or [])
    def walk(items):
        for c in items:
            if c.get("type")==10:append(c.get("content"))
            elif c.get("type")==13:
                f=c.get("file") or {}
                url=f.get("url","")
                p=urlsplit(url)
                m=re.fullmatch(r"/attachments/([0-9]{17,20})/([0-9]{17,20})/([^/]+)",p.path)
                if not m: raise ValueError("Arquivo sem identificacao.")
                aid=str(f.get("attachment_id") or m.group(2))
                if not any(str(x.get("id"))==aid for x in files):
                    files.append({"id":aid,"filename":c.get("name") or unquote(m.group(3)),"url":url})
            walk(c.get("components") or [])
    walk(message.get("components") or [])
    for e in message.get("embeds") or []:
        append(e.get("title"));append(e.get("description"))
        for f in e.get("fields") or []: append(str(f.get("name",""))+": "+str(f.get("value","")))
    titles={normalized(DOCS[k][1]):k for k in GROUPS if GROUPS[k]==group or (second and k in ("adoption","apprentice","birth","vaccination"))}
    matches={k for title,k in titles.items() if any(title in normalized(line) for line in lines)}
    if len(matches)!=1 or bool(any("2a via" in normalized(line) for line in lines))!=second:
        raise ValueError("Tipo de documento exige conferencia.")
    kind=matches.pop()
    def field(labels):
        vals=set()
        for line in lines:
            key,sep,val=line.partition(":")
            if sep and normalized(key) in labels and val.strip(): vals.add(val.strip())
        if len(vals)!=1:raise ValueError("Dados historicos exigem conferencia.")
        return vals.pop()
    patient=field({"paciente","nome do paciente"})
    city=field({"id","id do paciente"}).lstrip("0")
    doctor=field({"médico responsável","medico responsável","medico responsavel","médico","medico"})
    if not re.fullmatch(r"[1-9][0-9]{0,29}",city) or len(patient)>150 or len(doctor)>150:
        raise ValueError("Identidade historica invalida.")
    pdfs=[f for f in files if str(f.get("filename","")).lower().endswith(".pdf")]
    if len(files)!=1 or len(pdfs)!=1: raise ValueError("Quantidade de anexos exige conferencia.")
    file=pdfs[0];p=urlsplit(file.get("url",""))
    m=re.fullmatch(r"/attachments/([0-9]{17,20})/([0-9]{17,20})/([^/]+)",p.path)
    if p.scheme!="https" or p.netloc not in ("cdn.discordapp.com","media.discordapp.net") or p.fragment or not m or m.group(1)!=CHANNELS[group] or str(file.get("id"))!=m.group(2) or unquote(m.group(3))!=file["filename"]:
        raise ValueError("Destino de arquivo invalido.")
    return {"patient":patient,"patient_id":city,"doctor":doctor,"kind":kind,"file":file["filename"],"attachment_url":file["url"]}

def inspect_message(mid, *, opener=safe_open, url_for=None):
    from discord_documents import webhook_url, MAX_PDF_BYTES
    second=mid in EXTERNAL
    if mid not in MIGRATION_MESSAGES and not second:raise PermissionError("Mensagem fora do inventario autorizado.")
    group,channel=("segunda_via",CHANNELS["segunda_via"]) if second else MIGRATION_MESSAGES[mid]
    if channel!=CHANNELS[group]:raise ValueError("Canal divergente.")
    url=(url_for or webhook_url)(GROUP_WEBHOOK[group])
    base=checked_url(url,group,opener)
    data=decode_response(opener,Request(base+"/messages/"+mid,headers={"User-Agent":"HP-OASIS-RP/1.0"}),10)
    details=parse_message(data,group,mid,second=second)
    attachment=details.pop("attachment_url")
    with opener(Request(attachment,headers={"User-Agent":"HP-OASIS-RP/1.0"}),timeout=12) as response:pdf=response.read(MAX_PDF_BYTES+1)
    if not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:
        raise ValueError("PDF original nao confirmado.")
    published=datetime.fromtimestamp(((int(mid)>>22)+1420070400000)/1000,timezone.utc).isoformat()
    return {**details,"group":group,"message_id":mid,"published":published,"sha256":hashlib.sha256(pdf).hexdigest(),"size":len(pdf),"second":second},pdf

# Mapeamento candidato por data, ainda nao confirmado pelo Discord. Cada
# mensagem so pode ser vinculada apos conferir todos os campos publicos.
CANDIDATES = {
    '1583869534325186760': ('documento', '6bda6378-54c0-40ab-8208-0d683f2b7cee', '7facca4276c8badcde4f91bd724c9ad8b8e605c18df5aa1c726374a3f25e1a61'),
    '1584559091886460928': ('documento', 'ebb9f837-3f77-44f4-ac44-50d6fbc83616', '22df17308781279f672139d51a9726181f16428a99ce8d6cde36babfbb67aacf'),
    '1585082976230838363': ('documento', '1ff9ef2e-fc7f-4c97-8c09-005f5a8bfe01', '050e358e8c2660cbc5df7725ee72bb0ba98f00d06060328ccc1c538fe32d8f35'),
    '1585083651094347929': ('documento', 'c8bcd410-0fdf-4459-a836-904e918d9643', 'ae69442cc9dba0629ec8d0d7cef4775968a59695da9dc02aa3debcc223d6d435'),
    '1585104765178609836': ('documento', '99ba4d7d-c87a-47ce-9be7-7fd4c4fa1698', 'fea37ff13243f5681b994a05afde779bf5298a51eb7fb5e04fb56a1d16bdb4b1'),
    '1585798229486997625': ('documento', '2973c050-151a-432b-8e77-f343246afaa9', '1e0c556200eca5f8d382803ade5da075c614ebddd778c2e5d35cfba5c25d6097'),
    '1586544406998028338': ('atendimento', '989bcc8c-4f29-4c8b-8544-87b3786d7dcc', '6ebcf6af85d50020bfe755755870c61e2548fe03c0bfe07e06ffb9d058dd8a48'),
    '1587222939210752070': ('documento', '3c560e73-caa1-411b-9558-2a6d6509c3df', 'af8d0a49927f88ce623689ba2a3d4527fd70f68e0fb4cf2341b845852d79e4c4'),
    '1587233716302905508': ('atendimento', 'f7301bd2-008a-4b4d-9784-2e2371a66785', '3f6748811143f41495d92a99507bc551ddd409f04d3880681119642568dcf68d'),
    '1587268536185655297': ('documento', '5de30c81-0da8-4cb3-be64-8d10a7699be6', 'ea61fa98590613adb00282e1afd4653a86700d6b8b2bed78a3ac6f9a51c4d23e'),
    '1586138573227434059': ('documento', '38393b9e-b6f3-49cd-af5d-f5bd6377d9c2', 'e98d4228cf049d351354d2c4f583c540d43b3ab8f2eb97d4a7bbe5b5a4e3d533'),
    '1587607295561441343': ('documento', '2b8dbf5f-6f2f-4af9-a5d4-a3c0ad73c8fb', '9992bd72ae35270292a2fa08beb7a1360bdd8ca6aa5c7354b2d276808cdadad3'),
    '1587820150055374962': ('documento', '9a5ef863-aa7f-40da-9a62-628b39b01b11', 'f25c786d2256a03a4fe7a5ff0970923950af50224d3f8147a58d3a8fb17b39aa'),
}
# Explicit original external second copies. Hashes verified from user-provided
# original PDFs; no personal Discord member IDs and no tokens are stored.
EXTERNAL = {
    '1587828684683878400': ('4c89330c-5635-4e54-8ae1-94463d8c4b23', 'd29b23582b42e3041de5a8e6dbb8a1bf1931136d2278237179470ac50686938c', '7aaf96045f51a29e32d87d4f40d2653faa02467a92836d1a1e366d035de223a2'),
    '1588026883222671543': ('3c508b9a-3172-41ab-8a1c-ddf61328b389', 'c315aa0a6eb77d68fcc921fda92c7e0b714243e2323370fe57ec24b9fde45f8f', '545faad24012627d9f8f4a91ae8b3fa90a26707a6dc7e73001d8b8668571f984'),
}

def identity_digest(*fields):
    return hashlib.sha256("\x00".join(normalized(x) for x in fields).encode()).hexdigest()

HELOISA_LEGACY="1582514309383192676"
HELOISA_LEGACY_SHA="b8ca585cb26032da611259c548e6ab28891d1b248558e073ba55ce032a500324"

def match_candidate(details):
    mid=details["message_id"]
    if mid==HELOISA_LEGACY:
        if (details.get("kind")!="vaccination" or details.get("patient_id")!="2785"
            or normalized(details.get("patient",""))!="heloisa russo"
            or normalized(details.get("doctor",""))!="yasmin legion"
            or details.get("sha256")!=HELOISA_LEGACY_SHA
            or details.get("size")!=2242778 or details.get("second") is not False):
            raise ValueError("Carteira historica da Heloisa divergente do PDF conferido.")
        return ("legado",mid)
    if mid in EXTERNAL:
        doc,identity,expected_hash=EXTERNAL[mid]
        if identity_digest(details["kind"],details["patient_id"],details["patient"])!=identity or details["sha256"]!=expected_hash:
            raise ValueError("Segunda via externa divergente.")
        return ("documento",doc)
    if mid not in CANDIDATES:return None
    source,ref,identity=CANDIDATES[mid]
    if identity_digest(details["kind"],details["patient_id"],details["patient"],details["doctor"])!=identity:
        raise ValueError("Identidade da mensagem diverge do inventario.")
    return source,ref

# One-time repair of the first real grouped publication. It cannot create a
# message, change the external second-copy receipt or accept caller IDs.
DYLLAN_JOB="46440778-f22a-4134-b7d8-c727f6a19428"
DYLLAN_MESSAGE="1588368383923986643"

def repair_dyllan(actor,repo,*,opener=safe_open):
    import base64
    from discord_documents import webhook_url
    from rh_patient_grouped_delivery import deliver,visual_settings
    visual=visual_settings()
    url=webhook_url("OBSTETRICIA")
    def rpc(action,operation=None,attachment=None):
        return repo._request("rpc/hp_paciente_ajuste_dyllan_v1",payload={
          "p_func":actor["discord_id"],"p_acao":action,"p_operacao":operation,"p_anexo":attachment})
    r=rpc("reservar")
    if r.get("estado")=="publicado":
        return {"ok":True,"message":"Publicação do Dyllan já atualizada. Nenhuma nova mensagem."}
    if r.get("estado")!="reservado":
        return {"ok":False,"message":"Ajuste aguardando conferência. Não tente novamente."}
    rid=r["reserva_id"]
    try:
        if (r["mensagem_anterior"]!=DYLLAN_MESSAGE or r["paciente"]!="2323"
            or r["grupo"]!="obstetricia" or len(r["planejado"])!=1
            or r["planejado"][0]["job"]!=DYLLAN_JOB
            or r["planejado"][0]["kind"]!="birth"
            or r["planejado"][0]["second"] is not True):
            raise ValueError("Reserva divergente.")
        pdf=base64.b64decode("".join(r["arquivo"].split()),validate=True)
        if hashlib.sha256(pdf).hexdigest()!=r["sha256"]:
            raise ValueError("PDF preservado divergente.")
    except Exception:
        rpc("recusado",rid)
        return {"ok":False,"retryable":True,"message":"Ajuste recusado antes da edição. PDF original preservado."}
    def settle(operation,state,mid,files):
        if operation!=rid:raise ValueError("Reserva divergente.")
        attachment=None
        if state=="publicado":
            if mid!=DYLLAN_MESSAGE or set(files or {})!={DYLLAN_JOB}:
                raise ValueError("Recibo divergente.")
            attachment=files[DYLLAN_JOB]
        response=rpc(state,rid,attachment)
        return response["estado"]
    try:
        state=deliver(r,pdf,DYLLAN_JOB,url,settle,opener=opener,visual=visual)
    except Exception:
        try:rpc("incerto",rid)
        except Exception:pass
        state="incerto"
    if state=="publicado":
        return {"ok":True,"message":"Publicação existente atualizada. PDF original e mensagem preservados."}
    if state=="recusado":
        return {"ok":False,"retryable":True,"message":"Edição recusada. Publicação anterior preservada."}
    return {"ok":False,"message":"Edição não confirmada. Não reenvie; confira com a Direção."}

def republish_dyllan(actor,repo,*,opener=safe_open):
    import base64
    from discord_documents import webhook_url
    from rh_patient_grouped_delivery import deliver,visual_settings,snowflake
    visual=visual_settings()
    url=webhook_url("OBSTETRICIA")
    def rpc(action,operation=None,mid=None,attachment=None):
        return repo._request("rpc/hp_republicacao_dyllan_v1",payload={
          "p_func":actor["discord_id"],"p_acao":action,"p_operacao":operation,"p_mensagem":mid,"p_anexo":attachment})
    r=rpc("reservar")
    if r.get("estado")=="publicado":
        return {"ok":True,"message":"Republicação do Dyllan já confirmada. Nenhuma nova mensagem."}
    if r.get("estado")!="reservado":
        return {"ok":False,"message":"Ajuste aguardando conferência. Não tente novamente."}
    rid=r["reserva_id"]
    try:
        if (r["mensagem_anterior"] is not None or r["mensagem_substituida"]!=DYLLAN_MESSAGE or r["paciente"]!="2323"
            or r["grupo"]!="obstetricia" or len(r["planejado"])!=1
            or r["planejado"][0]["job"]!=DYLLAN_JOB
            or r["planejado"][0]["kind"]!="birth"
            or r["planejado"][0]["second"] is not True):
            raise ValueError("Reserva divergente.")
        pdf=base64.b64decode("".join(r["arquivo"].split()),validate=True)
        if hashlib.sha256(pdf).hexdigest()!=r["sha256"]:
            raise ValueError("PDF preservado divergente.")
    except Exception:
        rpc("recusado",rid)
        return {"ok":False,"retryable":True,"message":"Republicação recusada antes do envio. PDF original preservado."}
    def settle(operation,state,mid,files):
        if operation!=rid:raise ValueError("Reserva divergente.")
        attachment=None
        if state=="publicado":
            if not snowflake(mid) or mid in (DYLLAN_MESSAGE,"1587828684683878400") or set(files or {})!={DYLLAN_JOB}:
                raise ValueError("Recibo divergente.")
            attachment=files[DYLLAN_JOB]
        response=rpc(state,rid,mid,attachment)
        return response["estado"]
    try:
        state=deliver(r,pdf,DYLLAN_JOB,url,settle,opener=opener,visual=visual)
    except Exception:
        try:rpc("incerto",rid)
        except Exception:pass
        state="incerto"
    if state=="publicado":
        return {"ok":True,"message":"Nova publicação em Obstetrícia confirmada. PDF original preservado. A mensagem anterior pode ser removida após conferência."}
    if state=="recusado":
        return {"ok":False,"retryable":True,"message":"Republicação recusada. Publicação anterior preservada."}
    return {"ok":False,"message":"Republicação não confirmada. Não reenvie; confira com a Direção."}

def migration_action(payload,actor,repo=None,*,opener=safe_open):
    """Restricted direction-only actions. No delete action and no open URLs."""
    from rh_document_controls import identity_for, active, DIRECTION
    from supabase_repository import SupabaseRepository
    from rh_patient_grouped_delivery import resume
    import base64
    if not MIGRATION_ENABLED or os.environ.get("HP_GROUPED_MIGRATION")!="1":
        raise PermissionError("Migracao ainda nao liberada.")
    repo=repo or SupabaseRepository()
    identity=identity_for(actor,repo)
    if not active(identity) or identity.get("cargo") not in DIRECTION:raise PermissionError("Operacao exclusiva da Direcao.")
    action=payload.get("action")
    if action=="patient_grouped_migration_repair_dyllan" and set(payload)=={"action","conferido"} and payload["conferido"] is True:
        return republish_dyllan(actor,repo,opener=opener)
    if action=="patient_grouped_migration_list" and set(payload)=={"action"}:
        return {"mensagens":[{"id":mid,"grupo":group} for mid,(group,_) in MIGRATION_MESSAGES.items()]+[{"id":mid,"grupo":"segunda_via"} for mid in EXTERNAL]}
    if action=="patient_grouped_migration_inspect" and set(payload)=={"action","mensagem"}:
        details,pdf=inspect_message(payload["mensagem"],opener=opener)
        candidate=match_candidate(details)
        return {"documento":details,"referencia":candidate,"conferencia_necessaria":candidate is None}
    if action=="patient_grouped_migration_register" and set(payload)=={"action","mensagem","sha256","conferido"} and payload["conferido"] is True:
        details,pdf=inspect_message(payload["mensagem"],opener=opener)
        candidate=match_candidate(details)
        if candidate is None or details["sha256"]!=payload["sha256"]:raise ValueError("Conferencia previa obrigatoria.")
        source,ref=candidate
        group=details["group"]
        link=f"https://discord.com/channels/{GUILD}/{CHANNELS[group]}/{details['message_id']}"
        data={"p_func":actor["discord_id"],"p_link":link,"p_conferido":True,"p_sha":details["sha256"],"p_arquivo":base64.b64encode(pdf).decode("ascii")}
        if details["second"]:
            data["p_documento"]=ref
            rpc="hp_paciente_agrupado_legado_v1"
        elif source=="legado":
            if details["message_id"]!=HELOISA_LEGACY or ref!=details["message_id"]:
                raise ValueError("Origem historica divergente.")
            rpc="hp_paciente_agrupado_legado_heloisa_v1"
        else:
            data.update(p_fonte=source,p_referencia=ref,p_tipo=details["kind"])
            rpc="hp_paciente_agrupado_original_legado_v1"
        receipt=repo._request("rpc/"+rpc,payload=data)
        if not isinstance(receipt,dict) or receipt.get("sha256")!=details["sha256"]:raise ValueError("Registro nao confirmado.")
        return {"registro":receipt,"message":"PDF original preservado. Nenhuma nova emissao."}
    if action=="patient_grouped_migration_publish" and set(payload)=={"action","envio","conferido"} and payload["conferido"] is True:
        return resume(actor,payload["envio"],repo,opener=opener)
    raise ValueError("Operacao invalida.")
