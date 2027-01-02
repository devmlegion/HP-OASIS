"""Backend-only, opt-in routing for grouped course announcements.
No automatic fallback to the individual sender on errors or during cutover.
"""
import hashlib,json
from uuid import uuid4
from discord_documents import webhook_url,DeliveryError
from supabase_repository import RepositoryError
from rh_patient_grouped import snowflake
from rh_patient_grouped_delivery import safe_open
from rh_course_grouped_delivery import prepared,send,NotSent,Uncertain
from rh_course_grouped import ENABLED
from rh_courses import identifier,instant,course_history

def state(repo,rows):
    ids=[identifier(r["id"]) for r in rows if r.get("discord_canal_separado")]
    if not ids:return "individual",{}
    if len(set(ids))!=len(ids) or len(ids)>100: raise RepositoryError("Consulta de publicação inválida.")
    data=repo._request("rpc/hp_curso_agrupado_estado_v1",payload={"p_ids":ids})
    if not isinstance(data,dict) or data.get("modo") not in ("individual","migracao","agrupado") or not isinstance(data.get("registros"),list):
        raise RepositoryError("Controle de publicações indisponível.")
    found={}
    originals={r["id"]:r for r in rows}
    for r in data["registros"]:
        key=r.get("id")
        if key not in ids or key in found or r.get("funcionario_discord_id")!=originals[key]["funcionario_discord_id"] or type(r.get("incerto")) is not bool:
            raise RepositoryError("Vínculos de publicação divergentes.")
        if r.get("mensagem_id") and not snowflake(r["mensagem_id"]):raise RepositoryError("Mensagem divergente.")
        found[key]=r
    if set(found)!=set(ids):raise RepositoryError("Vínculos de publicação incompletos.")
    return data["modo"],found

def overlay_rows(repo,rows,*,enabled=None):
    """Projection for existing UI, never written back to the requests table."""
    if enabled is None:enabled=ENABLED
    if not enabled:return rows
    mode,values=state(repo,rows)
    if mode=="individual":return rows
    result=[]
    for row in rows:
        r=values.get(row["id"])
        if r is None:
            result.append(row);continue
        # While migration is in progress, preserve the prior published indication
        # for untouched rows. In definitive mode, only grouped receipts count.
        if mode=="migracao" and not r["mensagem_id"] and not r["incerto"]:
            result.append(row);continue
        same=instant(r["revisao"])==instant(row["atualizado_em"])
        result.append({**row,"discord_mensagem_id":r["mensagem_id"],
            "discord_publicado_em":r["confirmado_em"] if same else None,
            "discord_entrega_incerta":r["incerto"]})
    return result

def receipt(repo,uid,token,outcome,mid,event):
    value=repo._request("rpc/hp_curso_agrupado_receber_v1",payload={"p_func":uid,"p_token":token,"p_resultado":outcome,"p_msg":mid,"p_evento":event})
    if not isinstance(value,dict) or value.get("estado")!=outcome or (outcome=="confirmado" and value.get("mensagem_id")!=mid):
        raise RepositoryError("Recibo do agrupamento não confirmado.")
    return value

def deliver_group(repo,row,*,opener=safe_open,history=course_history,visual=None,expected_message_id=None):
    """Called only with a server-authorized row; migration authorization is separate."""
    uid=row["funcionario_discord_id"]; key=identifier(row["id"]); token=str(uuid4())
    if row.get("discord_canal_separado") is not True:raise PermissionError("Canal histórico não agrupável.")
    try:url=webhook_url("SOLICITACOES_CURSOS")
    except DeliveryError:return row,"Registro salvo. Configure o webhook das solicitações."
    try:job=repo._request("rpc/hp_curso_agrupado_reservar_v1",payload={"p_func":uid,"p_id":key,"p_token":token})
    except (RepositoryError,PermissionError):return row,"Registro salvo. Não foi possível confirmar a reserva."
    if not isinstance(job,dict):return row,"Registro salvo. Controle de publicação indisponível."
    if job.get("estado")=="confirmado":
        try:return overlay_rows(repo,[row],enabled=True)[0],"Comunicado publicado no Discord."
        except RepositoryError:return row,"Registro salvo. Confira a publicação."
    if job.get("estado")!="reservado":
        return row,"Registro salvo. Publicação aguardando conferência ou atualização em andamento."
    if job.get("token")!=token or job.get("funcionario_discord_id")!=uid or job.get("solicitacao_id")!=key:
        return row,"Registro salvo. Reserva divergente; solicite conferência ao RH."
    if expected_message_id is not None and (not snowflake(expected_message_id) or job.get("mensagem_anterior")!=expected_message_id):
        # A newly allocated empty page must never be POSTed by an existing-only operation.
        try:receipt(repo,uid,token,"nao_enviado",None,None)
        except (RepositoryError,PermissionError,ValueError,KeyError):pass
        return row,"Registro salvo. Agrupamento original divergente; nenhum envio realizado."
    event=None; mid=None; outcome="nao_enviado"; planned=False
    try:
        event=history(repo,job["snapshot"])
        payload,previous=prepared(job,event,visual=visual)
        digest=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        # Persist before the first possible HTTP write. No retry after ambiguous
        # DB prepare result; the durable token will hold the employee.
        planned=True
        response=repo._request("rpc/hp_curso_agrupado_preparar_v1",payload={"p_func":uid,"p_token":token,"p_evento":event,"p_hash":digest})
        if not isinstance(response,dict) or response.get("estado")!="enviando" or response.get("token")!=token:
            raise RepositoryError("Reserva não confirmada.")
        try:
            mid=send(url,job["mensagem_anterior"],payload,previous,opener=opener)
            outcome="confirmado"
        except NotSent:outcome="nao_enviado"
        except Uncertain:outcome="incerto"
    except Exception:
        if planned:
            # A lost prepare acknowledgment is not safe to release blindly.
            return {**row,"discord_entrega_incerta":True},"Registro salvo. Controle de publicação necessita conferência."
    try:
        value=receipt(repo,uid,token,outcome,mid,event)
        if outcome=="confirmado":
            current=overlay_rows(repo,[row],enabled=True)[0]
            # Never report success for a stale row whose newer revision was not sent.
            if current.get("discord_publicado_em"):return current,"Comunicado publicado no Discord."
            return current,"Registro salvo. A solicitação avançou durante a publicação; aguarda atualização."
        if outcome=="incerto":
            return {**row,"discord_entrega_incerta":True},"Entrega não confirmada. Solicite conferência ao RH; não será criada outra mensagem."
        return row,"Registro salvo. Publicação pendente; tente novamente pelo histórico."
    except (RepositoryError,PermissionError,ValueError,KeyError):
        return {**row,"discord_entrega_incerta":True},"Registro salvo. Não foi possível confirmar a entrega. Confira com o RH."

def route(repo,row,*,existing_only=False,enabled=None,deliver=deliver_group):
    """None means ONLY the original writer may be used; other values never fall back."""
    if enabled is None:enabled=ENABLED
    if not enabled or not row.get("discord_canal_separado"):return None
    try:mode,values=state(repo,[row])
    except (RepositoryError,PermissionError,ValueError,KeyError):
        return row,"Registro salvo. Controle de publicações indisponível."
    if mode=="individual":return None
    if mode=="migracao":return row,"Registro salvo. Publicação aguardando conclusão da migração."
    if existing_only and not values[row["id"]].get("mensagem_id"):
        return row,"Registro salvo. Não há comunicado agrupado para atualizar."
    return deliver(repo,row)
