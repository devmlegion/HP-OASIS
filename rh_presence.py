"""Short-lived panel presence, independent of attendance or financial records."""
import os
from datetime import datetime,timezone
import re,time
from urllib.request import urlopen
from discord_auth import seal,unseal,AuthError
from rh_identity import synchronize,public_identity,ROLE_NAMES
from supabase_repository import SupabaseRepository,RepositoryError
from rh_notifications import consult,acknowledge
from rh_admissions import consult as consult_admissions
from rh_progression import consult as consult_progression

def identity(actor):
    uid=actor.get("discord_id")
    expires=actor.get("expires")
    if not isinstance(uid,str) or not re.fullmatch(r"[0-9]{17,20}",uid):
        raise PermissionError("Identidade funcional inválida.")
    if type(expires) is not int or expires<=time.time():
        raise AuthError("Sessão expirada.")
    return uid,expires

def grant(config,actor):
    uid,expires=identity(actor)
    end=min(expires,int(time.time())+300)
    return {"ticket":seal(config,{"purpose":"rh_presence_board","discord_id":uid,"expires":end,
        "session_expires":expires,"guild_id":config.guild_id}),"expires":end}

def authorize(config,actor,repo=None):
    repo=repo or SupabaseRepository()
    result=public_identity(synchronize(actor,repo),actor)
    if not result["permissoes"]["gestao_rh"]:raise PermissionError("Consulta exclusiva do RH e da direção.")
    return grant(config,actor)

def presence_action(config,payload,actor,repo=None):
    uid,expires=identity(actor)
    action=payload.get("action")
    if action=="notifications_list" and set(payload)<={"action","offset","kind","course","group","destination"}:
        return consult(repo or SupabaseRepository(),actor,payload.get("offset",0),kind=payload.get("kind","all"),course=payload.get("course",""),group=payload.get("group","todos"),destination=payload.get("destination","all"))
    if action=="notifications_ack" and set(payload)=={"action","id"}:
        return acknowledge(repo or SupabaseRepository(),actor,payload["id"])
    if action=="heartbeat" and set(payload)<={"action","notifications","admissions"} and all(payload[k] is True for k in ("notifications","admissions") if k in payload):
        provided_repo=repo
        repo=repo or SupabaseRepository()
        result=True if (os.environ.get("VERCEL_ENV")=="preview" or os.environ.get("HP_HOMOLOGACAO")=="1") else repo._request("rpc/hp_rh_presenca_sinal",payload={"p_func":uid,
            "p_sessao_expira":datetime.fromtimestamp(min(expires,int(time.time())+300),timezone.utc).isoformat()})
        if type(result) is not bool:raise RepositoryError("Não foi possível confirmar a presença.")
        response={"ok":result}
        if payload.get("notifications") is True:
            try:
                notification_repo=provided_repo or SupabaseRepository(opener=lambda req,timeout:urlopen(req,timeout=min(timeout,4)))
                response["notifications"]=consult(notification_repo,actor)
            except RepositoryError:
                # Presence remains independent of a temporary notification error.
                pass
        if payload.get("admissions") is True:
            try:
                admission_repo=provided_repo or SupabaseRepository(opener=lambda req,timeout:urlopen(req,timeout=min(timeout,4)))
                response["admissions_pending"]=consult_admissions(admission_repo,actor)["pendentes"]
            except RepositoryError:
                # No details or errors about restricted evaluations on general heartbeat.
                response["admissions_pending"]=0
            try:
                progression_repo=provided_repo or SupabaseRepository(opener=lambda req,timeout:urlopen(req,timeout=min(timeout,4)))
                response["progression_pending"]=consult_progression(progression_repo,actor)["pendentes"]
            except RepositoryError:pass
            if actor.get("rh_direction") is True:
                try:
                    pending=repo._request("rpc/hp_atendimento_pendentes_v1",payload={"p_func":uid,"p_acao":"contar"})
                    if isinstance(pending,dict) and type(pending.get("total")) is int:
                        response["clinical_pending"]=pending["total"]
                except RepositoryError:pass
        return response
    if action!="snapshot" or set(payload)!={"action","ticket"}:
        raise ValueError("Operação de presença inválida.")
    ticket=payload["ticket"]
    if not isinstance(ticket,str) or len(ticket)>4096:raise ValueError("Consulta de presença inválida.")
    try:proof=unseal(config,ticket,"rh_presence_board")
    except AuthError:raise PermissionError("Reabra o quadro para atualizar a autorização.") from None
    if proof.get("discord_id")!=uid or proof.get("session_expires")!=expires or proof.get("guild_id")!=config.guild_id:
        raise PermissionError("Consulta de presença não autorizada.")
    repo=repo or SupabaseRepository()
    result=repo._request("rpc/hp_rh_presenca_quadro",payload={"p_solicitante":uid})
    if not isinstance(result,dict) or type(result.get("online")) is not int or not isinstance(result.get("funcionarios"),list):
        raise RepositoryError("Presença temporariamente indisponível.")
    people=[]
    for row in result["funcionarios"]:
        if not isinstance(row,dict) or row.get("cargo_codigo") not in ROLE_NAMES or not isinstance(row.get("nome"),str):
            raise RepositoryError("Lista de presença inconsistente.")
        city=str(row.get("id_cidade",""))
        if not re.fullmatch(r"[0-9]{1,30}",city):raise RepositoryError("Lista de presença inconsistente.")
        people.append({"nome":row["nome"],"id_cidade":city,"cargo":ROLE_NAMES[row["cargo_codigo"]]})
    if len(people)!=result["online"]:raise RepositoryError("Lista de presença inconsistente.")
    return {"online":len(people),"funcionarios":people}
