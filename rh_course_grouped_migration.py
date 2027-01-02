"""Director-only temporary migration UI backend. No legacy message deletion.
Database rows are the source, not arbitrary pasted links. Disabled by default.
"""
import os,hashlib,json,re
from urllib.parse import urlsplit,urlunsplit
from urllib.request import Request
from rh_discord_config import permitted
from supabase_repository import SupabaseRepository,RepositoryError
from rh_course_grouped_flow import state,deliver_group
from rh_course_grouped import ENABLED as GROUPED_ENABLED
from rh_course_grouped_delivery import GUILD,CHANNEL,prepared,acknowledged
from rh_patient_grouped_delivery import safe_open,decode_response
from rh_courses import SELECT,ALL_COURSES,STATES,identifier,instant,course_history,IMPORT_REGULARIZATIONS
from rh_course_grouped import render_payload
from discord_documents import webhook_url
from rh_patient_grouped import snowflake

MIGRATION_ENABLED=True

def enabled():
    return GROUPED_ENABLED and MIGRATION_ENABLED and os.environ.get("HP_COURSE_GROUPED_MIGRATION")=="1" and os.environ.get("VERCEL_ENV")!="preview" and os.environ.get("HP_HOMOLOGACAO")!="1"

def require_director(actor,repo):
    if not enabled() or not permitted(actor):raise PermissionError("Migração exclusiva do Diretor.")
    rows=repo._request("rh_funcionarios",{"discord_id":"eq."+actor["discord_id"],"select":"discord_id,cargo_codigo,situacao","limit":2})
    if not isinstance(rows,list) or len(rows)!=1 or rows[0]!={"discord_id":actor["discord_id"],"cargo_codigo":"diretor","situacao":"ativo"}:
        raise PermissionError("Migração exclusiva do Diretor ativo.")

def inventory(repo):
    rows=[]
    for offset in range(0,5000,100):
        page=repo._request("rh_solicitacoes_cursos",{"discord_canal_separado":"eq.true","select":SELECT,"order":"registrado_em.asc,id.asc","offset":offset,"limit":100})
        if not isinstance(page,list) or len(page)>100:raise RepositoryError("Inventário indisponível.")
        rows.extend(page)
        if len(page)<100:break
    else:raise RepositoryError("Inventário excedeu o limite. Nenhum envio realizado.")
    if len({identifier(r["id"]) for r in rows})!=len(rows):raise RepositoryError("Inventário alterado. Atualize a consulta.")
    from rh_course_expiry import pending_ids
    expirations=set(pending_ids(repo))
    mode=None; output=[]
    for off in range(0,len(rows),100):
        batch=rows[off:off+100]; phase,records=state(repo,batch)
        if mode is not None and mode!=phase:raise RepositoryError("Fase alterada. Atualize a consulta.")
        mode=phase
        for r in batch:
            x=records[r["id"]]
            same=instant(x["revisao"])==instant(r["atualizado_em"])
            if r["curso_codigo"] not in ALL_COURSES or r["situacao"] not in STATES:raise RepositoryError("Curso divergente.")
            output.append(dict(id=r["id"],funcionario_discord_id=r["funcionario_discord_id"],nome=r["funcionario_nome"],
                cidade=r["funcionario_id_cidade"],curso=ALL_COURSES[r["curso_codigo"]][0],situacao=STATES[r["situacao"]],
                data=r["registrado_em"],revisao=r["atualizado_em"],original=r["discord_mensagem_id"],agrupada=x["mensagem_id"],
                cancelamento_automatico=r["id"] in expirations and r["situacao"]=="cancelado",
                regularizacao_importada=bool(r["id"] in IMPORT_REGULARIZATIONS and r["situacao"]=="aprovado"
                    and x["mensagem_id"]==IMPORT_REGULARIZATIONS[r["id"]][2]),
                confirmado=bool(same and x["confirmado_em"]),incerto=x["incerto"],reserva_estado=x.get("reserva_estado"),
                reserva_solicitacao=x.get("reserva_solicitacao")))
    if mode is None:
        status=repo._request("rpc/hp_curso_agrupado_estado_v1",payload={"p_ids":[]})
        mode=status["modo"]
    return {"modo":mode,"solicitacoes":output,"total":len(output),"funcionarios":len({r["funcionario_discord_id"] for r in output})}

def reconcile(repo,actor,request_id,mid,*,opener=safe_open,visual=None):
    if not snowflake(mid):raise ValueError("Informe o ID da mensagem agrupada.")
    job=repo._request("rpc/hp_curso_agrupado_conferencia_v1",payload={"p_diretor":actor["discord_id"],"p_id":request_id})
    if job.get("solicitacao_id")!=request_id or job.get("estado") not in ("incerto","enviando") or not job.get("plano_hash"):
        raise ValueError("Nenhum envio incerto a conferir.")
    if job["mensagem_anterior"] and job["mensagem_anterior"]!=mid:raise ValueError("Informe a mensagem agrupada existente.")
    payload,_=prepared({**job,"estado":"reservado"},job.get("evento"),visual=visual)
    digest=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if digest!=job["plano_hash"]:raise ValueError("Plano original divergente. Nenhuma liberação realizada.")
    url=urlsplit(webhook_url("SOLICITACOES_CURSOS"))
    m=re.fullmatch(r"/api(?:/v[0-9]+)?/webhooks/([1-9][0-9]{16,19})/[A-Za-z0-9_-]+/?",url.path)
    if not m:raise ValueError("Webhook inválido.")
    base=urlunsplit((url.scheme,url.netloc,url.path.rstrip("/"),"",""))
    headers={"User-Agent":"HP-OASIS-RP/1.0"}
    info=decode_response(opener,Request(base,headers=headers),10)
    if (info.get("id"),info.get("guild_id"),info.get("channel_id"))!=(m.group(1),GUILD,CHANNEL):
        raise ValueError("Canal divergente.")
    message=decode_response(opener,Request(base+"/messages/"+mid,headers=headers),10)
    if not acknowledged(message,payload,m.group(1),mid):raise ValueError("Conteúdo não corresponde ao envio reservado. Nada foi liberado.")
    result=repo._request("rpc/hp_curso_agrupado_conciliar_v1",payload={"p_diretor":actor["discord_id"],"p_token":job["token"],"p_msg":mid,"p_hash":digest})
    if result.get("estado")!="confirmado" or result.get("mensagem_id")!=mid:raise RepositoryError("Conferência não confirmada.")
    return {"ok":True,"message":"Publicação confirmada sem novo envio."}

def action(payload,actor,repo=None,*,opener=safe_open):
    repo=repo or SupabaseRepository()
    require_director(actor,repo)
    op=payload.get("action")
    if op=="course_grouped_migration_list" and set(payload)=={"action"}:return inventory(repo)
    if op=="course_grouped_migration_cleanup_list" and set(payload)=={"action"}:
        from rh_course_grouped_cleanup import summary
        return summary(repo,actor)
    if op=="course_grouped_migration_cleanup_step" and set(payload)=={"action","conferido"} and payload["conferido"] is True:
        from rh_course_grouped_cleanup import step
        return step(repo,actor,opener=opener)

    if op in ("course_grouped_migration_start","course_grouped_migration_finish") and set(payload)=={"action","conferido"} and payload["conferido"] is True:
        mode="migracao" if op.endswith("_start") else "agrupado"
        result=repo._request("rpc/hp_curso_agrupado_fase_v1",payload={"p_diretor":actor["discord_id"],"p_modo":mode})
        if result.get("modo")!=mode:raise RepositoryError("Fase não confirmada.")
        return {"ok":True,"modo":mode,"message":"Fase de publicação atualizada."}
    if op=="course_grouped_migration_check" and set(payload)=={"action","id"}:
        key=identifier(payload["id"])
        rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+key,"discord_canal_separado":"eq.true","select":SELECT,"limit":1})
        if not isinstance(rows,list) or len(rows)!=1 or rows[0]["id"]!=key:raise ValueError("Solicitação não localizada.")
        r=rows[0]
        event=course_history(repo,r)
        render_payload([(r,event)],r["funcionario_discord_id"])
        return {"ok":True,"id":key,"revisao":r["atualizado_em"],"historico_identificado":bool(event or r["situacao"]=="pendente")}
    if op=="course_grouped_migration_publish" and set(payload)=={"action","id","conferido"} and payload["conferido"] is True:
        key=identifier(payload["id"])
        rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+key,"discord_canal_separado":"eq.true","select":SELECT,"limit":1})
        if not isinstance(rows,list) or len(rows)!=1 or rows[0]["id"]!=key:raise ValueError("Solicitação não localizada.")
        r=rows[0];mode,_=state(repo,[r])
        if mode!="migracao":raise PermissionError("Inicie a migração antes de publicar.")
        updated,msg=deliver_group(repo,r,opener=opener)
        # Re-read confirmed grouped receipt; do not trust a legacy timestamp.
        mode,records=state(repo,[r]);x=records[key]
        done=bool(x["confirmado_em"] and instant(x["revisao"])==instant(r["atualizado_em"]) and not x["incerto"])
        return {"ok":done,"message":msg,"mensagem_id":x["mensagem_id"]}
    if op=="course_grouped_migration_expiry_publish" and set(payload)=={"action","id","conferido"} and payload["conferido"] is True:
        from rh_course_expiry import publish_expiry
        return publish_expiry(repo,identifier(payload["id"]),opener=opener)
    if op=="course_grouped_migration_regularize_publish" and set(payload)=={"action","id","conferido"} and payload["conferido"] is True:
        key=identifier(payload["id"])
        expected=IMPORT_REGULARIZATIONS.get(key)
        if not expected:raise PermissionError("Regularização não autorizada.")
        audit=repo._request("rpc/hp_rh_regularizacao_importada_alvo_v1",payload={"p_diretor":actor["discord_id"],"p_id":key})
        if audit!={"id":key,"agrupamento":expected[2],"certificado":expected[1]}:
            raise RepositoryError("Regularização divergente.")
        rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+key,"discord_canal_separado":"eq.true","select":SELECT,"limit":1})
        if not isinstance(rows,list) or len(rows)!=1 or rows[0]["id"]!=key:
            raise ValueError("Solicitação não localizada.")
        r=rows[0];mode,records=state(repo,[r]);x=records[key]
        if (mode!="agrupado" or x["mensagem_id"]!=expected[2] or x["incerto"] or x.get("reserva_estado")
                or r["situacao"]!="aprovado" or r["curso_codigo"]!="socorrista"
                or r.get("discord_certificado_mensagem_id")!=expected[1]):
            raise PermissionError("Agrupamento ou certificado divergente. Nenhum envio realizado.")
        event=course_history(repo,r)
        if not event or not event.get("dados_novos",{}).get("regularizacao_certificado_importado"):
            raise RepositoryError("Histórico da regularização não confirmado.")
        _,message=deliver_group(repo,r,opener=opener)
        mode,records=state(repo,[r]);x=records[key]
        done=bool(mode=="agrupado" and x["mensagem_id"]==expected[2] and x["confirmado_em"]
                  and instant(x["revisao"])==instant(r["atualizado_em"]) and not x["incerto"])
        return {"ok":done,"message":message,"mensagem_id":x["mensagem_id"]}
    if op=="course_grouped_migration_reconcile" and set(payload)=={"action","id","mensagem","conferido"} and payload["conferido"] is True:
        return reconcile(repo,actor,identifier(payload["id"]),payload["mensagem"],opener=opener)
    if op=="course_grouped_migration_release" and set(payload)=={"action","id","conferido"} and payload["conferido"] is True:
        result=repo._request("rpc/hp_curso_agrupado_liberar_v1",payload={"p_diretor":actor["discord_id"],"p_id":identifier(payload["id"])})
        if result.get("estado")!="liberado":raise RepositoryError("Reserva não liberada.")
        return {"ok":True,"message":"Reserva anterior ao envio liberada."}
    raise ValueError("Operação de migração inválida.")
