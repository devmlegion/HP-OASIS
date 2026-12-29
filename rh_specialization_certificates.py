"""Certificate issuance for version-2 medical specializations; operational courses unchanged."""
from datetime import datetime
from urllib.error import HTTPError
from uuid import uuid4
import re

from rh_specializations import SPECIALIZATIONS
from training_documents import (SPECIALIZATION_FONTS, SPECIALIZATION_DIRECTION, specialization_template_ready,
                                render_specialization_certificate, render_institutional_certificate)
from discord_documents import (webhook_url, document_components, message_content,
                               DeliveryError, MAX_PDF_BYTES, _plain_text, TZ)
from rh_course_delivery import publish
from supabase_repository import RepositoryError
from rh_course_finalization import finalized,finish

ACTIONS = {
    "specialization_certificate_generate": {"action","id","fonte"},
    "specialization_certificate_download": {"action","id"},
    "specialization_certificate_publish": {"action","id"},
    "specialization_certificate_finish": {"action","id"},
}

def rpc(repo,row,actor,action,**extra):
    result=repo._request("rpc/hp_rh_especializacao_certificado",payload={
        "p_id":row["id"],"p_responsavel":actor["discord_id"],"p_acao":action,**extra})
    if not isinstance(result,dict) or result.get("solicitacao_id")!=row["id"]:
        raise RepositoryError("Certificado não confirmado.")
    return result

def context(repo,row,actor,action="consultar",**extra):
    result=rpc(repo,row,actor,action,**extra)
    if (result.get("curso_codigo")!=row["curso_codigo"]
        or any(type(result.get(k)) is not bool for k in ("liberado","supervisor_responsavel","direcao_responsavel","emitido","publicado","entrega_incerta"))
        or any(not isinstance(result.get(k),str) or not result[k].strip() for k in ("aluno_nome","aluno_id_cidade","supervisor_nome"))
        or not isinstance(result.get("fontes"),list)
        or any(not isinstance(f,str) or f not in SPECIALIZATION_FONTS for f in result["fontes"])
        or (result["emitido"] and result.get("fonte") not in SPECIALIZATION_FONTS)):
        raise RepositoryError("Dados do certificado divergentes.")
    return result

def responsible_direction(row,actor,identity):
    entry=SPECIALIZATIONS.get(row["curso_codigo"])
    assigned=SPECIALIZATION_DIRECTION.get(entry[1]) if entry else None
    if not assigned:return False
    required="Diretor" if assigned[1]=="diretor" else "Diretora"
    return (identity.get("situacao") in ("ativo","ausente")
            and identity.get("permissoes",{}).get("acompanhar_cursos") is True
            and identity.get("cargo")==required
            and row["funcionario_discord_id"]!=actor["discord_id"])

def view(repo,row,actor,identity,assessment):
    entry=SPECIALIZATIONS.get(row["curso_codigo"])
    ready=bool(entry and specialization_template_ready(entry[1]))
    own=row["funcionario_discord_id"]==actor["discord_id"]
    supervisor=assessment.get("supervisor_responsavel") is True
    direction=responsible_direction(row,actor,identity)
    eligible=identity["situacao"] in ("ativo","ausente") and (own or supervisor or direction)
    if (not ready or row["situacao"]!="aprovado"
        or assessment.get("fluxo_versao")!=2 or assessment.get("decisao_direcao")!="aprovado"):
        return {"modelo_pronto":False}
    if not eligible:return {"modelo_pronto":True,"sem_permissao":True}
    if not direction and not row.get("certificado_emitido_em"):
        return {"modelo_pronto":True,"aguardando_emissao":True}
    try: data=context(repo,row,actor)
    except RepositoryError:return {"modelo_pronto":False}
    if supervisor!=data["supervisor_responsavel"] or direction!=data["direcao_responsavel"]:
        return {"modelo_pronto":False}
    closed=finalized(repo,row) if data["publicado"] else False
    return {"modelo_pronto":True,"emitido":data["emitido"],"finalizado":closed,"emissor":direction,
            "pode_finalizar":direction and data["publicado"] and not closed,
            "pode_emitir":direction and data["liberado"] and not data["emitido"] and bool(data["fontes"]),
            "pode_baixar":data["publicado"] and not closed,
            "pode_publicar":direction and data["liberado"] and data["emitido"] and not data["publicado"] and not data["entrega_incerta"],
            "publicado":data["publicado"],"entrega_incerta":data["entrega_incerta"],
            "fontes":data["fontes"] if direction else [],
            "supervisor_nome":data["supervisor_nome"] if direction else None}


def values(data,font):
    return {"nome":data["aluno_nome"],"id":data["aluno_id_cidade"],
            "medico_nome":data["supervisor_nome"],"medico_fonte":font}

def render(row,data,font):
    title,key,_=SPECIALIZATIONS[row["curso_codigo"]]
    pdf=render_specialization_certificate(key,values(data,font),title)
    if not isinstance(pdf,bytes) or not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:
        raise ValueError("Certificado não gerado.")
    return pdf

def action(payload,actor,identity,repo,row,assessment,publisher=None):
    from rh_courses import TZ,notify
    kind=payload["action"]
    if kind not in ACTIONS or set(payload)!=ACTIONS[kind]:raise ValueError("Operação inválida.")
    own=row["funcionario_discord_id"]==actor["discord_id"]
    supervisor=assessment.get("supervisor_responsavel") is True
    direction=responsible_direction(row,actor,identity)
    if (identity["situacao"] not in ("ativo","ausente") or not (own or supervisor or direction)
        or row["situacao"]!="aprovado" or assessment.get("fluxo_versao")!=2
        or assessment.get("decisao_direcao")!="aprovado"):
        raise PermissionError("Certificado não autorizado.")
    if kind!="specialization_certificate_download" and not direction:
        raise PermissionError("Emissão e publicação exclusivas da Direção responsável.")
    if not specialization_template_ready(SPECIALIZATIONS[row["curso_codigo"]][1]):
        raise ValueError("Timbrado oficial ainda não aprovado.")
    data=context(repo,row,actor)
    if data["supervisor_responsavel"]!=supervisor or data["direcao_responsavel"]!=direction:raise PermissionError("Responsável divergente.")
    if kind=="specialization_certificate_finish":
        if not data["publicado"]:raise PermissionError("Publique o certificado antes de finalizar.")
        return finish(repo,row,actor)
    if data["publicado"] and finalized(repo,row):
        raise PermissionError("Curso finalizado. Solicite segunda via.")
    if kind=="specialization_certificate_download":
        if not data["publicado"]:raise PermissionError("Aguarde a publicação do certificado.")
        return render(row,data,data["fonte"])
    if not data["liberado"]:raise PermissionError("Certificação ainda não liberada.")
    if kind=="specialization_certificate_generate":
        if data["emitido"]:raise ValueError("Certificado já emitido. Continue a publicação.")
        font=payload["fonte"]
        if not isinstance(font,str) or font not in data["fontes"] or (data["fonte"] and data["fonte"]!=font):
            raise PermissionError("Fonte não autorizada para o certificado.")
        pdf=render(row,data,font)
        saved=context(repo,row,actor,"emitir",p_fonte=font)
        if not saved["emitido"] or not saved["direcao_responsavel"] or saved["fonte"]!=font or values(saved,font)!=values(data,font):
            raise RepositoryError("Emissão registrada com dados divergentes. Consulte a emissão original.")
        return {"ok":True,"message":"Certificado emitido."}
    if not data["emitido"]:raise ValueError("Emita o certificado antes de enviar.")
    if data["publicado"]:return {"ok":True,"message":"Certificado já publicado no Discord."}
    if data["entrega_incerta"]:return {"ok":False,"message":"Entrega pendente de conferência. Não será criado outro envio."}
    code=row["curso_codigo"]
    # All five specialization certificates share the approved dedicated channel.
    # Never send certificates to an existing clinical/patient webhook.
    url=webhook_url("CERTIFICADO_ESPECIALISTAS")
    pdf=render(row,data,data["fonte"])
    details={"patient":data["aluno_nome"],"patient_id":data["aluno_id_cidade"],"doctor":data["supervisor_nome"]}
    content=message_content("Certificado — "+SPECIALIZATIONS[code][0],details,datetime.now(TZ),True)
    notice=document_components(content,[{"id":0,"filename":"certificado-"+code+".pdf"}])
    token=str(uuid4())
    try:reservation=rpc(repo,row,actor,"reservar",p_token=token)
    except RepositoryError:return {"ok":False,"message":"Reserva não confirmada. Confira com o RH antes de reenviar."}
    state=reservation.get("situacao")
    if state=="publicado":return {"ok":True,"message":"Certificado já publicado."}
    if state in ("incerta","em_andamento"):return {"ok":False,"message":"Publicação em andamento ou aguardando conferência."}
    if state!="reservado" or reservation.get("token")!=token:
        return {"ok":False,"message":"Não foi possível confirmar a reserva. Confira com o RH."}
    mid=None;uncertain=False
    try:
        mid=(publisher or publish)({**row,"discord_mensagem_id":None},notice,url=url,pdf=pdf)
        if not isinstance(mid,str) or not re.fullmatch(r"[0-9]{17,20}",mid):mid=None;uncertain=True
    except HTTPError as exc:uncertain=not (400<=exc.code<500)
    except Exception:uncertain=True
    try:final=rpc(repo,row,actor,"entregar",p_token=token,p_msg=mid,p_incerto=uncertain)
    except RepositoryError:return {"ok":False,"message":"Entrega não confirmada. Confira com o RH antes de reenviar."}
    if final.get("situacao")=="publicado" and mid:
        # Refresh the existing approval announcement separately, with no private reports.
        try:
            from rh_courses import SELECT
            rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+row["id"],"select":SELECT,"limit":1})
            if isinstance(rows,list) and len(rows)==1 and rows[0].get("id")==row["id"] and rows[0].get("discord_certificado_publicado_em"):
                notify(repo,rows[0],actor)
        except Exception:pass
        return {"ok":True,"message":"Certificado publicado no Discord."}
    if final.get("situacao")=="pendente" and not uncertain and not mid:
        return {"ok":False,"message":"Discord recusou a publicação. Certificado salvo; tente novamente."}
    return {"ok":False,"message":"Entrega não confirmada. Solicite conferência ao RH."}


def institutional_action(payload,actor,identity,repo,publisher=None):
    """Only reciprocal founding recognition; never share the completion RPC/state."""
    from rh_specializations import FOUNDING_DIRECTION, INSTITUTIONAL_COURSES, founding_role
    action=payload.get("action");code=payload.get("curso");role=founding_role(identity,actor)
    if set(payload)!={"action","curso"} or action not in {
        "specialization_habilitation_generate","specialization_habilitation_download","specialization_habilitation_publish"}:
        raise ValueError("Operação institucional inválida.")
    if not role or not isinstance(code,str) or code not in SPECIALIZATIONS:raise PermissionError("Certificado não autorizado.")
    peer_role="diretora" if role=="diretor" else "diretor"
    peer=code in INSTITUTIONAL_COURSES[peer_role]
    beneficiary=FOUNDING_DIRECTION[peer_role] if peer else FOUNDING_DIRECTION[role]
    issuer=FOUNDING_DIRECTION[role] if peer else FOUNDING_DIRECTION[peer_role]
    if not peer and action!="specialization_habilitation_download":raise PermissionError("Não é permitido emitir ou publicar o próprio certificado.")
    if code not in INSTITUTIONAL_COURSES[peer_role if peer else role]:raise PermissionError("Especialidade não autorizada.")
    def call(operation,**extra):
        data=repo._request("rpc/hp_rh_habilitacao_certificado",payload={
            "p_funcionario":beneficiary,"p_curso_codigo":code,"p_responsavel":actor["discord_id"],"p_acao":operation,**extra})
        if (not isinstance(data,dict) or data.get("funcionario_discord_id")!=beneficiary or data.get("curso_codigo")!=code
            or data.get("autorizado_por_discord_id")!=issuer or data.get("emissor") is not peer
            or any(type(data.get(k)) is not bool for k in ("emitido","publicado","entrega_incerta","em_envio"))
            or not isinstance(data.get("nome"),str) or not 1<=len(data["nome"].strip())<=110
            or not isinstance(data.get("id_cidade"),str) or not re.fullmatch(r"[0-9]{1,30}",data["id_cidade"])):
            raise RepositoryError("Dados do certificado institucional divergentes.")
        if data["emitido"]!=isinstance(data.get("emitido_em"),str):raise RepositoryError("Estado de emissão divergente.")
        return data
    data=call("consultar")
    if action=="specialization_habilitation_download" and not data["emitido"]:raise PermissionError("Certificado ainda não emitido.")
    if action=="specialization_habilitation_publish":
        if not data["emitido"]:raise PermissionError("Emita o certificado antes de publicar.")
        if data["publicado"]:return {"ok":True,"message":"Certificado institucional já publicado."}
        if data["entrega_incerta"]:return {"ok":False,"message":"Entrega aguardando conferência. Nenhuma nova mensagem será enviada."}
    pdf=render_institutional_certificate(SPECIALIZATIONS[code][1],data["nome"])
    if not isinstance(pdf,bytes) or not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:raise ValueError("Certificado não gerado.")
    if action=="specialization_habilitation_download":return pdf
    if action=="specialization_habilitation_generate":
        saved=call("emitir")
        if not saved["emitido"] or (saved["nome"],saved["id_cidade"])!=(data["nome"],data["id_cidade"]):
            raise RepositoryError("Emissão com dados divergentes. Consulte a emissão registrada.")
        return pdf
    url=webhook_url("CERTIFICADO_ESPECIALISTAS")
    filename="habilitacao-institucional-"+code+".pdf"
    signer="Maske Legion" if role=="diretor" else "Yasmin Legion"
    title=SPECIALIZATIONS[code][0].replace("Especialização em ","")
    content=(f"**Certificado de Habilitação Institucional — {title}**\n"
             f"**Beneficiário:** {_plain_text(data['nome'])}\n**ID:** {_plain_text(data['id_cidade'])}\n"
             f"**Autorizado por:** {signer}\n**Data e hora do envio:** {datetime.now(TZ).strftime('%d/%m/%Y às %H:%M')}")
    notice=document_components(content,[{"id":0,"filename":filename}])
    token=str(uuid4())
    try:reservation=call("reservar",p_token=token)
    except RepositoryError:return {"ok":False,"message":"Reserva não confirmada. Confira antes de reenviar."}
    state=reservation.get("situacao")
    if state=="publicado":return {"ok":True,"message":"Certificado institucional já publicado."}
    if state in ("incerta","em_andamento"):return {"ok":False,"message":"Publicação em andamento ou aguardando conferência."}
    if state!="reservado" or reservation.get("token")!=token or not reservation["em_envio"] or (reservation["nome"],reservation["id_cidade"])!=(data["nome"],data["id_cidade"]):
        return {"ok":False,"message":"Reserva não validada. Confira antes de reenviar."}
    mid=None;uncertain=False
    try:
        mid=(publisher or publish)({"curso_codigo":code,"discord_mensagem_id":None},notice,url=url,pdf=pdf,filename=filename)
        if not isinstance(mid,str) or not re.fullmatch(r"[0-9]{17,20}",mid):mid=None;uncertain=True
    except HTTPError as exc:uncertain=not (400<=exc.code<500)
    except Exception:uncertain=True
    try:final=call("entregar",p_token=token,p_msg=mid,p_incerto=uncertain)
    except RepositoryError:return {"ok":False,"message":"Entrega não confirmada. Confira antes de reenviar."}
    if mid and final.get("situacao")=="publicado" and final["publicado"]:return {"ok":True,"message":"Certificado institucional publicado no Discord."}
    if not mid and not uncertain and final.get("situacao")=="pendente":return {"ok":False,"message":"Discord recusou a publicação. Você poderá tentar novamente."}
    return {"ok":False,"message":"Entrega não confirmada. Solicite conferência para evitar duplicidade."}
