"""Deliver the exact emitted PDF through a server-held Discord webhook."""
from discord_auth import seal,unseal,AuthError
import hashlib,hmac,json,os,re,secrets,time,unicodedata
from urllib.parse import urlsplit,urlunsplit,urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from datetime import datetime
from zoneinfo import ZoneInfo
from specialty_fonts import course_fonts

TZ=ZoneInfo("America/Sao_Paulo")

MAX_PDF_BYTES=4_000_000
DOCUMENT_COLOR=0x95A5A6
DOCS={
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
 "trainingSoc":("SOCORRISTA","Certificado de Socorrista")
}
SECOND={"adoption","apprentice","birth","vaccination"}
TRAINING={"trainingAero","trainingSoc"}

class DeliveryError(Exception):
    pass

def route(key,second):
    if key not in DOCS or second and key not in SECOND:raise ValueError("Documento inválido.")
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
            "description":body,"color":color,"footer":{"text":"Hospital do Sul • SIS-HUSUL"}}

def make_ticket(config,actor,key,second,pdf,values,issued):
    _,title=route(key,second)
    if not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:
        raise ValueError("Documento excede o limite de envio.")
    details=document_details(key,values,issued)
    message_content(title,details,issued,key in TRAINING)
    ticket=seal(config,{"purpose":"pdf_ticket","expires":actor["expires"],"discord_id":actor["discord_id"],"key":key,"second":second,"sha256":hashlib.sha256(pdf).hexdigest(),"details":details})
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
    value=os.environ.get("DISCORD_WEBHOOK_"+channel,"").strip()
    p=urlsplit(value)
    if p.scheme!="https" or p.netloc not in ("discord.com","discordapp.com") or p.fragment or p.query or not re.fullmatch(r"/api(?:/v\d+)?/webhooks/\d+/[\w-]+/?",p.path):
        raise DeliveryError("Webhook da categoria não configurado corretamente.")
    return urlunsplit((p.scheme,p.netloc,p.path,"wait=true",""))

def send_pdf(config,actor,ticket,pdf,opener=urlopen):
    channel,title,details=verify_ticket(config,actor,ticket,pdf)
    url=webhook_url(channel)
    boundary="hp_"+secrets.token_hex(18)
    ascii_title=unicodedata.normalize("NFKD",title).encode("ascii","ignore").decode("ascii")
    filename=re.sub(r"[^A-Za-z0-9]+","-",ascii_title).strip("-").lower()+".pdf"
    content=message_content(title,details,datetime.now(TZ),channel in ("AEROMEDICO","SOCORRISTA"))
    payload={"embeds":[document_embed(content)],"allowed_mentions":{"parse":[]},"attachments":[{"id":0,"filename":filename}]}
    body=(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"payload_json\"\r\nContent-Type: application/json\r\n\r\n".encode()
        +json.dumps(payload,ensure_ascii=False).encode()+b"\r\n"
        +f"--{boundary}\r\nContent-Disposition: form-data; name=\"files[0]\"; filename=\"{filename}\"\r\nContent-Type: application/pdf\r\n\r\n".encode()
        +pdf+f"\r\n--{boundary}--\r\n".encode()
    )
    req=Request(url,data=body,headers={"Content-Type":f"multipart/form-data; boundary={boundary}","User-Agent":"HP-OASIS-RP/1.0"},method="POST")
    try:
        with opener(req,timeout=18) as response:
            result=json.loads(response.read())
        if not result.get("id") or not result.get("attachments"):
            raise DeliveryError("O Discord não confirmou o anexo. Verifique o canal antes de reenviar.")
        return {"ok":True,"message":"PDF enviado ao Discord."}
    except HTTPError as e:
        if e.code==429:raise DeliveryError("O Discord está limitando os envios. Aguarde antes de tentar novamente.") from None
        raise DeliveryError("O Discord recusou o envio. Verifique as configurações.") from None
    except (URLError,OSError,ValueError):
        raise DeliveryError("O envio não foi confirmado. Verifique o canal antes de reenviar.") from None


def send_training_failure(actor,key,values,opener=urlopen):
    course_fonts(key,actor.get("signature_roles",[]))
    channel,title=route(key,False)
    content=(f"**Parecer — {title.replace('Certificado de ', 'Formação de ')}**\n"
             f"**Aluno:** {_plain_text(values['nome'])}\n"
             f"**ID:** {_plain_text(values['id'])}\n"
             f"**Instrutor responsável:** {_plain_text(values['medico_nome'])}\n"
             f"**Resultado:** REPROVADO\n"
             f"**Parecer:** {_plain_text(values['parecer'])}\n"
             f"**Data e hora do envio:** {datetime.now(TZ).strftime('%d/%m/%Y às %H:%M')}\n"
             "Solicitamos que o aluno retorne para uma nova tentativa do curso.")
    if len(content)>1800:raise ValueError("Parecer muito longo.")
    req=Request(webhook_url(channel),data=json.dumps({"embeds":[document_embed(content,0xD14B4B,"❌")],"allowed_mentions":{"parse":[]}},ensure_ascii=False).encode(),headers={"Content-Type":"application/json","User-Agent":"HP-OASIS-RP/1.0"},method="POST")
    try:
        with opener(req,timeout=18) as response:result=json.loads(response.read())
        if not result.get("id"):raise DeliveryError("O Discord não confirmou o parecer.")
        return {"ok":True,"message":"Parecer enviado ao Discord."}
    except HTTPError as e:
        if e.code==429:raise DeliveryError("O Discord está limitando os envios. Aguarde antes de tentar novamente.") from None
        raise DeliveryError("O Discord recusou o envio. Verifique as configurações.") from None
    except (URLError,OSError,ValueError):raise DeliveryError("Envio não confirmado. Verifique o canal antes de reenviar.") from None
