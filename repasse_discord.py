"""Send or update exactly the finance webhook message associated with a deposit."""
import json,re,secrets
from urllib.request import Request,urlopen
from urllib.parse import urlsplit,urlunsplit
from urllib.error import HTTPError,URLError
from uuid import uuid4
from discord_documents import webhook_url,_plain_text,DeliveryError,document_embed,document_components,COMPONENTS_V2,components_url,components_acknowledged,component_file_attachments
from repasse_pdf import render_receipt,number,money,date,receipt_composition,receipt_percentage_label

class UncertainDelivery(DeliveryError):pass

def call(url,method="GET",payload=None,files=(),opener=urlopen):
    headers={"User-Agent":"HP-OASIS-RP/1.0"};body=None
    if payload is not None:
        boundary="hp_"+secrets.token_hex(18)
        headers["Content-Type"]="multipart/form-data; boundary="+boundary
        parts=[f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n'.encode(),json.dumps(payload,ensure_ascii=False).encode(),b"\r\n"]
        for idx,(name,pdf) in enumerate(files):
            parts += [f'--{boundary}\r\nContent-Disposition: form-data; name="files[{idx}]"; filename="{name}"\r\nContent-Type: application/pdf\r\n\r\n'.encode(),pdf,b"\r\n"]
        body=b"".join(parts)+f"--{boundary}--\r\n".encode()
    try:
        with opener(Request(url,method=method,headers=headers,data=body),timeout=12) as r:return json.loads(r.read())
    except HTTPError as e:
        if 400<=e.code<500:raise DeliveryError("Discord recusou a operação. Confira o webhook e tente novamente.") from None
        raise UncertainDelivery("Não foi possível confirmar o envio ao Discord.") from None
    except (URLError,OSError,ValueError):raise UncertainDelivery("Não foi possível confirmar o envio ao Discord.") from None

def publish(row,opener=urlopen):
    composition=receipt_composition(row)
    url=webhook_url("FINANCEIRO");mid=row.get("discord_mensagem_id")
    old=[];v2=True
    if mid:
        if not re.fullmatch(r"\d+",str(mid)):raise DeliveryError("Identificação da mensagem inválida.")
        p=urlsplit(url);url=urlunsplit((p.scheme,p.netloc,p.path.rstrip("/")+"/messages/"+str(mid),"",""))
        previous=call(url,opener=opener)
        # V2 is irreversible; maintain the existing layout of legacy messages.
        v2=bool(previous.get("flags",0)&COMPONENTS_V2)
        if v2:
            try:old=component_file_attachments(previous)
            except (ValueError,TypeError,AttributeError):raise DeliveryError("Não foi possível identificar os comprovantes originais.") from None
        else:old=previous.get("attachments",[])
    attachments=[{"id":a["id"],"filename":a["filename"]} for a in old]
    names={a["filename"] for a in old};files=[]
    for filename,confirmed in [("comprovante-de-deposito.pdf",False),("comprovante-de-deposito-confirmado.pdf",True)]:
        if filename in names or (confirmed and row["status"]!="confirmado"):continue
        attachments.append({"id":len(files),"filename":filename});files.append((filename,render_receipt(row,confirmed)))
    status={"pendente":"Aguardando confirmação","confirmado":"Confirmado","recusado":"Recusado","devolvido":"Devolvido automaticamente"}[row["status"]]
    safe=_plain_text
    content=f"**Comprovante de repasse — {number(row)}**\n**Funcionário:** {safe(row['funcionario_nome'])}\n**Cargo:** {safe(row['funcionario_cargo'])}\n**Valor do depósito:** {money(row['valor_deposito'])}\n**Percentual de repasse:** {receipt_percentage_label(composition)}\n**Registro:** {date(row['solicitado_em'])}\n**Situação:** {status}"
    if len(composition)==2:
        content+="\n**Composição do repasse:** "+" · ".join(f"{rate}%: {money(repasse)}" for rate,_,repasse in composition)
    elif len(composition)>2:
        content+="\n**Composição do repasse:** Consulte o detalhamento no PDF."
    if row.get("numero_comprovante_origem") is not None:
        content+=f"\n**Reapresentação de:** HPOASIS-REP-{int(row['numero_comprovante_origem']):06d} — depósito já declarado."
    if row["status"] in ("confirmado","recusado"):content+=f"\n**Responsável:** {safe(row['responsavel_nome'])} - {safe(row['responsavel_cargo'])}\n**Análise:** {date(row['analisado_em'])}"
    if row["status"]=="devolvido":
        content+="\n**Motivo:** Encerramento mensal — saldo liberado para regularização."
        if row.get("devolvido_em"):content+="\n**Devolução:** "+date(row["devolvido_em"])
    if row.get("motivo_recusa"):content+="\n**Motivo:** "+safe(row["motivo_recusa"])
    if v2:
        payload=document_components(content,attachments)
        url=components_url(url)
    else:
        payload={"content":"","embeds":[document_embed(content)],"allowed_mentions":{"parse":[]},"attachments":attachments}
    result=call(url,"PATCH" if mid else "POST",payload,files,opener)
    if v2 and not components_acknowledged(result,attachments):
        raise UncertainDelivery("Discord não confirmou a disposição dos comprovantes.")
    result_id=str(result.get("id",""))
    if not re.fullmatch(r"\d+",result_id) or (mid and result_id!=str(mid)):raise UncertainDelivery("Discord não confirmou a mensagem.")
    if not v2:
        result_names={a.get("filename") for a in result.get("attachments",[])}
        if not {a["filename"] for a in attachments}.issubset(result_names):raise UncertainDelivery("Discord não confirmou os anexos.")
    return result_id

def single(value):
    if isinstance(value,list):
        if len(value)!=1:raise DeliveryError("Registro de entrega não confirmado.")
        value=value[0]
    return value

def deliver(repo,row):
    token=str(uuid4())
    current=single(repo._request("rpc/hp_repasse_claim",payload={"p_id":row["id"],"p_token":token}))
    if current.get("discord_publicado_status")==current["status"]:return {"ok":True}
    msg=None;uncertain=False
    try:
        from repasse_service import attach_origin
        msg=publish(attach_origin(repo,current))
    except UncertainDelivery:
        uncertain=not bool(current.get("discord_mensagem_id"))
        raise
    finally:
        repo._request("rpc/hp_repasse_entrega",payload={"p_id":row["id"],"p_token":token,"p_msg":msg,"p_status":current["status"],"p_incerto":uncertain})
    return {"ok":True}
