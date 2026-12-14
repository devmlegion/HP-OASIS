"""Deliver the exact emitted PDF through a server-held Discord webhook."""
from discord_auth import seal,unseal,AuthError
import hashlib,hmac,json,os,re,secrets,time
from urllib.parse import urlsplit,urlunsplit,urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError

MAX_PDF_BYTES=4_000_000
DOCS={
 "adoption":("PSICOLOGIA","Laudo Psicologico - Adocao"),
 "weapons":("PSICOLOGIA","Laudo Psicologico - Porte de Armas"),
 "apprentice":("PSICOLOGIA","Laudo Psicologico - Jovem Aprendiz"),
 "birth":("OBSTETRICIA","Laudo de Nascimento"),
 "pregnancyTest":("OBSTETRICIA","Teste de Gravidez"),
 "ultra3":("OBSTETRICIA","Ultrassom - 3 meses"),
 "ultra6":("OBSTETRICIA","Ultrassom - 6 meses"),
 "gestante":("OBSTETRICIA","Carteirinha da Gestante"),
 "vaccination":("PEDIATRIA","Carteira de Vacinacao")
}
SECOND={"adoption","apprentice","birth","vaccination"}

class DeliveryError(Exception):
    pass

def route(key,second):
    if key not in DOCS or second and key not in SECOND:raise ValueError("Documento inválido.")
    specialty,title=DOCS[key]
    return ("RH","2a Via - "+title) if second else (specialty,title)

def make_ticket(config,actor,key,second,pdf):
    route(key,second)
    if not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:
        raise ValueError("Documento excede o limite de envio.")
    return seal(config,{"purpose":"pdf_ticket","expires":actor["expires"],"discord_id":actor["discord_id"],"key":key,"second":second,"sha256":hashlib.sha256(pdf).hexdigest()})

def verify_ticket(config,actor,ticket,pdf):
    data=unseal(config,ticket,"pdf_ticket")
    if data.get("discord_id")!=actor["discord_id"] or not hmac.compare_digest(data.get("sha256",""),hashlib.sha256(pdf).hexdigest()):
        raise AuthError("O arquivo não corresponde ao documento emitido.",403)
    if len(pdf)>MAX_PDF_BYTES or not pdf.startswith(b"%PDF-"):raise ValueError("PDF inválido.")
    return route(data["key"],data["second"])

def webhook_url(channel):
    value=os.environ.get("DISCORD_WEBHOOK_"+channel,"").strip()
    p=urlsplit(value)
    if p.scheme!="https" or p.netloc not in ("discord.com","discordapp.com") or p.fragment or p.query or not re.fullmatch(r"/api(?:/v\d+)?/webhooks/\d+/[\w-]+/?",p.path):
        raise DeliveryError("Webhook da categoria não configurado corretamente.")
    return urlunsplit((p.scheme,p.netloc,p.path,"wait=true",""))

def send_pdf(config,actor,ticket,pdf,opener=urlopen):
    channel,title=verify_ticket(config,actor,ticket,pdf)
    url=webhook_url(channel)
    boundary="hp_"+secrets.token_hex(18)
    filename=re.sub(r"[^A-Za-z0-9]+","-",title).strip("-").lower()+".pdf"
    payload={"content":title+" — Hospital do Sul OASIS (RP)","allowed_mentions":{"parse":[]},"attachments":[{"id":0,"filename":filename}]}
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
