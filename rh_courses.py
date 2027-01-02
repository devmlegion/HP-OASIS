"""Employee training requests using the already approved RH database functions."""
from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import UUID
import re

from rh_identity import synchronize,public_identity
from rh_specializations import (assessment_policy, SPECIALIZATIONS, refresh_permissions, assessment_view, mutate, SPECIALIZATION_FIELDS, instructor_options)
from supabase_repository import CourseScheduleConflict, SupabaseRepository,RepositoryError
from discord_documents import _plain_text,webhook_url,DeliveryError,DOCUMENT_COLOR,document_components,message_content
from rh_course_delivery import deliver,publish,deliver_certificate
from specialty_fonts import course_fonts,personal_course_fonts
from training_documents import render_certificate
from rh_course_finalization import finalized,finish

TZ=ZoneInfo("America/Sao_Paulo")
COURSES={"aeromedico":("Formação de Aeromédico","AEROMEDICO"),"socorrista":("Formação de Socorrista","SOCORRISTA"),"gam":("Formação no GAM","GAM")}
ALL_COURSES={**COURSES, **{k:(v[0],k.upper()) for k,v in SPECIALIZATIONS.items()}}
SELECT="id,funcionario_discord_id,funcionario_nome,funcionario_id_cidade,funcionario_cargo,curso_codigo,pretendido_em,agendado_em,proposto_em,situacao,instrutor_discord_id,instrutor_nome,observacao,finalizado_em,certificado_emitido_em,certificado_fonte,discord_mensagem_id,discord_publicado_em,discord_envio_token,discord_entrega_incerta,discord_canal_separado,discord_certificado_mensagem_id,discord_certificado_publicado_em,discord_certificado_envio_token,discord_certificado_entrega_incerta,registrado_em,atualizado_em"
EFFECTIVE="rh_solicitacoes_cursos_efetivas"
EF_SELECT=SELECT+",situacao_efetiva,instrutor_efetivo,data_conclusao,certificado_situacao,certificado_publicado_em,regularizada_por_certificado"
STATES={"pendente":"Pendente","agendado":"Agendado","reagendamento":"Reagendamento proposto","aprovado":"Aprovado","reprovado":"Reprovado","recusado":"Recusado","cancelado":"Cancelado"}
PAGE=20

def local_datetime(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}",value):
        raise ValueError("Informe a data e o horário.")
    try:return datetime.fromisoformat(value).replace(tzinfo=TZ)
    except ValueError:raise ValueError("Data ou horário inválido.") from None

def identifier(value):
    try:return str(UUID(str(value)))
    except (ValueError,TypeError,AttributeError):raise ValueError("Identificador da solicitação inválido.") from None

def single(value,uid):
    if isinstance(value,list):value=value[0] if len(value)==1 else None
    if not isinstance(value,dict) or value.get("funcionario_discord_id")!=uid:
        raise RepositoryError("Não foi possível confirmar a solicitação.")
    return value

def instant(value):
    if not value:return None
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.tzinfo is None:raise RepositoryError("Data do curso inválida.")
    return d

def public_course(row,current=None,actor=None,instructor=False,can_instruct=True):
    code=row["curso_codigo"]
    if code not in ALL_COURSES or row["situacao"] not in STATES:
        raise RepositoryError("Solicitação de curso inválida.")
    result={k:row.get(k) for k in ("id","curso_codigo","pretendido_em","agendado_em","proposto_em","situacao","instrutor_nome","observacao","finalizado_em","certificado_emitido_em","registrado_em")} | {
        "curso":ALL_COURSES[code][0],"situacao_texto":STATES[row["situacao"]],"discord_publicado":bool(row.get("discord_publicado_em")),"discord_entrega_incerta":bool(row.get("discord_entrega_incerta"))}
    result.update(funcionario_nome=row["funcionario_nome"],funcionario_id_cidade=row["funcionario_id_cidade"],funcionario_cargo=row["funcionario_cargo"])
    if row.get("regularizada_por_certificado") is True:
        result.update(situacao="aprovado",situacao_texto="Aprovado",regularizada=True,
            certificado_situacao=row.get("certificado_situacao"),data_conclusao=row.get("data_conclusao"),
            instrutor_nome=row.get("instrutor_efetivo") or row.get("instrutor_nome"),
            discord_certificado_publicado=bool(row.get("certificado_publicado_em")),
            pode_publicar=False,pode_publicar_certificado=False,pode_responder=False,pode_cancelar=False,
            pode_confirmar=False,pode_reagendar=False,pode_recusar=False,pode_concluir=False,pode_emitir=False)
        if instructor:result.update(funcionario_nome=row["funcionario_nome"],funcionario_id_cidade=row["funcionario_id_cidade"],funcionario_cargo=row["funcionario_cargo"])
        return result
    now=current or datetime.now(TZ)
    state=row["situacao"];scheduled=instant(row.get("agendado_em"))
    separate=bool(row.get("discord_canal_separado"))
    request_pending=not result["discord_publicado"] and not result["discord_entrega_incerta"]
    result["pode_publicar"]=request_pending and (separate or not row.get("certificado_emitido_em"))
    if separate:
        result.update(discord_canal_separado=True,discord_certificado_publicado=bool(row.get("discord_certificado_publicado_em")),
            discord_certificado_entrega_incerta=bool(row.get("discord_certificado_entrega_incerta")),pode_publicar_certificado=False)
    result["pode_responder"]=(state=="reagendamento")
    result["pode_cancelar"]=state in ("pendente","reagendamento","agendado") and not (state=="agendado" and scheduled and scheduled<=now)
    if instructor:
        uid=actor["discord_id"]
        owner=row.get("instrutor_discord_id")
        can_act=can_instruct and row["funcionario_discord_id"]!=uid and (not owner or owner==uid)
        certificate_pending=separate and bool(row.get("certificado_emitido_em")) and not row.get("discord_certificado_publicado_em") and not row.get("discord_certificado_entrega_incerta")
        result.update(funcionario_nome=row["funcionario_nome"],funcionario_id_cidade=row["funcionario_id_cidade"],
            funcionario_cargo=row["funcionario_cargo"],pode_confirmar=can_act and state=="pendente" and instant(row["pretendido_em"])>now,
            pode_reagendar=can_act and state in ("pendente","agendado","reagendamento"),
            pode_recusar=can_act and state in ("pendente","agendado","reagendamento"),
            pode_concluir=code in COURSES and can_act and owner==uid and state=="agendado" and scheduled is not None and scheduled<=now,
            pode_emitir=code in COURSES and can_act and owner==uid and state=="aprovado",
            pode_publicar=can_act and request_pending and (separate or not row.get("certificado_emitido_em") or owner==uid),
            pode_publicar_certificado=bool(code in COURSES and can_act and owner==uid and certificate_pending),
            certificado_fonte=row.get("certificado_fonte"),
            fontes=list(personal_course_fonts(document_key(code),actor,row.get("certificado_fonte"))) if code in COURSES and can_act and owner==uid and state=="aprovado" else [])
    return result


def document_key(code):
    return {"aeromedico":"trainingAero","socorrista":"trainingSoc","gam":"trainingGam"}[code]

def certificate_values(row, font):
    return {"nome":row["funcionario_nome"],"id":row["funcionario_id_cidade"],
            "medico_nome":row["instrutor_nome"],"medico_fonte":font,"resultado":"APROVADO"}

def legacy_course_embed(row):
    """Discord-native wording, in the approved blue scheme for a new request."""
    code=row["curso_codigo"]
    start=datetime.fromisoformat(row["pretendido_em"].replace("Z","+00:00")).astimezone(TZ)
    payload={"embeds":[{"title":"🎓 SOLICITAÇÃO DE CURSO","color":0x3983C9,
        "fields":[
            {"name":"👤 Funcionário","value":_plain_text(row["funcionario_nome"]),"inline":True},
            {"name":"🪪 ID","value":_plain_text(row["funcionario_id_cidade"]),"inline":True},
            {"name":"🏥 Cargo","value":_plain_text(row["funcionario_cargo"]),"inline":False},
            {"name":"🎓 Curso","value":ALL_COURSES[code][0],"inline":False},
            {"name":"📅 Data pretendida","value":start.strftime("%d/%m/%Y"),"inline":True},
            {"name":"🕒 Horário","value":start.strftime("%H:%M"),"inline":True},
            {"name":"Situação","value":STATES[row["situacao"]].upper(),"inline":False}],
        "footer":{"text":"Hospital do Sul • SIS-HPSUL"}}],"allowed_mentions":{"parse":[]}}
    e=payload["embeds"][0]
    state=row["situacao"]
    e["color"]=0xD14B4B if state in ("reprovado","recusado","cancelado") else 0x36A269 if state=="aprovado" else 0x3983C9
    e["title"]={"aprovado":"✅ CURSO APROVADO","reprovado":"❌ CURSO REPROVADO","agendado":"📅 CURSO AGENDADO","reagendamento":"📅 REAGENDAMENTO PROPOSTO","recusado":"❌ SOLICITAÇÃO RECUSADA","cancelado":"❌ SOLICITAÇÃO CANCELADA"}.get(state,e["title"])
    for field,label in (("agendado_em","📅 Agendado"),("proposto_em","📅 Novo horário proposto")):
        if row.get(field):e["fields"].append({"name":label,"value":instant(row[field]).astimezone(TZ).strftime("%d/%m/%Y às %H:%M"),"inline":False})
    if row.get("instrutor_nome"):e["fields"].append({"name":"👤 Instrutor responsável","value":_plain_text(row["instrutor_nome"]),"inline":False})
    if row.get("observacao"):e["fields"].append({"name":"📝 Parecer / observação","value":_plain_text(row["observacao"]),"inline":False})
    if state=="reprovado":e["description"]="Solicitamos que o aluno retorne para uma nova tentativa do curso."
    if state=="aprovado" and row.get("certificado_emitido_em"):
        if row.get("discord_canal_separado"):
            e["fields"].append({"name":"📄 Certificado","value":"Emitido","inline":False})
        else:
            payload["embeds"].append({"title":"📄 Certificado emitido","color":DOCUMENT_COLOR,"description":ALL_COURSES[code][0],"footer":{"text":"Hospital do Sul • SIS-HPSUL"}})
    return ("SOLICITACOES_CURSOS" if row.get("discord_canal_separado") else COURSES[code][1]),payload

# Match the transition to the claimed publication snapshot, not to the
# user who happens to trigger (or retry) the Discord delivery.
# Exact imported certificates approved for the one-time administrative repair.
IMPORT_REGULARIZATIONS={
    "893da929-791b-40ef-a7e2-25de2b0019ed":("443771d8-25b6-414a-aee6-30e46f221cc9","1584262800950431816","1588687400706637966"),
    "b03e274c-3b93-45db-9ad3-af0c3903fa22":("f46e45cf-34e6-43f4-8a8e-73a43d0a2fb9","1584357303090552903","1588687448865775667"),
    "df5ae8d2-1228-4c3f-acec-4368b55ad3d0":("6786b694-c583-49fd-a973-ec8f0b0a2ed1","1584262935352447208","1588686149512077445"),
}

COURSE_ACTIONS={
    "curso_agendado":("agendado","Confirmado por","Data e hora da confirmação"),
    "curso_reagendamento_aceito":("agendado","Confirmado por","Data e hora da confirmação"),
    "curso_reagendamento_proposto":("reagendamento","Reagendado por","Data e hora do reagendamento"),
    "curso_reagendamento_recusado":("pendente","Novo horário recusado por","Data e hora da recusa"),
    "curso_recusado":("recusado","Recusado por","Data e hora da recusa"),
    "curso_cancelado":("cancelado","Cancelado por","Data e hora do cancelamento"),
    "curso_aprovado":("aprovado","Aprovado por","Data e hora da aprovação"),
    "curso_reprovado":("reprovado","Reprovado por","Data e hora da reprovação"),
}

def course_history(repo,row):
    try:
        events=repo._request("rh_historico_funcional",{
            "funcionario_discord_id":"eq."+row["funcionario_discord_id"],
            "dados_novos->>id":"eq."+row["id"],
            "tipo_movimentacao":"in.("+",".join(COURSE_ACTIONS)+")",
            "select":"tipo_movimentacao,responsavel_nome,responsavel_discord_id,registrado_em,dados_novos",
            "order":"registrado_em.desc,id.desc","limit":1})
        if not isinstance(events,list) or len(events)>1:
            raise ValueError("invalid history")
        if not events:
            return None
        event=events[0]
        data=event["dados_novos"]
        action=event["tipo_movimentacao"]
        imported=data.get("regularizacao_certificado_importado")
        if imported is not None:
            expected=IMPORT_REGULARIZATIONS.get(row["id"])
            if (not expected or not isinstance(imported,dict) or action!="curso_aprovado"
                    or row["curso_codigo"]!="socorrista" or row["situacao"]!="aprovado"
                    or data.get("id")!=row["id"] or data.get("funcionario_discord_id")!=row["funcionario_discord_id"]
                    or data.get("situacao")!="aprovado" or imported.get("formacao_id")!=expected[0]
                    or imported.get("mensagem_id")!=expected[1] or imported.get("referencia")!="publicacao_original"
                    or imported.get("instrutor_discord_id")!=row.get("instrutor_discord_id")
                    or not row.get("instrutor_discord_id") or not imported.get("diretor_discord_id")
                    or event.get("responsavel_discord_id")!=imported["diretor_discord_id"]
                    or not isinstance(event.get("responsavel_nome"),str) or not event["responsavel_nome"].strip()
                    or not instant(event.get("registrado_em"))
                    or not instant(imported.get("publicado_em"))
                    or instant(imported["publicado_em"])!=instant(row.get("certificado_emitido_em"))
                    or instant(imported["publicado_em"])!=instant(row.get("finalizado_em"))
                    or instant(data.get("finalizado_em"))!=instant(row.get("finalizado_em"))
                    or instant(data.get("certificado_emitido_em"))!=instant(row.get("certificado_emitido_em"))):
                raise ValueError("invalid imported certificate history")
            return event
        expiry=data.get("cancelamento_automatico_prazo")
        if expiry is not None:
            audit=repo._request("rpc/hp_rh_curso_expiracao_publicacao_v1",payload={"p_id":row["id"]})
            if (not isinstance(expiry,dict) or type(expiry.get("dias")) is not int or expiry["dias"]!=7
                    or expiry.get("origem")!="sis_hpsul" or not isinstance(audit,dict)
                    or audit.get("solicitacao_id")!=row["id"] or action!="curso_cancelado"
                    or row["situacao"]!="cancelado" or data.get("id")!=row["id"]
                    or data.get("situacao")!="cancelado" or data.get("funcionario_discord_id")!=row["funcionario_discord_id"]
                    or expiry.get("diretor_discord_id")!=audit.get("diretor_discord_id")
                    or event.get("responsavel_discord_id")!=audit.get("diretor_discord_id")
                    or event.get("responsavel_nome")!="SIS-HPSUL (automático)"
                    or row.get("certificado_emitido_em") or row.get("discord_certificado_mensagem_id")
                    or not instant(audit.get("data_referencia")) or not instant(audit.get("vencimento"))
                    or not instant(audit.get("cancelado_em")) or not instant(event.get("registrado_em"))
                    or instant(expiry.get("data_referencia"))!=instant(audit["data_referencia"])
                    or instant(expiry.get("vencimento"))!=instant(audit["vencimento"])
                    or instant(row.get("finalizado_em"))!=instant(audit["cancelado_em"])
                    or instant(data.get("finalizado_em"))!=instant(audit["cancelado_em"])
                    or instant(audit["cancelado_em"])<instant(audit["vencimento"])):
                raise ValueError("invalid automatic expiration history")
            # Fetch the audited history by its exact id; no forged marker can authorize delivery.
            confirmed=repo._request("rh_historico_funcional",{"id":"eq."+identifier(audit["historico_id"]),
                "funcionario_discord_id":"eq."+row["funcionario_discord_id"],
                "select":"tipo_movimentacao,responsavel_nome,responsavel_discord_id,registrado_em,dados_novos","limit":1})
            if confirmed!=[event]:
                raise ValueError("expiration audit history differs")
            return event
        uid=row["funcionario_discord_id"] if action in ("curso_cancelado","curso_reagendamento_aceito","curso_reagendamento_recusado") else row.get("instrutor_discord_id")
        if action=="curso_cancelado" and data.get("cancelamento_exoneracao_id"):
            movements=repo._request("rh_movimentacoes_efetivas",{"id":"eq."+identifier(data["cancelamento_exoneracao_id"]),
                "funcionario_discord_id":"eq."+row["funcionario_discord_id"],"tipo":"eq.exoneracao",
                "select":"responsavel_discord_id","limit":1})
            uid=movements[0]["responsavel_discord_id"] if isinstance(movements,list) and len(movements)==1 else None
        if row["curso_codigo"] in SPECIALIZATIONS and action in ("curso_aprovado","curso_reprovado"):
            from rh_specializations import evaluation
            assessment=evaluation(repo,row["id"],row["curso_codigo"])
            uid=assessment.get("decidido_por_discord_id") if assessment else None
        if (data["id"]!=row["id"] or data["funcionario_discord_id"]!=row["funcionario_discord_id"]
                or COURSE_ACTIONS[action][0]!=row["situacao"] or data["situacao"]!=row["situacao"]
                or not uid or event["responsavel_discord_id"]!=uid
                or not isinstance(event["responsavel_nome"],str) or not event["responsavel_nome"].strip()
                or not instant(event["registrado_em"])):
            raise ValueError("history does not match")
        # Certificate issuance may advance the publication revision, but
        # never the actual approval timestamp.
        revision="finalizado_em" if row["situacao"]=="aprovado" and row.get("certificado_emitido_em") else "atualizado_em"
        if not row.get(revision) or instant(data[revision])!=instant(row[revision]):
            raise ValueError("history revision does not match")
        return event
    except (RepositoryError,ValueError,KeyError,TypeError,AttributeError):
        # Failure before any POST: release the claim and allow a safe retry.
        raise DeliveryError("Não foi possível confirmar o responsável pela ação.") from None

def course_embed(row,event=None):
    # Older combined request/certificate messages retain their original format.
    if not row.get("discord_canal_separado"):
        return legacy_course_embed(row)
    state=row["situacao"]
    title,color={
        "pendente":("🎓 Solicitação de curso",0x3983C9),
        "agendado":("✅ Curso confirmado",0x36A269),
        "reagendamento":("📅 Reagendamento proposto",0xEAB54B),
        "cancelado":("❌ Solicitação cancelada",0xD14B4B),
        "recusado":("❌ Solicitação recusada",0xD14B4B),
        "aprovado":("✅ Curso aprovado",0x36A269),
        "reprovado":("❌ Curso reprovado",0xD14B4B),
    }[state]
    fields=[]
    def field(name,value):
        fields.append({"name":name,"value":_plain_text(value),"inline":False})
    def date(value):return instant(value).astimezone(TZ).strftime("%d/%m/%Y às %H:%M")
    for label,key in (("Funcionário","funcionario_nome"),("ID","funcionario_id_cidade"),("Cargo","funcionario_cargo")):
        field(label,row[key])
    field("Curso",ALL_COURSES[row["curso_codigo"]][0])
    if state in ("agendado","aprovado","reprovado") and row.get("agendado_em"):
        field("Agendado para",date(row["agendado_em"]))
    else:
        field("Data pretendida",date(row["pretendido_em"]))
    if state=="reagendamento" and row.get("proposto_em"):
        field("Novo horário proposto",date(row["proposto_em"]))
    field("Situação","CONFIRMADO" if state=="agendado" else STATES[state].upper())
    action=event["tipo_movimentacao"] if event else None
    if event:
        imported=event.get("dados_novos",{}).get("regularizacao_certificado_importado")
        if imported is not None:
            field("Instrutor responsável",row["instrutor_nome"])
            field("Regularizado por",event["responsavel_nome"])
            field("Data e hora da regularização",date(event["registrado_em"]))
            field("Certificação importada","Publicação original: "+date(imported["publicado_em"])+" (referência histórica)")
        elif event.get("dados_novos",{}).get("cancelamento_automatico_prazo"):
            expiry=event["dados_novos"]["cancelamento_automatico_prazo"]
            field("Cancelado por","SIS-HPSUL (automático)")
            field("Prazo vencido em",date(expiry["vencimento"]))
            field("Data e hora do cancelamento",date(row["finalizado_em"]))
        else:
            _,label,time_label=COURSE_ACTIONS[action]
            field(label,event["responsavel_nome"])
            field(time_label,date(event["registrado_em"]))
    elif state!="pendente":
        field("Responsável pela ação","Não identificado no histórico")
    if row.get("instrutor_nome") and (not event or action in ("curso_reagendamento_aceito","curso_reagendamento_recusado","curso_cancelado")):
        field("Instrutor responsável",row["instrutor_nome"])
    if row.get("observacao"):
        field("Parecer / observação",row["observacao"])
    if state=="aprovado" and row.get("certificado_emitido_em"):
        field("Certificado","Emitido")
    embed={"title":title,"color":color,"fields":fields,"footer":{"text":"Hospital do Sul • SIS-HPSUL"}}
    if state=="reprovado":
        embed["description"]="Solicitamos que o aluno retorne para uma nova tentativa do curso."
    return "SOLICITACOES_CURSOS",{"embeds":[embed],"allowed_mentions":{"parse":[]}}

def notify(repo,row,actor,certificate=False):
    if row["curso_codigo"] in SPECIALIZATIONS:
        if certificate or not row.get("discord_canal_separado"):
            return row,"Publicação indisponível para este destino."
    if row.get("discord_canal_separado"):
        if certificate:
            try:url=webhook_url(COURSES[row["curso_codigo"]][1])
            except DeliveryError:return row,"Certificado salvo. Webhook do curso não configurado."
            def certificate_publisher(snapshot):
                try:pdf=render_certificate(document_key(snapshot["curso_codigo"]),certificate_values(snapshot,snapshot["certificado_fonte"]),actor)
                except Exception:raise DeliveryError("Não foi possível preparar o certificado.") from None
                title="Certificado de "+{"aeromedico":"Aeromédico","socorrista":"Socorrista","gam":"GAM"}[snapshot["curso_codigo"]]
                details={"patient":snapshot["funcionario_nome"],"patient_id":snapshot["funcionario_id_cidade"],"doctor":snapshot["instrutor_nome"]}
                content=message_content(title,details,datetime.now(TZ),True)
                filename="certificado-"+snapshot["curso_codigo"]+".pdf"
                payload=document_components(content,[{"id":0,"filename":filename}])
                return publish({**snapshot,"discord_mensagem_id":None},payload,url=url,pdf=pdf)
            final,message=deliver_certificate(repo,row,actor,certificate_publisher)
            if final.get("discord_certificado_publicado_em") and not final.get("discord_publicado_em"):
                final,request_message=notify(repo,final,actor)
                message+=" "+request_message
            return final,message
        from rh_course_grouped_flow import route as grouped_route
        grouped=grouped_route(repo,row)
        if grouped is not None:return grouped
        try:url=webhook_url("SOLICITACOES_CURSOS")
        except DeliveryError:return row,"Registro salvo. Webhook das solicitações não configurado."
        return deliver(repo,row,lambda r:course_embed(r,course_history(repo,r))[1],publisher=lambda snapshot,payload:publish(snapshot,payload,url=url))
    try:url=webhook_url(COURSES[row["curso_codigo"]][1])
    except DeliveryError:return row,"Registro salvo. Webhook do curso não configurado."
    def publisher(snapshot,payload):
        pdf=None
        if snapshot.get("certificado_emitido_em"):
            if snapshot["situacao"]!="aprovado" or snapshot.get("instrutor_discord_id")!=actor["discord_id"]:
                raise DeliveryError("O instrutor responsável deve publicar o certificado.")
            try:pdf=render_certificate(document_key(snapshot["curso_codigo"]),certificate_values(snapshot,snapshot["certificado_fonte"]),actor)
            except Exception:raise DeliveryError("Não foi possível preparar o certificado.") from None
        return publish(snapshot,payload,url=url,pdf=pdf)
    return deliver(repo,row,lambda r:course_embed(r)[1],publisher=publisher)


def notify_exoneration_cancelled(repo,row,actor):
    """A dismissal only edits its existing announcement, never POSTs a new one."""
    mid=row.get("discord_mensagem_id")
    if row.get("situacao")!="cancelado" or not mid or row.get("certificado_emitido_em"):
        raise DeliveryError("Comunicado de cancelamento não confirmado.")
    separate=bool(row.get("discord_canal_separado"))
    if separate:
        from rh_course_grouped_flow import route as grouped_route
        grouped=grouped_route(repo,row,existing_only=True)
        if grouped is not None:return grouped
    if not separate and row["curso_codigo"] not in COURSES:
        raise DeliveryError("Canal histórico não confirmado.")
    url=webhook_url("SOLICITACOES_CURSOS" if separate else COURSES[row["curso_codigo"]][1])
    def embed(snapshot):
        if (snapshot.get("id")!=row["id"] or snapshot.get("funcionario_discord_id")!=row["funcionario_discord_id"]
                or snapshot.get("situacao")!="cancelado" or snapshot.get("certificado_emitido_em")
                or snapshot.get("discord_mensagem_id")!=mid
                or bool(snapshot.get("discord_canal_separado"))!=separate
                or snapshot.get("curso_codigo")!=row["curso_codigo"]):
            raise DeliveryError("Comunicado de cancelamento divergente.")
        return course_embed(snapshot,course_history(repo,snapshot) if separate else None)[1]
    return deliver(repo,row,embed,publisher=lambda snapshot,payload:publish(snapshot,payload,url=url))


BLOCKING_STATES=("pendente","agendado","reagendamento","aprovado")

def course_availability(repo,uid,codes):
    if not codes:return {}
    course_filter="in.("+",".join(codes)+")"
    completed=repo._request("rh_formacoes_concluidas",{"funcionario_discord_id":"eq."+uid,"curso_codigo":course_filter,
        "select":"funcionario_discord_id,curso_codigo,certificado_situacao,certificado_emitido_em","limit":len(codes)+1})
    if not isinstance(completed,list) or len(completed)>len(codes):raise RepositoryError("Não foi possível confirmar as formações.")
    result={}
    for r in completed:
        if not isinstance(r,dict) or r.get("funcionario_discord_id")!=uid or r.get("curso_codigo") not in codes or r["curso_codigo"] in result or r.get("certificado_situacao") not in ("pendente","emitido"):
            raise RepositoryError("Não foi possível confirmar as formações.")
        result[r["curso_codigo"]]={**r,"situacao":"aprovado"}
    rows=repo._request("rh_solicitacoes_cursos",{"funcionario_discord_id":"eq."+uid,"curso_codigo":course_filter,
        "situacao":"in.("+",".join(BLOCKING_STATES)+")","select":"funcionario_discord_id,curso_codigo,situacao,certificado_emitido_em,chave_operacao","limit":len(codes)+1})
    if not isinstance(rows,list) or len(rows)>len(codes):raise RepositoryError("Não foi possível confirmar as solicitações.")
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or r.get("funcionario_discord_id")!=uid or r.get("curso_codigo") not in codes or r.get("situacao") not in BLOCKING_STATES or r["curso_codigo"] in seen:
            raise RepositoryError("Não foi possível confirmar a disponibilidade dos cursos.")
        seen.add(r["curso_codigo"])
        if r["curso_codigo"] not in result:result[r["curso_codigo"]]={**r,"situacao":"registro_divergente" if r["situacao"]=="aprovado" else r["situacao"]}
    return result


def require_effective(repo,sid):
    rows=repo._request(EFFECTIVE,{"id":"eq."+sid,"select":EF_SELECT,"limit":1})
    if not isinstance(rows,list) or len(rows)!=1 or rows[0].get("id")!=sid or rows[0].get("regularizada_por_certificado") is True:
        raise PermissionError("Solicitação regularizada ou indisponível. Consulte o histórico.")
    return rows[0]

def course_options(repo,uid,available):
    blocked=course_availability(repo,uid,[r["codigo"] for r in available])
    result=[]
    for item in available:
        row=blocked.get(item["codigo"])
        state=row["situacao"] if row else None
        result.append({**item,
            "disponivel":row is None,
            "situacao":"concluido" if state=="aprovado" else "registro_divergente" if state=="registro_divergente" else "em_andamento" if row else "disponivel",
            "situacao_solicitacao":state,
            "certificado_emitido":bool(row and (row.get("certificado_situacao")=="emitido" or row.get("certificado_emitido_em")))})
    return result

def workflow_view(repo,row,result):
    if row["curso_codigo"] in COURSES and row.get("situacao")=="aprovado" and not result.get("regularizada"):
        issued=bool(row.get("certificado_emitido_em"))
        published=issued and bool(row.get("discord_certificado_publicado_em") if row.get("discord_canal_separado") else row.get("discord_publicado_em"))
        closed=finalized(repo,row) if published else False
        issuer=result.get("pode_emitir") is True
        result.update(certificacao_finalizada=closed,certificado_publicado=published,
            pode_baixar_certificado=issuer and published and not closed,
            pode_finalizar_certificacao=issuer and published and not closed)
        if issuer:
            result["pode_publicar"]=False
            result["pode_publicar_certificado"]=issued and not published and not bool(row.get("discord_certificado_entrega_incerta") if row.get("discord_canal_separado") else row.get("discord_entrega_incerta"))
            result["pode_emitir"]=not issued
    return result

def course_view(row,current,actor,identity,repo,instructor=False,can_instruct=True):
    result=public_course(row,current,actor,instructor,can_instruct)
    if row["curso_codigo"] in SPECIALIZATIONS:
        result["especializacao"]=True
        if not instructor and not any(c["codigo"]==row["curso_codigo"] and c["disponivel"]
                for c in identity["permissoes"]["especializacoes_aluno"]):
            result["pode_aceitar"]=False
        result["avaliacao"]=assessment_view(repo,row,identity,actor,current)
        if result["avaliacao"].get("teorica_concluida"):
            result.update(pode_cancelar=False,pode_reagendar=False,pode_recusar=False,pode_responder=False)
        from rh_specialization_certificates import view as certificate_view
        if not result.get("regularizada"):
            result["certificacao_especializacao"]=certificate_view(repo,row,actor,identity,result["avaliacao"])
            c=result["certificacao_especializacao"]
            if c.get("emissor") or c.get("finalizado"):
                result["pode_publicar"]=False
        # The operational issuer remains unavailable for specialties.
        result["pode_emitir"]=False
        result["pode_publicar_certificado"]=False
    return workflow_view(repo,row,result)

def courses_action(payload,actor,repo=None,current=None):
    allowed={**SPECIALIZATION_FIELDS,"course_list":{"action","offset","id"},"course_request":{"action","curso","pretendido","chave"},
        "course_response":{"action","id","acao"},
        "course_publish":{"action","id","destino"},
        "course_certificate":{"action","id","fonte"},
        "course_certificate_download":{"action","id"},"course_certificate_finish":{"action","id"},
        "course_instructor_list":{"action","offset","curso","id","grupo"},
        "course_analyze":{"action","id","acao","novo_horario","observacao"},
        "course_complete":{"action","id","resultado","observacao"}}
    action=payload.get("action")
    if not isinstance(action,str) or action not in allowed or set(payload)-allowed[action]:
        raise ValueError("Operação de curso inválida.")
    repo=repo or SupabaseRepository()
    identity=public_identity(synchronize(actor,repo),actor)
    if not action.startswith(("specialization_exam_","specialization_habilitation_")) and action not in ("course_certificate","course_certificate_download","course_certificate_finish","course_complete") and not (action=="course_instructor_list" and payload.get("grupo","formacao")=="formacao"):
        identity=refresh_permissions(identity,repo,actor)
    current=current or datetime.now(TZ)
    if action.startswith("specialization_"):return mutate(payload,actor,identity,repo,current)
    if action in ("course_certificate","course_certificate_download","course_certificate_finish"):
        return course_certificate(payload,actor,identity,repo)
    if action=="course_publish":
        sid=identifier(payload.get("id"))
        require_effective(repo,sid)
        rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+sid,"select":SELECT,"limit":1})
        if not isinstance(rows,list) or len(rows)!=1:raise PermissionError("Solicitação não autorizada.")
        row=rows[0];perms=identity["permissoes"]
        if row.get("id")!=sid:raise PermissionError("Solicitação não autorizada.")
        own=perms["solicitar_cursos"] and row["funcionario_discord_id"]==actor["discord_id"]
        instructor=row["curso_codigo"] in perms["instrutor_cursos"] and row.get("instrutor_discord_id") in (None,actor["discord_id"])
        if row["curso_codigo"] in SPECIALIZATIONS:
            instructor=bool(perms.get("acompanhar_cursos") or (any(c["codigo"]==row["curso_codigo"] for c in perms["especializacoes_gestao"]) and row.get("instrutor_discord_id") in (None,actor["discord_id"])))
            if payload.get("destino")=="certificado":raise PermissionError("Timbrado da especialização ainda não aprovado.")
        destination=payload.get("destino","solicitacao")
        if destination=="certificado" and not row.get("discord_canal_separado"):
            destination="solicitacao"
        if destination not in ("solicitacao","certificado"):
            raise ValueError("Destino de publicação inválido.")
        separate=bool(row.get("discord_canal_separado"))
        responsible=instructor and row.get("instrutor_discord_id")==actor["discord_id"]
        if not (own or instructor) or (not separate and row.get("certificado_emitido_em") and not responsible) or (destination=="certificado" and (not responsible or not row.get("certificado_emitido_em"))):
            raise PermissionError("Publicação não autorizada.")
        if responsible and row.get("certificado_emitido_em") and (destination=="certificado" or not separate) and finalized(repo,row):
            raise PermissionError("Curso finalizado. Solicite segunda via.")
        from rh_availability import require
        require(repo,["curso:"+row["curso_codigo"]])
        row,message=notify(repo,row,actor,certificate=destination=="certificado")
        return {"ok":True,"message":message,"row":public_course(row,current)}
    if action in ("course_instructor_list","course_analyze","course_complete"):
        return instructor_action(payload,actor,identity,repo,current or datetime.now(TZ))
    if not identity["permissoes"]["solicitar_cursos"]:
        raise PermissionError("Seu cadastro funcional não permite solicitar cursos.")
    uid=actor["discord_id"]
    current=current or datetime.now(TZ)
    if action=="course_response":
        decision=payload.get("acao")
        if decision not in ("aceitar","recusar_horario","cancelar"):
            raise ValueError("Resposta inválida.")
        sid=identifier(payload.get("id"));existing=require_effective(repo,sid)
        if existing.get("funcionario_discord_id")!=uid:raise PermissionError("Solicitação não autorizada.")
        from rh_availability import require
        require(repo,["curso:"+existing["curso_codigo"]])
        if decision=="aceitar" and existing.get("curso_codigo") in SPECIALIZATIONS and not any(
                c["codigo"]==existing["curso_codigo"] and c["disponivel"] for c in identity["permissoes"]["especializacoes_aluno"]):
            raise PermissionError("Especialização indisponível.")
        row=single(repo._request("rpc/hp_rh_responder_curso",payload={
            "p_discord_id":uid,"p_solicitacao_id":identifier(payload.get("id")),"p_acao":decision}),uid)
        row,message=notify(repo,row,actor)
        return {"ok":True,"row":course_view(row,current,actor,identity,repo),"message":message}
    courses=repo._request("rh_cursos",{"ativo":"eq.true","select":"codigo,nome,documento_codigo","order":"nome.asc"})
    if not isinstance(courses,list):raise RepositoryError("Não foi possível consultar os cursos.")
    # Only the approved and active courses may leave this interface.
    available=[{"codigo":r["codigo"],"nome":COURSES[r["codigo"]][0]} for r in courses if r.get("codigo") in COURSES]
    spec_options=identity["permissoes"]["especializacoes_aluno"]
    available += [r for r in spec_options if r["disponivel"]]
    if action=="course_list":
        offset=payload.get("offset",0)
        if type(offset) is not int or not 0<=offset<=1000000:raise ValueError("Página inválida.")
        params={"funcionario_discord_id":"eq."+uid,"select":EF_SELECT,
            "order":"registrado_em.desc,id.desc","limit":PAGE+1,"offset":offset}
        if payload.get("id") is not None:params.update(id="eq."+identifier(payload["id"]),offset=0,limit=1)
        rows=repo._request(EFFECTIVE,params)
        if not isinstance(rows,list) or any(r.get("funcionario_discord_id")!=uid or (payload.get("id") is not None and r.get("id")!=identifier(payload["id"])) for r in rows):
            raise RepositoryError("Não foi possível confirmar as solicitações.")
        from rh_course_grouped_flow import overlay_rows
        rows=overlay_rows(repo,rows)
        return {"identity":identity,"cursos":course_options(repo,uid,available)+[r for r in spec_options if not r["disponivel"]],"hoje":current.astimezone(TZ).date().isoformat(),
            "rows":[course_view(r,current,actor,identity,repo) for r in rows[:PAGE]],"next_offset":offset+PAGE if len(rows)>PAGE else None}
    code=payload.get("curso")
    if isinstance(code,str) and any(c["codigo"]==code and c["situacao"]=="habilitacao_institucional" for c in spec_options):
        raise PermissionError("Você já possui habilitação institucional nesta especialização.")
    if not isinstance(code,str) or code not in {r["codigo"] for r in available}:
        raise ValueError("Curso indisponível.")
    from rh_availability import require
    require(repo,["curso:"+code])
    requested=local_datetime(payload.get("pretendido"))
    if requested<=current:raise ValueError("Selecione data e horário futuros.")
    key=identifier(payload.get("chave"))
    # Keep the RPC's original idempotency check first. The database's unique
    # partial index is the final concurrent-write guard.
    try:
        row=single(repo._request("rpc/hp_rh_solicitar_curso",payload={"p_discord_id":uid,"p_curso":code,
            "p_pretendido_em":requested.isoformat(),"p_chave":key}),uid)
    except CourseScheduleConflict:
        raise
    except RepositoryError:
        try:existing=course_availability(repo,uid,[code]).get(code)
        except RepositoryError:existing=None
        # Do not treat a retry of the same operation as a new duplicate.
        if existing and existing.get("chave_operacao")!=key:
            if existing["situacao"]=="aprovado":
                raise ValueError("Você já concluiu este curso. Não é possível solicitá-lo novamente.") from None
            if existing["situacao"]=="registro_divergente":raise ValueError("Registro antigo divergente. Solicite revisão do RH.") from None
            raise ValueError("Você já possui uma solicitação em andamento para este curso.") from None
        raise
    if row.get("curso_codigo")!=code:raise RepositoryError("Curso divergente na solicitação.")
    row,message=notify(repo,row,actor)
    return {"ok":True,"row":course_view(row,current,actor,identity,repo),"message":message}

def observation(value,required=False):
    if value is None:value=""
    if not isinstance(value,str) or len(value.strip())>500 or (required and not value.strip()):
        raise ValueError("Informe uma observação válida de até 500 caracteres.")
    return value.strip() or None

def instructor_relevant(raw,view,uid):
    """Only work belonging to this instructor, not completed or cancelled records."""
    if view.get("regularizada") or view.get("situacao") in ("cancelado","recusado","reprovado"):
        return False
    if raw.get("funcionario_discord_id")==uid:
        return False  # Own request remains available in the student view.
    a=view.get("avaliacao") or {}
    state=view.get("situacao")
    actions=("pode_confirmar","pode_reagendar","pode_recusar","pode_concluir",
             "pode_emitir","pode_publicar_certificado","pode_baixar_certificado",
             "pode_finalizar_certificacao")
    spec_actions=("pode_aceitar_estagio","pode_registrar_consulta","pode_enviar_laudo")
    if view.get("especializacao"):
        return state in ("pendente","agendado","reagendamento") and (
            any(a.get(k) for k in spec_actions) or (
                state in ("pendente","agendado","reagendamento")
                and raw.get("instrutor_discord_id") in (None,uid)) or
            bool(a.get("supervisor_responsavel") and not a.get("laudo_enviado")))
    if state=="aprovado":
        return bool(not view.get("certificacao_finalizada") and
            raw.get("instrutor_discord_id")==uid and (any(view.get(k) for k in actions) or
                raw.get("discord_certificado_entrega_incerta") or raw.get("discord_entrega_incerta")))
    return state in ("pendente","agendado","reagendamento") and raw.get("instrutor_discord_id") in (None,uid)


def instructor_page(repo,params,selection,build,uid,direction,target=None):
    """Bounded scan: cursor is the number of raw rows consumed, not filtered rows."""
    page=int(params.get("offset",0)); cursor=page; displayed=[]; exhausted=False
    if target is not None or direction:
        rows=repo._request(EFFECTIVE,params)
        if not isinstance(rows,list) or any(r.get("curso_codigo") not in selection or
                (target is not None and r.get("id")!=target) for r in rows):
            raise RepositoryError("Não foi possível confirmar as solicitações do curso.")
        from rh_course_grouped_flow import overlay_rows
        rows=overlay_rows(repo,rows)
        return [build(r) for r in rows[:PAGE]],(page+PAGE if len(rows)>PAGE else None),bool(rows)
    for _ in range(3):
        rows=repo._request(EFFECTIVE,{**params,"offset":cursor,"limit":PAGE+1})
        if not isinstance(rows,list) or len(rows)>PAGE+1 or any(r.get("curso_codigo") not in selection for r in rows):
            raise RepositoryError("Não foi possível confirmar as solicitações do curso.")
        from rh_course_grouped_flow import overlay_rows
        rows=overlay_rows(repo,rows)
        for i,r in enumerate(rows[:PAGE]):
            view=build(r)
            cursor+=1
            if instructor_relevant(r,view,uid):
                displayed.append(view)
                if len(displayed)==PAGE:
                    return displayed,cursor if i+1<len(rows) else None,True
        if len(rows)<=PAGE:
            exhausted=True
            break
    return displayed,None if exhausted else cursor,bool(displayed)


def instructor_action(payload,actor,identity,repo,current):
    authorized=sorted(c for c in identity["permissoes"]["instrutor_cursos"] if c in COURSES)
    action=payload["action"];uid=actor["discord_id"]
    direction=identity["permissoes"].get("acompanhar_cursos",False)
    if action=="course_instructor_list" and payload.get("grupo","formacao")=="especializacao":
        prepared=identity["permissoes"].get("especializacoes_gestao",[])
        if not prepared:raise PermissionError("Acesso exclusivo aos especialistas autorizados.")
        visible=[r["codigo"] for r in prepared]
        code=payload.get("curso")
        if code and code not in visible:raise PermissionError("Especialidade não autorizada.")
        offset=payload.get("offset",0)
        if type(offset) is not int or not 0<=offset<=1000000:raise ValueError("Página inválida.")
        selection=[code] if code else visible
        params={"curso_codigo":"in.("+",".join(selection)+")","select":EF_SELECT,
                "order":"registrado_em.desc,id.desc","offset":offset,"limit":PAGE+1}
        if payload.get("id") is not None:params.update(id="eq."+identifier(payload["id"]),offset=0,limit=1)
        target=identifier(payload["id"]) if payload.get("id") is not None else None
        if not direction and target is None:params["situacao"]="in.(pendente,agendado,reagendamento)"
        rows,more,found=instructor_page(repo,params,selection,
            lambda r:course_view(r,current,actor,identity,repo,True,can_instruct=any(x["codigo"]==r["curso_codigo"] and x["disponivel"] for x in instructor_options(identity["permissoes"]))),
            uid,direction,target)
        return {"identity":identity,"cursos":prepared,"hoje":current.astimezone(TZ).date().isoformat(),
                "rows":rows,"next_offset":more,"preparacao":not found and not any(x["disponivel"] for x in prepared),"avaliacao":assessment_policy()}
    if action=="course_instructor_list" and payload.get("grupo","formacao")!="formacao":raise ValueError("Grupo de cursos inválido.")
    if action=="course_analyze":
        authorized += [r["codigo"] for r in instructor_options(identity["permissoes"]) if r["disponivel"]]
    if not authorized and not (direction and action=="course_instructor_list"):raise PermissionError("Acesso exclusivo aos instrutores autorizados.")
    if action=="course_instructor_list":
        visible=sorted(COURSES) if direction else authorized
        offset=payload.get("offset",0);code=payload.get("curso")
        if type(offset) is not int or not 0<=offset<=1000000:raise ValueError("Página inválida.")
        if code and code not in visible:raise PermissionError("Curso não autorizado.")
        selection=[code] if code else visible
        params={"curso_codigo":"in.("+",".join(selection)+")",
            "select":EF_SELECT,"order":"registrado_em.desc,id.desc","offset":offset,"limit":PAGE+1}
        if payload.get("id") is not None:params.update(id="eq."+identifier(payload["id"]),offset=0,limit=1)
        target=identifier(payload["id"]) if payload.get("id") is not None else None
        if not direction and target is None:
            params["situacao"]="in.(pendente,agendado,reagendamento,aprovado)"
            params["or"]="(instrutor_discord_id.is.null,instrutor_discord_id.eq."+uid+")"
        rows,more,_=instructor_page(repo,params,selection,
            lambda r:workflow_view(repo,r,public_course(r,current,actor,True,can_instruct=r["curso_codigo"] in authorized)),
            uid,direction,target)
        return {"identity":identity,"cursos":[{"codigo":c,"nome":COURSES[c][0]} for c in visible],
            "hoje":current.astimezone(TZ).date().isoformat(),"rows":rows,"next_offset":more}
    sid=identifier(payload.get("id"));require_effective(repo,sid)
    # Recheck the target on the server before calling the transactional RPC. The
    # database also locks and checks ownership, states, and authorized courses.
    rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+sid,"curso_codigo":"in.("+",".join(authorized)+")","select":SELECT,"limit":1})
    if not isinstance(rows,list) or len(rows)!=1 or rows[0].get("id")!=sid or rows[0].get("curso_codigo") not in authorized:
        raise PermissionError("Solicitação não autorizada.")
    row=rows[0]
    if row["funcionario_discord_id"]==uid or row.get("instrutor_discord_id") not in (None,uid):
        raise PermissionError("Solicitação própria ou vinculada a outro instrutor.")
    from rh_availability import require
    require(repo,["curso:"+row["curso_codigo"]])
    options=public_course(row,current,actor,True)
    args={"p_solicitacao_id":sid,"p_instrutor":uid,"p_cursos_autorizados":authorized}
    if action=="course_analyze":
        decision=payload.get("acao")
        flags={"confirmar":"pode_confirmar","reagendar":"pode_reagendar","recusar":"pode_recusar"}
        if not isinstance(decision,str) or decision not in flags or not options[flags[decision]]:
            raise ValueError("Ação indisponível para esta solicitação.")
        proposed=None
        if decision=="reagendar":
            proposed=local_datetime(payload.get("novo_horario"))
            if proposed<=current:raise ValueError("O novo horário precisa estar no futuro.")
        elif payload.get("novo_horario"):
            raise ValueError("Novo horário somente para reagendamento.")
        result=repo._request("rpc/hp_rh_analisar_curso",payload={**args,"p_acao":decision,
            "p_novo_horario":proposed.isoformat() if proposed else None,
            "p_observacao":observation(payload.get("observacao"),decision=="recusar")})
    else:
        decision=payload.get("resultado")
        if decision not in ("aprovado","reprovado") or not options["pode_concluir"]:
            raise ValueError("Conclusão indisponível para esta solicitação.")
        result=repo._request("rpc/hp_rh_concluir_curso",payload={**args,"p_resultado":decision,
            "p_observacao":observation(payload.get("observacao"),decision=="reprovado")})
    result=single(result,row["funcionario_discord_id"])
    if result.get("id")!=sid:raise RepositoryError("Não foi possível confirmar a operação.")
    result,msg=notify(repo,result,actor)
    if action=="course_complete" and decision=="aprovado":
        msg+=" Certificado pendente de emissão."
    return {"ok":True,"row":course_view(result,current,actor,identity,repo,True),"message":msg}

def course_certificate(payload,actor,identity,repo):
    sid=identifier(payload.get("id"));require_effective(repo,sid)
    authorized=sorted(c for c in identity["permissoes"]["instrutor_cursos"] if c in COURSES)
    if not authorized:raise PermissionError("Acesso exclusivo aos instrutores autorizados.")
    uid=actor["discord_id"]
    rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+sid,"curso_codigo":"in.("+",".join(authorized)+")","select":SELECT,"limit":1})
    if not isinstance(rows,list) or len(rows)!=1:raise PermissionError("Certificado não autorizado.")
    row=rows[0];code=row.get("curso_codigo")
    if row.get("id")!=sid or code not in authorized or row.get("situacao")!="aprovado" or row.get("instrutor_discord_id")!=uid or row.get("funcionario_discord_id")==uid:
        raise PermissionError("Certificado exclusivo do instrutor responsável por aluno aprovado.")
    kind=payload["action"]
    if kind!="course_certificate_download":
        from rh_availability import require
        require(repo,["curso:"+code])
    published=bool(row.get("certificado_emitido_em") and (row.get("discord_certificado_publicado_em") if row.get("discord_canal_separado") else row.get("discord_publicado_em")))
    if kind=="course_certificate_finish":
        if not published:raise ValueError("Publique o certificado antes de finalizar.")
        return finish(repo,row,actor)
    if row.get("certificado_emitido_em") and finalized(repo,row):
        raise PermissionError("Curso finalizado. Solicite segunda via.")
    key=document_key(code)
    if kind=="course_certificate_download":
        if not published:raise PermissionError("Publique o certificado antes de baixar.")
        font=row.get("certificado_fonte")
    else:
        if row.get("certificado_emitido_em"):
            raise ValueError("Certificado já emitido. Continue a publicação.")
        font=payload.get("fonte")
    if font not in personal_course_fonts(key,actor,row.get("certificado_fonte")):
        raise PermissionError("Fonte não autorizada para este curso.")
    if row.get("certificado_fonte") and row["certificado_fonte"]!=font:
        raise ValueError("Use a fonte da emissão original.")
    pdf=render_certificate(key,certificate_values(row,font),actor)
    # Only mark issuance after the existing renderer returned a valid PDF.
    if not isinstance(pdf,bytes) or not pdf.startswith(b"%PDF-"):raise ValueError("Certificado não gerado.")
    if kind=="course_certificate_download":return pdf
    saved=repo._request("rpc/hp_rh_curso_certificado",payload={"p_id":sid,"p_instrutor":uid,"p_cursos":authorized,"p_fonte":font})
    confirmed=single(saved,row["funcionario_discord_id"])
    if confirmed.get("id")!=sid or not confirmed.get("certificado_emitido_em") or confirmed.get("certificado_fonte")!=font:
        raise RepositoryError("Não foi possível confirmar a emissão.")
    return {"ok":True,"message":"Certificado emitido."}
