"""Deliver the exact emitted PDF through a server-held Discord webhook."""
from discord_auth import seal,unseal,AuthError
import hashlib,hmac,json,os,re,secrets,time,unicodedata
from urllib.parse import urlsplit,urlunsplit,urlencode,parse_qsl,unquote
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from datetime import datetime
from zoneinfo import ZoneInfo
from specialty_fonts import course_fonts

TZ=ZoneInfo("America/Sao_Paulo")

MAX_PDF_BYTES=4_000_000
DOCUMENT_COLOR=0x95A5A6
DOCUMENT_COLORS={
 "PSICOLOGIA":0xC3A452,
 "OBSTETRICIA":0xA28EB2,
 "PEDIATRIA":0x9BBACB,
 "LABORATORIO":0x659B91,
}
COMPONENTS_V2=32768
DOCS={
 "pre_cirurgica":("PSICOLOGIA","Laudo Psicológico - Avaliação Pré-Cirúrgica"),
 "adoption":("PSICOLOGIA","Laudo Psicológico - Adoção"),
 "weapons":("PSICOLOGIA","Laudo Psicológico - Porte de Armas"),
 "apprentice":("PSICOLOGIA","Laudo Psicológico - Jovem Aprendiz"),
 "birth":("OBSTETRICIA","Laudo de Nascimento"),
 "pregnancyTest":("OBSTETRICIA","Teste de Gravidez"),
 "ultra3":("OBSTETRICIA","Ultrassom - 3 meses"),
 "ultra6":("OBSTETRICIA","Ultrassom - 6 meses"),
 "gestante":("OBSTETRICIA","Carteirinha da Gestante"),
 "vaccination":("PEDIATRIA","Carteira de Vacinação"),
 "blood":("LABORATORIO","Exame de Sangue"),
 "urine":("LABORATORIO","Exame de Urina"),
 "amniocentesis":("LABORATORIO","Amniocentese"),
 "toxoplasmosis":("LABORATORIO","Toxoplasmose"),
 "dna":("LABORATORIO","Teste de DNA"),
 "trainingAero":("AEROMEDICO","Certificado de Aeromédico"),
 "trainingSoc":("SOCORRISTA","Certificado de Socorrista"),
 "trainingGam":("GAM","Certificado de GAM")
}
SECOND={"adoption","apprentice","birth","vaccination"}
TRAINING={"trainingAero","trainingSoc","trainingGam"}

def document_color(key,second=False):
    """The official PDF's specialty determines its color, not the destination.
    Every second copy and administrative document remains gray."""
    return DOCUMENT_COLOR if second else DOCUMENT_COLORS.get(DOCS[key][0],DOCUMENT_COLOR)

class DeliveryError(Exception):
    pass

def route(key,second):
    if key not in DOCS or second and key not in SECOND:raise ValueError("Documento inválido.")
    if key=="pre_cirurgica":
        from rh_surgery_draft import require_release
        require_release()
    specialty,title=DOCS[key]
    return ("RH","2ª Via - "+title) if second else (specialty,title)

# The PDF form is the authoritative source for its patient and signature.
def document_details(key,values,issued):
    name_field,id_field={
        "adoption":("nome_filho","id_filho"),
        "birth":("nome_bebe","id_bebe"),
        "vaccination":("nome_crianca","id_crianca"),
    }.get(key,("nome","id"))
    return {
        "patient":str(values.get(name_field,"")).strip(),
        "patient_id":str(values.get(id_field,"")).strip(),
        "doctor":str(values.get("medico_nome","")).strip(),
        "issued":issued.strftime("%d/%m/%Y às %H:%M"),
    }

def _plain_text(value):
    # Avoid injecting markdown, extra lines and mentions into the webhook.
    value=" ".join(str(value).split())
    return "".join(chr(92)+c if c in (chr(92)+"`*_~|<>[]()") else c for c in value)

def message_content(title,details,sent_at,training=False):
    fields=("patient","patient_id","doctor")
    if not isinstance(details,dict) or any(not isinstance(details.get(k),str) or not details[k].strip() for k in fields):
        raise ValueError("Gere novamente o PDF para incluir os dados na mensagem.")
    content=(f"**{title}**\n"
             f"**{'Aluno' if training else 'Paciente'}:** {_plain_text(details['patient'])}\n"
             f"**ID:** {_plain_text(details['patient_id'])}\n"
             f"**{'Instrutor responsável' if training else 'Médico responsável'}:** {_plain_text(details['doctor'])}\n"
             + ("**Resultado:** APROVADO\n" if training else "") +
             f"**Data e hora do envio:** {sent_at.astimezone(TZ).strftime('%d/%m/%Y às %H:%M')}")
    if len(content)>1800:
        raise ValueError("Dados muito longos para a mensagem do Discord.")
    return content

def document_embed(content,color=DOCUMENT_COLOR,icon="📄"):
    """Keep the existing metadata, using the approved native Discord color bar."""
    heading,_,body=content.partition("\n")
    return {"title":icon+" "+heading.removeprefix("**").removesuffix("**"),
            "description":body,"color":color,"footer":{"text":"Hospital do Sul • SIS-HPSUL"}}

def components_url(url):
    p=urlsplit(url)
    query=dict(parse_qsl(p.query))
    query["with_components"]="true"
    return urlunsplit((p.scheme,p.netloc,p.path,urlencode(query),""))

def document_components(content,attachments,color=DOCUMENT_COLOR,icon="📄"):
    """Approved ordered layout: metadata, divider, then the actual attached PDFs."""
    heading,_,body=content.partition("\n")
    text=icon+" "+heading+("\n\n"+body if body else "")+"\n\n-# Hospital do Sul • SIS-HPSUL"
    children=[{"type":10,"content":text},{"type":14,"divider":True,"spacing":1}]
    children.extend({"type":13,"file":{"url":"attachment://"+entry["filename"]}} for entry in attachments)
    return {"flags":COMPONENTS_V2,"components":[{"type":17,"accent_color":color,"components":children}],
            "allowed_mentions":{"parse":[]},"attachments":attachments}

def text_components(payload, footer_before_divider=False):
    """Use the same ordered native container as PDF messages, without an empty file area."""
    embeds=payload.get("embeds",[])
    if len(embeds)!=1:
        raise DeliveryError("Formato de comunicado incompatível.")
    e=embeds[0]
    sections=["**"+e["title"]+"**"]
    fields=[f"**{f['name']}:** {f['value']}" for f in e.get("fields",[])]
    if fields:sections.append("\n".join(fields))
    if e.get("description"):sections.append(e["description"])
    body="\n\n".join(sections)
    footer="-# Hospital do Sul • SIS-HPSUL"
    if footer_before_divider:
        body+="\n\n"+footer
        children=[{"type":10,"content":body},{"type":14,"divider":True,"spacing":1}]
    else:
        children=[{"type":10,"content":body},{"type":14,"divider":True,"spacing":1},{"type":10,"content":footer}]
    if len(body)>4000:raise DeliveryError("Comunicado muito longo para publicação.")
    return {"flags":COMPONENTS_V2,"components":[{"type":17,"accent_color":e["color"],
            "components":children}],
            "allowed_mentions":{"parse":[]}}

def text_components_acknowledged(result,payload):
    try:
        containers=result["components"]
        expected=payload["components"][0]
        return (bool(result["flags"]&COMPONENTS_V2) and len(containers)==1
                and containers[0]["type"]==17 and containers[0]["accent_color"]==expected["accent_color"]
                and [c["type"] for c in containers[0]["components"]]==[c["type"] for c in expected["components"]]
                and all(a["content"]==b["content"] for a,b in zip(containers[0]["components"],expected["components"]) if b["type"]==10))
    except (KeyError,TypeError,IndexError,AttributeError):return False

def prepare_text_publication(dest,mid,payload,opener,footer_before_divider=False):
    """Do not convert already-published legacy messages or create replacement messages."""
    if mid:
        req=Request(dest,headers={"User-Agent":"HP-OASIS-RP/1.0"},method="GET")
        with opener(req,timeout=8) as response:
            previous=json.loads(response.read())
        if str(previous.get("id",""))!=str(mid):
            raise DeliveryError("Mensagem original não confirmada.")
        if not previous.get("flags",0)&COMPONENTS_V2:
            return dest,payload
        if previous.get("attachments") or any(c.get("type")==13 for box in previous.get("components",[]) for c in box.get("components",[])):
            raise DeliveryError("Comunicado possui anexos; requer conferência.")
    return components_url(dest),text_components(payload,footer_before_divider=footer_before_divider)

def component_file_attachments(result):
    """Discord V2 may expose the PDF only in the File component, not attachments."""
    if not isinstance(result,dict) or not isinstance(result.get("flags"),int) or not result["flags"]&COMPONENTS_V2:
        raise ValueError("Mensagem não utiliza componentes V2.")
    containers=result.get("components",[])
    if len(containers)!=1 or containers[0].get("type")!=17:
        raise ValueError("Container do documento não encontrado.")
    children=containers[0].get("components",[])
    types=[c.get("type") for c in children]
    if len(types)<3 or types[:2]!=[10,14] or any(t!=13 for t in types[2:]):
        raise ValueError("Ordem dos componentes inválida.")
    top=result.get("attachments") or []
    found=[]
    for c in children[2:]:
        f=c.get("file") or {}
        url=urlsplit(f.get("url") or "")
        m=re.fullmatch(r"/attachments/[0-9]{17,20}/([0-9]{17,20})/([^/]+)",url.path) if url.scheme=="https" and url.netloc in ("cdn.discordapp.com","media.discordapp.net") else None
        aid=str(f.get("attachment_id") or (m.group(1) if m else ""))
        name=c.get("name") or (unquote(m.group(2)) if m else None)
        if not aid and name:
            matching=[a for a in top if a.get("filename")==name]
            if len(matching)==1:aid=str(matching[0].get("id") or "")
        if not name and aid:
            matching=[a for a in top if str(a.get("id"))==aid]
            if len(matching)==1:name=matching[0].get("filename")
        if not re.fullmatch(r"[0-9]{17,20}",aid) or not isinstance(name,str) or not name:
            raise ValueError("Identificação do PDF não confirmada.")
        if any(a["id"]==aid or a["filename"]==name for a in found):
            raise ValueError("PDF duplicado.")
        found.append({"id":aid,"filename":name})
    return found

def components_acknowledged(result,attachments):
    """Validate ordered files and keep the original attachment IDs on PATCH."""
    try:received=component_file_attachments(result)
    except (ValueError,TypeError,AttributeError):return False
    if [a["filename"] for a in received]!=[a["filename"] for a in attachments]:return False
    return all(not re.fullmatch(r"[0-9]{17,20}",str(expected.get("id",""))) or str(expected["id"])==actual["id"] for expected,actual in zip(attachments,received))

def make_ticket(config,actor,key,second,pdf,values,issued,*,prontuario=False,documento_id=None,atendimento_id=None):
    _,title=route(key,second)
    if not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:
        raise ValueError("Documento excede o limite de envio.")
    details=document_details(key,values,issued)
    if key=="birth" and not second:details["tipo_parto"]=values["tipo_parto"]
    if prontuario and not second and key in {"adoption","weapons","apprentice","birth"}:details["prontuario"]=True
    message_content(title,details,issued,key in TRAINING)
    payload={"purpose":"pdf_ticket","expires":actor["expires"],"discord_id":actor["discord_id"],"key":key,"second":second,"emission":secrets.token_hex(32),"sha256":hashlib.sha256(pdf).hexdigest(),"details":details}
    if documento_id is not None:
        from uuid import UUID
        try: payload["documento_id"]=str(UUID(documento_id))
        except (ValueError,TypeError,AttributeError):raise ValueError("Identificador do documento inválido.") from None
    if atendimento_id is not None:
        from uuid import UUID
        try: payload["atendimento_id"]=str(UUID(atendimento_id))
        except (ValueError,TypeError,AttributeError):raise ValueError("Identificador do atendimento inválido.") from None
    ticket=seal(config,payload)
    if len(ticket)>4096:raise ValueError("Dados muito longos para o envio.")
    return ticket

def verify_ticket(config,actor,ticket,pdf):
    data=unseal(config,ticket,"pdf_ticket")
    if data.get("discord_id")!=actor["discord_id"] or not hmac.compare_digest(data.get("sha256",""),hashlib.sha256(pdf).hexdigest()):
        raise AuthError("O arquivo não corresponde ao documento emitido.",403)
    if len(pdf)>MAX_PDF_BYTES or not pdf.startswith(b"%PDF-"):raise ValueError("PDF inválido.")
    if data["key"] in TRAINING:course_fonts(data["key"],actor.get("signature_roles",[]))
    elif actor.get("access","admin")!="admin":raise PermissionError("Documento exclusivo do cargo AdministrativoHP.")
    channel,title=route(data["key"],data["second"])
    return channel,title,data.get("details")

def webhook_url(channel):
    if (os.environ.get("VERCEL_ENV")=="preview" or os.environ.get("HP_HOMOLOGACAO")=="1"):raise DeliveryError("Publicação no Discord bloqueada na homologação.")
    value=os.environ.get("DISCORD_WEBHOOK_"+channel,"").strip()
    p=urlsplit(value)
    if p.scheme!="https" or p.netloc not in ("discord.com","discordapp.com") or p.fragment or p.query or not re.fullmatch(r"/api(?:/v\d+)?/webhooks/\d+/[\w-]+/?",p.path):
        raise DeliveryError("Webhook da categoria não configurado corretamente.")
    return urlunsplit((p.scheme,p.netloc,p.path,"wait=true",""))

def send_pdf(config,actor,ticket,pdf,opener=urlopen,*,repo=None):
    channel,title,details=verify_ticket(config,actor,ticket,pdf)
    if channel in ("AEROMEDICO","SOCORRISTA","GAM"):
        raise PermissionError("Use a publicação vinculada à formação concluída.")
    from rh_patient_grouped import ENABLED as grouped_enabled
    if grouped_enabled:
        from rh_patient_grouped_delivery import publish
        return publish(actor,unseal(config,ticket,"pdf_ticket"),pdf,repo)
    signed=unseal(config,ticket,"pdf_ticket")
    url=components_url(webhook_url(channel))
    boundary="hp_"+secrets.token_hex(18)
    ascii_title=unicodedata.normalize("NFKD",title).encode("ascii","ignore").decode("ascii")
    filename=re.sub(r"[^A-Za-z0-9]+","-",ascii_title).strip("-").lower()+".pdf"
    content=message_content(title,details,datetime.now(TZ),channel in ("AEROMEDICO","SOCORRISTA","GAM"))
    payload=document_components(content,[{"id":0,"filename":filename}],color=document_color(signed["key"],signed["second"]))
    body=(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n".encode()
        +json.dumps(payload,ensure_ascii=False).encode()+b"\r\n"
        +f"--{boundary}\r\nContent-Disposition: form-data; name=\"files[0]\"; filename=\"{filename}\"\r\nContent-Type: application/pdf\r\n\r\n".encode()
        +pdf+f"\r\n--{boundary}--\r\n".encode()
    )
    req=Request(url,data=body,headers={"Content-Type":f"multipart/form-data; boundary={boundary}","User-Agent":"HP-OASIS-RP/1.0"},method="POST")
    # A persisted reservation prevents parallel clicks and replays of a signed PDF ticket.
    # Never retry automatically if Discord may have received the original request.
    claim=signed.get("emission") or hashlib.sha256((actor["discord_id"]+":"+hashlib.sha256(pdf).hexdigest()).encode()).hexdigest()
    from rh_availability import document_keys
    keys=document_keys(signed["key"],signed["second"],details)
    is_birth=signed["key"]=="birth" and signed["second"] is False
    if is_birth and (repo is None or not signed.get("documento_id")):
        raise ValueError("Publicação original sem vínculo confirmado. Consulte a Direção; não gere outro laudo.")
    def delivery(action,mid=None,channel_id=None):
        if is_birth:
            return repo._request("rpc/hp_birth_publicacao_v2",payload={
                "p_func":actor["discord_id"],"p_documento":signed["documento_id"],"p_acao":action,
                "p_mensagem":mid,"p_canal":channel_id,"p_chaves":keys if action=="reservar" else []})
        return repo._request("rpc/hp_documentos_publicacao_v1",payload={"p_func":actor["discord_id"],"p_emissao":claim,"p_acao":action,"p_mensagem":mid,"p_chaves":keys if action=="reservar" else []}) if repo is not None else None
    if repo is not None:
        state=delivery("reservar")
        if state=="publicado":return {"ok":True,"message":"PDF já publicado no Discord."}
        if state!="reservado":return {"ok":False,"uncertain":True,"message":"Envio em andamento ou não confirmado. Confira o canal com a Direção antes de qualquer novo envio."}
    try:
        with opener(req,timeout=18) as response:
            result=json.loads(response.read())
        mid=str(result.get("id",""))
        if not re.fullmatch(r"[0-9]{17,20}",mid) or not components_acknowledged(result,payload["attachments"]):
            raise DeliveryError("O Discord não confirmou o anexo.")
        channel_id=str(result.get("channel_id","")) if is_birth else None
        if is_birth and not re.fullmatch(r"[0-9]{17,20}",channel_id):
            raise DeliveryError("O Discord não confirmou o canal da publicação.")
        if repo is not None and delivery("confirmar",mid,channel_id)!="publicado":
            raise DeliveryError("Registro de entrega não confirmado.")
        return {"ok":True,"message":"PDF enviado ao Discord."}
    except HTTPError as e:
        # A definite API rejection can be retried; a server/network failure cannot.
        if e.code in (400,401,403,404,413,429):
            if repo is not None:delivery("recusado")
            return {"ok":False,"retryable":True,"message":"O Discord recusou o envio. Confira as configurações e tente novamente."}
    except Exception:
        # For any failure after reservation, leave the document protected if even
        # recording the uncertain outcome fails.
        pass
    if repo is not None:
        try:delivery("incerto")
        except Exception:pass
    return {"ok":False,"uncertain":True,"message":"O envio não foi confirmado. Confira o canal com a Direção; o reenvio automático está bloqueado."}


def send_training_failure(actor,key,values,opener=urlopen):
    course_fonts(key,actor.get("signature_roles",[]))
    channel,title=route(key,False)
    content=(f"**Parecer — {'Formação no GAM' if key=='trainingGam' else title.replace('Certificado de ', 'Formação de ')}**\n"
             f"**Aluno:** {_plain_text(values['nome'])}\n"
             f"**ID:** {_plain_text(values['id'])}\n"
             f"**Instrutor responsável:** {_plain_text(values['medico_nome'])}\n"
             f"**Resultado:** REPROVADO\n"
             f"**Parecer:** {_plain_text(values['parecer'])}\n"
             f"**Data e hora do envio:** {datetime.now(TZ).strftime('%d/%m/%Y às %H:%M')}\n"
             "Solicitamos que o aluno retorne para uma nova tentativa do curso.")
    if len(content)>1800:raise ValueError("Parecer muito longo.")
    payload=text_components({"embeds":[document_embed(content,0xD14B4B,"❌")]},footer_before_divider=True)
    req=Request(components_url(webhook_url("SOLICITACOES_CURSOS")),data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Content-Type":"application/json","User-Agent":"HP-OASIS-RP/1.0"},method="POST")
    try:
        with opener(req,timeout=18) as response:result=json.loads(response.read())
        if not result.get("id") or not text_components_acknowledged(result,payload):raise DeliveryError("O Discord não confirmou o parecer. Verifique o canal antes de reenviar.")
        return {"ok":True,"message":"Parecer enviado ao Discord."}
    except HTTPError as e:
        if e.code==429:raise DeliveryError("O Discord está limitando os envios. Aguarde antes de tentar novamente.") from None
        raise DeliveryError("O Discord recusou o envio. Verifique as configurações.") from None
    except (URLError,OSError,ValueError):raise DeliveryError("Envio não confirmado. Verifique o canal antes de reenviar.") from None
