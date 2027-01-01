"""Director-only preparation. This module never supplies live routing or sends messages."""
import os, re, json, hashlib, base64, hmac
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request
from cryptography.fernet import Fernet, InvalidToken
from supabase_repository import SupabaseRepository, RepositoryError
from discord_auth import Config
from specialty_fonts import ENV_ROLES
from rh_patient_grouped import CHANNELS
from rh_patient_grouped_delivery import safe_open, decode_response

OWNER = "276886226378686464"
SNOW = re.compile(r"[1-9][0-9]{16,19}")
EMOJI = re.compile(r"<a?:[A-Za-z0-9_]{2,32}:[1-9][0-9]{16,19}>")
ROLE_CODES = ("diretor","diretora","medico_administrativo","coordenador_medico","medico_especialista","psicologo","obstetra","pediatra","cirurgiao","anestesista","medico_residente","instrutor_aeromedico","instrutor_socorrista","socorrista","gam","aeromedico","enfermeiro","auxiliar_enfermagem","jovem_aprendiz")
EXTRA_ROLES = {"administrativo_hp":"AdministrativoHP", "farmacia_hp":"FarmáciaHP"}
ROLE_ENVS = {"diretor":"DISCORD_DIRECTOR_ROLE_ID","diretora":"DISCORD_DIRECTRESS_ROLE_ID","administrativo_hp":"DISCORD_ALLOWED_ROLE_ID","farmacia_hp":"DISCORD_LIMITED_ROLE_ID", **{k:ENV_ROLES[v] for k,v in {"instrutor_socorrista":"soc","instrutor_aeromedico":"aero","medico_especialista":"esp","pediatra":"ped","psicologo":"psi","obstetra":"obs"}.items()}}
DESTINATIONS = {
 "PSICOLOGIA":("Documentos hospitalares","Psicologia","psicologia"),
 "PEDIATRIA":("Documentos hospitalares","Pediatria","pediatria"),
 "OBSTETRICIA":("Documentos hospitalares","Obstetrícia","obstetricia"),
 "LABORATORIO":("Documentos hospitalares","Exames Clínicos","exames"),
 "RH":("Documentos hospitalares","Segunda Via de Documentos","segunda_via"),
 "AEROMEDICO":("Formação e certificação","Aeromédico",None),
 "SOCORRISTA":("Formação e certificação","Socorrista",None),
 "GAM":("Formação e certificação","GAM",None),
 "SOLICITACOES_CURSOS":("Formação e certificação","Solicitações de cursos",None),
 "CERTIFICADO_ESPECIALISTAS":("Formação e certificação","Certificados de especialistas",None),
 "IDENTIFICACAO_MEDICA":("Administração e RH","Identificação médica — CMO",None),
 "RH_FUNCIONAL":("Administração e RH","Movimentações funcionais",None),
 "AUSENCIAS":("Administração e RH","Ausências",None),
 "FINANCEIRO":("Administração e RH","Financeiro e repasses",None),
}
def permitted(actor):
    return actor.get("discord_id")==OWNER and actor.get("access")=="admin" and "director" in actor.get("signature_roles",[])
def enabled():
    return os.environ.get("HP_DISCORD_CONFIG_DRAFT")=="1" and os.environ.get("VERCEL_ENV")!="preview" and os.environ.get("HP_HOMOLOGACAO")!="1"
def cipher():
    key=os.environ.get("HP_DISCORD_CONFIG_KEY","")
    if len(key)<32: raise ValueError("Configure a chave de proteção do rascunho no Vercel.")
    return Fernet(base64.urlsafe_b64encode(hmac.new(key.encode(),b"SIS-HPSUL:discord-config:v1",hashlib.sha256).digest()))
def blank():
    return {"server_name":"","guild_id":"","roles":{k:"" for k in (*ROLE_CODES,*EXTRA_ROLES)},
            "channels":{k:{"id":"","webhook":"","verified":None} for k in DESTINATIONS},
            "emojis":{"hp":"","aero":""}}
def decrypt(value):
    if value is None:return blank()
    try:
        data=json.loads(cipher().decrypt(value.encode()))
        if not isinstance(data,dict) or set(data)!=set(blank()):raise ValueError()
        return data
    except (InvalidToken,TypeError,AttributeError,ValueError):
        raise ValueError("Não foi possível abrir o rascunho protegido. Confira a chave configurada.") from None
def redact(d):
    return {**d,"channels":{k:{"id":v["id"],"has_webhook":bool(v["webhook"]),"verified":v["verified"]} for k,v in d["channels"].items()}}
def snow(value,optional=True):
    if not isinstance(value,str) or not (optional and value=="" or SNOW.fullmatch(value)):
        raise ValueError("Informe IDs válidos do Discord, sem espaços.")
    return value
def webhook_base(value):
    try:p=urlsplit(value)
    except (TypeError,ValueError):raise ValueError("Webhook inválido.") from None
    if p.scheme!="https" or p.netloc not in ("discord.com","discordapp.com") or p.query or p.fragment or not re.fullmatch(r"/api(?:/v[0-9]+)?/webhooks/[1-9][0-9]{16,19}/[A-Za-z0-9_-]{10,200}/?",p.path):
        raise ValueError("Informe a URL completa do webhook oficial do Discord.")
    return urlunsplit((p.scheme,p.netloc,p.path.rstrip("/"),"",""))
def check_webhook(url,guild,channel="",opener=safe_open):
    if not guild:raise ValueError("Informe o ID do servidor antes de verificar.")
    base=webhook_base(url)
    try:
        result=decode_response(opener,Request(base,headers={"User-Agent":"HP-OASIS-RP/1.0"}),6)
        if result.get("id") != base.split("/")[-2] or result.get("guild_id")!=guild or result.get("type")!=1:
            raise ValueError()
        found=snow(result.get("channel_id"),False)
        if channel and channel!=found:raise ValueError()
    except Exception:
        raise ValueError("Webhook não confirmado para esse servidor e canal. Confira os dados, sem enviar mensagens.") from None
    return found
def apply_patch(d,patch):
    if not isinstance(patch,dict) or not set(patch)<=set(blank()):raise ValueError("Campos inválidos.")
    changes=[]
    if "server_name" in patch:
        name=patch["server_name"]
        if not isinstance(name,str) or len(name)>100 or any(ord(c)<32 for c in name):raise ValueError("Nome inválido.")
        if name!=d["server_name"]:d["server_name"]=name;changes.append("server_name")
    if "guild_id" in patch:
        gid=snow(patch["guild_id"])
        if gid!=d["guild_id"]:
            d["guild_id"]=gid;changes.append("guild_id")
            for v in d["channels"].values():v["verified"]=None
    for group,allowed in (("roles",d["roles"]),("emojis",d["emojis"])):
        if group not in patch:continue
        values=patch[group]
        if not isinstance(values,dict) or not set(values)<=set(allowed):raise ValueError("Identificador não reconhecido.")
        for k,v in values.items():
            if group=="roles":snow(v)
            elif not isinstance(v,str) or (v and not EMOJI.fullmatch(v)):raise ValueError("Informe o emoji no formato personalizado do Discord.")
            if v!=allowed[k]:allowed[k]=v;changes.append(group+"."+k)
    if "channels" in patch:
        channels=patch["channels"]
        if not isinstance(channels,dict) or not set(channels)<=set(DESTINATIONS):raise ValueError("Canal inválido.")
        for k,fields in channels.items():
            if not isinstance(fields,dict) or not set(fields)<={"id","webhook","clear_webhook"}:raise ValueError("Canal inválido.")
            clear=fields.get("clear_webhook",False)
            if type(clear) is not bool or clear and fields.get("webhook"):raise ValueError("Escolha uma única ação para o webhook.")
            old=d["channels"][k]
            cid=snow(fields.get("id",old["id"]))
            url="" if clear else webhook_base(fields["webhook"]) if "webhook" in fields and fields["webhook"] else old["webhook"]
            if (cid,url)!=(old["id"],old["webhook"]):
                d["channels"][k]={"id":cid,"webhook":url,"verified":None};changes.append("channels."+k)
    vals=[v for v in d["roles"].values() if v]
    if len(vals)!=len(set(vals)):raise ValueError("Os cargos precisam ter IDs distintos.")
    return changes
def action(payload,actor,repo=None,*,opener=safe_open):
    if not enabled() or not permitted(actor):raise PermissionError("Configuração exclusiva do Diretor.")
    repo=repo or SupabaseRepository()
    op=payload.get("action")
    if op not in ("discord_config_get","discord_config_save","discord_config_check"):
        raise ValueError("Operação inválida.")
    result=repo._request("rpc/hp_discord_config_consultar_v1",payload={"p_func":OWNER})
    if not isinstance(result,dict) or not isinstance(result.get("rascunho"),dict):raise RepositoryError("Configuração não confirmada.")
    row=result["rascunho"];cfg=Config.load()
    def save(d,version,event,targets):
        data=cipher().encrypt(json.dumps(d,ensure_ascii=False,separators=(",",":")).encode()).decode()
        v=repo._request("rpc/hp_discord_config_salvar_v1",payload={"p_func":OWNER,"p_versao":version,"p_dados":data,"p_evento":event,"p_alvos":targets})
        if v!=version+1:raise RepositoryError("Salvamento não confirmado.")
        return v
    if op=="discord_config_get" and set(payload)=={"action"}:
        roles=[{"key":x["codigo"],"name":x["nome"],"id":x["discord_role_id"] or "",
                "consistent":x["codigo"] not in ROLE_ENVS or os.environ.get(ROLE_ENVS[x["codigo"]],"").strip()==x["discord_role_id"]} for x in result["cargos"] if x["codigo"] in ROLE_CODES]
        roles.extend({"key":k,"name":name,"id":os.environ.get(ROLE_ENVS[k],"").strip(),"consistent":True} for k,name in EXTRA_ROLES.items())
        channels=[{"key":k,"section":v[0],"name":v[1],"id":CHANNELS.get(v[2],""),"configured":bool(os.environ.get("DISCORD_WEBHOOK_"+k,"").strip())} for k,v in DESTINATIONS.items()]
        return {"current":{"guild_id":cfg.guild_id,"client_id":cfg.client_id,"redirect":cfg.redirect_uri,"roles":roles,"channels":channels,
                "emojis":{"hp":os.environ.get("HP_GROUPED_LOGO_EMOJI",""),"aero":os.environ.get("HP_GROUPED_LOGOAERO_EMOJI","")}},
                "version":row["versao"],"draft":redact(decrypt(row["dados_cifrados"])),
                "key_ready":len(os.environ.get("HP_DISCORD_CONFIG_KEY",""))>=32,"history":result["historico"]}
    if op=="discord_config_save" and set(payload)=={"action","version","patch"}:
        if type(payload["version"]) is not int or payload["version"]!=row["versao"]:raise ValueError("Rascunho desatualizado. Feche e abra o painel.")
        draft=decrypt(row["dados_cifrados"]);changes=apply_patch(draft,payload["patch"])
        version=save(draft,row["versao"],"salvar",changes) if changes else row["versao"]
        return {"version":version,"draft":redact(draft)}
    if op=="discord_config_check" and set(payload)=={"action","version","scope","key"} and payload["key"] in DESTINATIONS:
        key=payload["key"]
        if payload["scope"]=="current":
            cid=check_webhook(os.environ.get("DISCORD_WEBHOOK_"+key,""),cfg.guild_id,CHANNELS.get(DESTINATIONS[key][2],""),opener)
            return {"id":cid,"verified":True}
        if payload["scope"]=="draft" and type(payload["version"]) is int and payload["version"]==row["versao"]:
            draft=decrypt(row["dados_cifrados"]);channel=draft["channels"][key]
            cid=check_webhook(channel["webhook"],draft["guild_id"],channel["id"],opener)
            channel["id"]=cid;channel["verified"]=datetime.now(timezone.utc).isoformat()
            version=save(draft,row["versao"],"validar_webhook",["channels."+key])
            return {"version":version,"draft":redact(draft)}
    raise ValueError("Operação inválida ou rascunho desatualizado.")
