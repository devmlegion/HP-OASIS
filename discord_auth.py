"""Discord OAuth2 session management, restricted to the configured guild and role."""
from dataclasses import dataclass
import os, json, time, secrets, hashlib, base64, math, zlib
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from http.cookies import SimpleCookie
from cryptography.fernet import Fernet, InvalidToken
from specialty_fonts import ENV_ROLES
from uuid import uuid4

DISCORD="https://discord.com/api/v10"
SESSION_COOKIE="__Host-hp_session"
STATE_COOKIE="__Host-hp_oauth_state"
SESSION_SECONDS=7*24*60*60
ROLE_CHECK_SECONDS=300
STATE_SECONDS=600

class AuthError(Exception):
    def __init__(self,message,status=401,retry_after=None):
        super().__init__(message);self.status=status;self.retry_after=retry_after

@dataclass(frozen=True)
class Config:
    client_id:str
    client_secret:str
    redirect_uri:str
    guild_id:str
    role_id:str
    session_secret:str
    limited_role_id:str=""
    director_role_id:str=""
    directress_role_id:str=""
    specialty_role_ids:tuple=()

    @classmethod
    def load(cls):
        mapping=("DISCORD_CLIENT_ID","DISCORD_CLIENT_SECRET","DISCORD_REDIRECT_URI","DISCORD_GUILD_ID","DISCORD_ALLOWED_ROLE_ID","SESSION_SECRET")
        values=[os.environ.get(name,"").strip() for name in mapping]
        if not all(values):raise AuthError("Autenticação não configurada.",503)
        if len(values[-1])<32:raise AuthError("Proteção da sessão não configurada.",503)
        redirect=urlsplit(values[2])
        if redirect.scheme!="https" or not redirect.hostname or redirect.path!="/api/auth/callback" or redirect.query or redirect.fragment or redirect.username or redirect.password:
            raise AuthError("Endereço de retorno do Discord inválido.",503)
        if not all(values[i].isdigit() for i in (0,3,4)):raise AuthError("Identificadores do Discord inválidos.",503)
        limited=os.environ.get("DISCORD_LIMITED_ROLE_ID","").strip()
        if limited and (not limited.isdigit() or limited==values[4]):
            raise AuthError("ID do cargo FarmáciaHP inválido.",503)
        director=os.environ.get("DISCORD_DIRECTOR_ROLE_ID","").strip()
        directress=os.environ.get("DISCORD_DIRECTRESS_ROLE_ID","").strip()
        specialties=tuple((k,os.environ.get(env,"").strip()) for k,env in ENV_ROLES.items() if os.environ.get(env,"").strip())
        roles=[r for r in (values[4],limited,director,directress,*(r for _,r in specialties)) if r]
        if not all(r.isdigit() for r in roles) or len(set(roles))!=len(roles):
            raise AuthError("IDs dos cargos da direção inválidos ou duplicados.",503)
        return cls(*values,limited_role_id=limited,director_role_id=director,directress_role_id=directress,specialty_role_ids=specialties)

    @property
    def origin(self):
        p=urlsplit(self.redirect_uri);return f"{p.scheme}://{p.netloc}"

def cipher(config):
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(config.session_secret.encode()).digest()))

def seal(config,data):
    return cipher(config).encrypt(json.dumps(data,separators=(",",":")).encode()).decode()

def unseal(config,value,purpose,now=None):
    now=int(time.time()) if now is None else int(now)
    try:
        data=json.loads(cipher(config).decrypt(value.encode()))
        if not isinstance(data,dict) or data.get("purpose")!=purpose or not isinstance(data.get("expires"),int) or data["expires"]<=now:
            raise ValueError()
        return data
    except (InvalidToken,ValueError,TypeError,AttributeError):
        raise AuthError("Sessão expirada ou inválida.") from None

def read_cookie(header,name):
    try:
        cookies=SimpleCookie();cookies.load(header or "")
        return cookies[name].value if name in cookies else ""
    except Exception:return ""

def cookie(name,value,max_age=None):
    # Session persistence is set explicitly by session_cookie; OAuth state keeps its short lifetime.
    result=f"{name}={value}; Path=/; Secure; HttpOnly; SameSite=Lax"
    if max_age is not None:result+=f"; Max-Age={max_age}"
    return result

def cache_member(data,actor):
    # Only verified Discord membership is cached, never browser-submitted role data.
    # Compress the role list alone (the OAuth token is not part of the compression).
    roles=actor.get("_rh_roles")
    nick=actor.get("_rh_nickname")
    if not isinstance(roles,list) or any(not isinstance(r,str) for r in roles) or (nick is not None and not isinstance(nick,str)):
        data.pop("rh_roles_cache",None);data.pop("rh_nickname_cache",None)
        return
    data["rh_roles_cache"]=base64.urlsafe_b64encode(zlib.compress(json.dumps(roles,separators=(",",":")).encode())).decode()
    data["rh_nickname_cache"]=nick

def cached_member(data):
    if "rh_nickname_cache" not in data or "rh_roles_cache" not in data:return None
    try:
        roles=json.loads(zlib.decompress(base64.urlsafe_b64decode(data["rh_roles_cache"])).decode())
        nick=data["rh_nickname_cache"]
        if not isinstance(roles,list) or any(not isinstance(r,str) for r in roles) or (nick is not None and not isinstance(nick,str)):return None
        return {"_rh_nickname":nick,"_rh_roles":roles}
    except (ValueError,TypeError,zlib.error):return None

def session_cookie(config,data,now=None):
    now=int(time.time()) if now is None else int(now)
    max_age=max(0,min(SESSION_SECONDS,data["expires"]-now))
    # Do not make a browser reject login due to an unusually large guild role list.
    value=cookie(SESSION_COOKIE,seal(config,data),max_age)
    if len(value.encode())>3900:
        data=dict(data)
        data.pop("rh_roles_cache",None);data.pop("rh_nickname_cache",None)
        value=cookie(SESSION_COOKIE,seal(config,data),max_age)
    return value

def authorize(config,now=None):
    now=int(time.time()) if now is None else int(now)
    state=secrets.token_urlsafe(32)
    state_value=seal(config,{"purpose":"oauth_state","state":state,"expires":now+STATE_SECONDS})
    params={"client_id":config.client_id,"response_type":"code","redirect_uri":config.redirect_uri,"scope":"identify guilds.members.read","state":state}
    return "https://discord.com/oauth2/authorize?"+urlencode(params),cookie(STATE_COOKIE,state_value,STATE_SECONDS)

# Cooldowns are process-local; never reuse cached role authorization.
_discord_cooldowns={}

def _rate_delay(error):
    try:
        delay=float(error.headers.get("Retry-After",""))
        if math.isfinite(delay) and delay>=0:return max(1,math.ceil(delay))
    except (ValueError,TypeError,OverflowError):pass
    try:
        delay=float(json.loads(error.read(8192)).get("retry_after"))
        if math.isfinite(delay) and delay>=0:return max(1,math.ceil(delay))
    except (ValueError,TypeError,AttributeError,OverflowError,OSError):pass
    # A rate-limited proxy may omit Discord's retry header/body.
    return 300

def _rate_error(seconds):
    return AuthError(f"Discord limitou as solicitações. Aguarde {seconds} segundos antes de tentar novamente.",503,seconds)

def discord_json(path,token=None,form=None,opener=urlopen):
    now=time.monotonic()
    # Hash the identity for local bookkeeping; never print tokens or OAuth data.
    actor=hashlib.sha256(token.encode()).hexdigest() if token else "oauth"
    endpoint="oauth_token" if path=="/oauth2/token" else ("membership" if path.endswith("/member") else "identity")
    key=(actor,endpoint)
    global_key=("global","all")
    actor_key=(actor,"all")
    for k,until in list(_discord_cooldowns.items()):
        if until<=now:_discord_cooldowns.pop(k,None)
    wait=math.ceil(max(_discord_cooldowns.get(k,0) for k in (key,global_key,actor_key))-now)
    if wait>0:raise _rate_error(wait)
    headers={"Accept":"application/json","User-Agent":"HP-OASIS-RP/1.0"}
    data=None
    if token:headers["Authorization"]="Bearer "+token
    if form is not None:
        headers["Content-Type"]="application/x-www-form-urlencoded"
        data=urlencode(form).encode()
    req=Request(DISCORD+path,data=data,headers=headers,method="POST" if data is not None else "GET")
    try:
        with opener(req,timeout=10) as response:return json.loads(response.read())
    except HTTPError as e:
        if e.code==429:
            seconds=_rate_delay(e)
            scope=e.headers.get("X-RateLimit-Scope","")
            if scope=="global" or e.headers.get("X-RateLimit-Global","").lower()=="true":
                target=actor_key if token else global_key
            elif scope=="user":target=key
            else:target=global_key
            _discord_cooldowns[target]=max(_discord_cooldowns.get(target,0),time.monotonic()+seconds)
            print(f"Discord API - HTTP 429; endpoint={endpoint}; escopo={scope if scope in ('user','global','shared') else 'nao informado'}; retry_after={seconds}s",flush=True)
            raise _rate_error(seconds) from None
        print(f"Discord API - HTTP {e.code}; endpoint={endpoint}",flush=True)
        if e.code in (400,401,403,404):raise AuthError("Acesso ao Discord não autorizado.",403) from None
        raise AuthError("Discord indisponível temporariamente.",503) from None
    except (URLError,OSError,ValueError) as e:
        print(f"Discord API - Falha: {type(e).__name__}; endpoint={endpoint}",flush=True)
        raise AuthError("Discord indisponível temporariamente.",503) from None

def verify_membership(config,token,opener=urlopen):
    member=discord_json(f"/users/@me/guilds/{config.guild_id}/member",token=token,opener=opener)
    roles=member.get("roles",[])
    specialties=[k for k,r in config.specialty_role_ids if r in roles]
    if config.role_id in roles:access="admin"
    elif config.limited_role_id and config.limited_role_id in roles:access="pharmacy"
    elif set(specialties)&{"aero","soc"}:access="instructor"
    else:raise AuthError("Acesso restrito aos cargos autorizados do Hospital do Sul.",403)
    user=member.get("user") or discord_json("/users/@me",token=token,opener=opener)
    uid=str(user.get("id") or "")
    if not uid.isdigit():raise AuthError("Identificação do Discord inválida.")
    signature_roles=[]
    if access=="admin":
        if config.director_role_id and config.director_role_id in roles:signature_roles.append("director")
        if config.directress_role_id and config.directress_role_id in roles:signature_roles.append("directress")
    signature_roles.extend(specialties if access=="admin" else [k for k in specialties if k in ("aero","soc")])
    return {"discord_id":uid,"name":str(member.get("nick") or user.get("global_name") or user.get("username") or ({"admin":"AdministrativoHP","pharmacy":"FarmáciaHP","instructor":"Instrutor"}[access])),"access":access,"signature_roles":signature_roles,"rh_direction":bool((config.director_role_id and config.director_role_id in roles) or (config.directress_role_id and config.directress_role_id in roles)),"_rh_nickname":member.get("nick"),"_rh_roles":list(roles)}

def callback(config,params,cookie_header,opener=urlopen,now=None):
    clock_override=now
    now=int(time.time()) if now is None else int(now)
    state_cookie=unseal(config,read_cookie(cookie_header,STATE_COOKIE),"oauth_state",now)
    state=str(params.get("state") or "")
    if not state or not secrets.compare_digest(state,state_cookie["state"]):
        raise AuthError("Solicitação de login inválida.")
    if params.get("error") or not params.get("code"):
        raise AuthError("Login cancelado ou não autorizado.",403)
    oauth=discord_json("/oauth2/token",form={"client_id":config.client_id,"client_secret":config.client_secret,"grant_type":"authorization_code","code":params["code"],"redirect_uri":config.redirect_uri},opener=opener)
    token=oauth.get("access_token")
    if not token or oauth.get("token_type","").lower()!="bearer":raise AuthError("Discord não retornou uma sessão válida.")
    actor=verify_membership(config,token,opener)
    access_expires=now+int(oauth.get("expires_in",SESSION_SECONDS))
    refresh_token=oauth.get("refresh_token")
    if not isinstance(refresh_token,str) or not refresh_token or len(refresh_token)>2048:refresh_token=None
    expires=now+SESSION_SECONDS if refresh_token else min(now+SESSION_SECONDS,access_expires)
    checked_at=int(time.time()) if clock_override is None else now
    if access_expires<=checked_at or expires<=checked_at:raise AuthError("Sessão Discord expirada.")
    data={"purpose":"session","token":token,"discord_id":actor["discord_id"],"name":actor["name"],"expires":expires,"checked_at":checked_at,"guild_id":config.guild_id,"role_id":config.role_id,"limited_role_id":config.limited_role_id,"director_role_id":config.director_role_id,"directress_role_id":config.directress_role_id,"specialty_role_ids":dict(config.specialty_role_ids),"signature_roles":actor["signature_roles"],"rh_direction":actor["rh_direction"],"access":actor["access"]}
    if refresh_token:data.update(refresh_token=refresh_token,access_expires=access_expires)
    cache_member(data,actor)
    # Use the same verified membership response; no extra Discord request at login.
    from rh_identity import synchronize_login,check_functional_access
    check_functional_access(actor,sync_exonerated=True)
    synchronize_login(actor)
    return session_cookie(config,data,checked_at),cookie(STATE_COOKIE,"",0)

def renew_oauth(config,data,now,opener=urlopen,repo=None):
    """Single-use refresh token rotation, coordinated by the already-installed RPCs."""
    from supabase_repository import SupabaseRepository,RepositoryError
    original=data.get("refresh_token")
    if not isinstance(original,str) or not original:raise AuthError("Sessão expirada.")
    key=hashlib.sha256(original.encode()).hexdigest()
    try:repo=repo or SupabaseRepository()
    except RepositoryError:raise AuthError("Renovação temporariamente indisponível.",503,3) from None
    args={"p_chave":key,"p_token":str(uuid4())}
    try:claim=repo._request("rpc/hp_oauth_refresh_claim_v1",payload=args)
    except RepositoryError:raise AuthError("Renovação temporariamente indisponível.",503,3) from None
    if not isinstance(claim,dict):raise AuthError("Renovação temporariamente indisponível.",503,3)
    state=claim.get("estado")
    if state=="ocupado":raise AuthError("Renovação em andamento.",503,2)
    if state=="invalido":raise AuthError("Sessão expirada.")
    if state=="concluido":
        try:
            result=unseal(config,claim.get("resultado"),"oauth_refresh",now)
            if result.get("discord_id")!=data["discord_id"] or result.get("source_key")!=key:raise AuthError("Sessão inválida.")
        except AuthError:raise AuthError("Sessão expirada.") from None
    elif state=="reservado":
        def finish(outcome=None,retry=False):
            try:ok=repo._request("rpc/hp_oauth_refresh_finish_v1",payload={**args,"p_resultado":outcome,"p_retry":retry})
            except RepositoryError:raise AuthError("Renovação não confirmada. Aguarde.",503,3) from None
            if ok is not True:raise AuthError("Renovação não confirmada. Aguarde.",503,3)
        try:
            oauth=discord_json("/oauth2/token",form={"client_id":config.client_id,"client_secret":config.client_secret,"grant_type":"refresh_token","refresh_token":original},opener=opener)
        except AuthError as exc:
            # Retry only a clearly rate-limited request. A transport failure might have consumed the refresh token.
            finish(retry=exc.retry_after is not None)
            if exc.status==403:raise AuthError("Sessão Discord expirada.") from None
            raise
        try:
            access=oauth["access_token"];refresh=oauth["refresh_token"];life=int(oauth["expires_in"])
            if not isinstance(access,str) or not access or len(access)>2048 or not isinstance(refresh,str) or not refresh or len(refresh)>2048 or oauth.get("token_type","").lower()!="bearer" or not 0<life<=90*86400:raise ValueError()
            result={"purpose":"oauth_refresh","discord_id":data["discord_id"],"source_key":key,"token":access,"refresh_token":refresh,"access_expires":now+life,"expires":now+SESSION_SECONDS}
            encrypted=seal(config,result)
            if len(encrypted)>8192:raise ValueError()
        except (KeyError,ValueError,TypeError,AttributeError):
            finish();raise AuthError("Discord não retornou uma renovação válida.") from None
        finish(encrypted)
    else:raise AuthError("Renovação temporariamente indisponível.",503,3)
    if not isinstance(result.get("token"),str) or not isinstance(result.get("refresh_token"),str) or type(result.get("access_expires")) is not int or result["access_expires"]<=now:
        raise AuthError("Sessão expirada.")
    data.update({k:result[k] for k in ("token","refresh_token","access_expires","expires")})
    data["checked_at"]=0
    data.pop("rh_roles_cache",None);data.pop("rh_nickname_cache",None)
    return data

def session(config,cookie_header,opener=urlopen,now=None,recheck=True,renew=None,include_member=False,force_recheck=False):
    clock_override=now
    now=int(time.time()) if now is None else int(now)
    data=unseal(config,read_cookie(cookie_header,SESSION_COOKIE),"session",now)
    if data.get("refresh_token") and type(data.get("access_expires")) is int and now+60>=data["access_expires"]:
        data=renew_oauth(config,data,now,opener)
        force_recheck=True
    checked=data.get("checked_at")
    fresh=(not force_recheck and type(checked) is int and 0<=now-checked<ROLE_CHECK_SECONDS
           and data.get("guild_id")==config.guild_id and data.get("role_id")==config.role_id
           and data.get("limited_role_id")==config.limited_role_id
           and data.get("director_role_id")==config.director_role_id
           and data.get("directress_role_id")==config.directress_role_id
           and data.get("specialty_role_ids",{})==dict(config.specialty_role_ids)
           and isinstance(data.get("signature_roles"),list)
           and all(r in ("director","directress",*dict(config.specialty_role_ids)) for r in data["signature_roles"])
           and (data.get("access")=="admin" or all(r in ("aero","soc") for r in data["signature_roles"]))
           and data.get("access") in ("admin","pharmacy","instructor")
           and (data.get("access")!="instructor" or bool(set(data["signature_roles"])&{"aero","soc"}))
           and (data.get("access")!="pharmacy" or bool(config.limited_role_id)))
    actor={"discord_id":data["discord_id"],"name":data["name"],"access":data.get("access"),"signature_roles":data.get("signature_roles",[]),"rh_direction":data.get("rh_direction") is True or bool(set(data.get("signature_roles",[]))&{"director","directress"})}
    member=cached_member(data) if fresh and include_member else None
    if not fresh or (include_member and member is None):
        # Fail closed on an expired authorization: only Discord can renew it.
        actor=verify_membership(config,data["token"],opener)
        if actor["discord_id"]!=data["discord_id"]:raise AuthError("Sessão inválida.")
        checked=int(time.time()) if clock_override is None else now
        if checked>=data["expires"]:raise AuthError("Sessão expirada ou inválida.")
        data.update(name=actor["name"],checked_at=checked,guild_id=config.guild_id,role_id=config.role_id,limited_role_id=config.limited_role_id,director_role_id=config.director_role_id,directress_role_id=config.directress_role_id,specialty_role_ids=dict(config.specialty_role_ids),signature_roles=actor["signature_roles"],rh_direction=actor["rh_direction"],access=actor["access"])
        cache_member(data,actor)
        # Renew the signed/encrypted authorization proof, not the session lifetime.
        if renew is not None:renew(session_cookie(config,data,checked))
    elif include_member:
        actor.update(member)
    # Only RH server-side callers may read the verified member details (up to five minutes old).
    # The regular session endpoint must never expose the raw role identifiers.
    if not include_member:
        actor={k:v for k,v in actor.items() if k not in ("_rh_nickname","_rh_roles")}
    return {**actor,"expires":data["expires"]}
