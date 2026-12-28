"""Serialize functional movement webhook creation. An ambiguous first POST is never retried blindly."""
import json,re
from urllib.error import HTTPError,URLError
from urllib.parse import urlsplit,urlunsplit
from urllib.request import Request,urlopen
from uuid import uuid4
from discord_documents import webhook_url,DeliveryError,COMPONENTS_V2,prepare_text_publication,text_components_acknowledged
from supabase_repository import RepositoryError

def publish(row, payload, opener=urlopen, url=None):
    """Return Discord's acknowledged message ID, preserving the original channel message."""
    parts=urlsplit(url or webhook_url("RH_FUNCIONAL"))
    mid=row.get("discord_mensagem_id")
    if mid and not re.fullmatch(r"[0-9]{17,20}",str(mid)):
        raise DeliveryError("Identificador de mensagem inválido.")
    dest=urlunsplit((parts.scheme,parts.netloc,parts.path.rstrip("/")+(f"/messages/{mid}" if mid else ""),"wait=true" if not mid else "",""))
    dest,payload=prepare_text_publication(dest,mid,payload,opener,footer_before_divider=True)
    req=Request(dest,data=json.dumps(payload,ensure_ascii=False).encode(),
        headers={"Content-Type":"application/json","User-Agent":"HP-OASIS-RP/1.0"},
        method="PATCH" if mid else "POST")
    with opener(req,timeout=8) as response:
        result=json.loads(response.read())
    new_id=str(result.get("id","")) if isinstance(result,dict) else ""
    if not re.fullmatch(r"[0-9]{17,20}",new_id) or (mid and new_id!=str(mid)):
        raise ValueError("Discord did not acknowledge message")
    if payload.get("flags",0)&COMPONENTS_V2 and not text_components_acknowledged(result,payload):
        raise ValueError("Discord did not acknowledge text layout")
    return new_id

def deliver(repo,row,embed,publisher=publish):
    """Best effort delivery, without undoing a committed RH operation."""
    if row.get("tipo")=="alteracao_funcao":
        return row,"Alteração de função registrada no histórico, sem comunicado de promoção."
    uid=row["funcionario_discord_id"]
    args={"p_id":row["id"],"p_func":uid}
    token=str(uuid4())
    if row.get("discord_publicado_em"):
        return row,"Comunicado publicado no Discord."
    if row.get("discord_entrega_incerta"):
        return row,"Entrega anterior não confirmada. Solicite conferência ao RH; não será criada outra mensagem."
    # Check local configuration before claiming the record.
    if publisher is publish:
        try:webhook_url("RH_FUNCIONAL")
        except DeliveryError:return row,"Registro salvo. Configure o webhook de movimentações e tente publicar novamente."
    try:
        claimed=repo._request("rpc/hp_rh_movimentacao_claim",payload={**args,"p_token":token})
    except RepositoryError:
        return row,"Registro salvo. Não foi possível iniciar a publicação."
    if not isinstance(claimed,list) or len(claimed)!=1:
        return row,"Registro salvo. A publicação já está em andamento ou necessita de conferência."
    snapshot=claimed[0]
    if snapshot.get("id")!=row["id"] or snapshot.get("funcionario_discord_id")!=uid or snapshot.get("discord_envio_token")!=token:
        return row,"Registro salvo. Não foi possível confirmar o controle da publicação."
    mid=None; uncertain=False
    try:
        mid=publisher(snapshot,embed(snapshot))
    except HTTPError as exc:
        # A rejection in the 4xx range did not create a message; retry is OK.
        uncertain=not snapshot.get("discord_mensagem_id") and not (400<=exc.code<500)
    except DeliveryError:
        pass
    except Exception:
        # DNS, timeouts, bad JSON, or an unknown response after the POST.
        uncertain=not bool(snapshot.get("discord_mensagem_id"))
    try:
        confirmed=repo._request("rpc/hp_rh_movimentacao_entrega",payload={
            **args,"p_token":token,"p_revisao":snapshot["situacao_discord"],"p_msg":mid,"p_incerto":uncertain})
    except (RepositoryError,KeyError):
        return {**row,"discord_entrega_incerta":not bool(snapshot.get("discord_mensagem_id"))},"Registro salvo. Não foi possível confirmar a entrega. Confira com o RH."
    if not isinstance(confirmed,list) or len(confirmed)!=1 or confirmed[0].get("id")!=row["id"]:
        return row,"Registro salvo. Não foi possível confirmar a entrega."
    final=confirmed[0]
    if final.get("discord_publicado_em"):
        return final,"Comunicado publicado no Discord."
    if final.get("discord_entrega_incerta"):
        return final,"Entrega não confirmada. Solicite conferência ao RH para evitar duplicidade."
    return final,"Registro salvo. Publicação pendente; tente novamente pelo histórico."
