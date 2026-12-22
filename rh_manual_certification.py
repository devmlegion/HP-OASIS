"""Direct RP certificates using the canonical training ledger; never trust typed names."""
from datetime import datetime
from urllib.error import HTTPError
from uuid import UUID, uuid4
import re

from rh_identity import synchronize, public_identity
from rh_courses import COURSES, document_key, TZ
from training_documents import render_certificate, validate_fields, gam_template_ready
from specialty_fonts import course_fonts
from discord_documents import (webhook_url, document_components, message_content,
                               send_training_failure, DeliveryError)
from rh_course_delivery import publish
from supabase_repository import SupabaseRepository, RepositoryError

FIELDS = ('id,funcionario_discord_id,curso_codigo,instrutor_discord_id,instrutor_nome,'
          'origem,certificado_situacao,certificado_fonte,certificado_aluno_nome,'
          'id_cidade_original,certificado_emitido_em,certificado_publicado_em,'
          'certificado_mensagem_id,certificado_envio_token,certificado_entrega_incerta')
STATES = {'nao_localizado','certificacao_propria','funcionario_impedido','certificado_emitido',
          'certificado_pendente','registro_divergente','outro_instrutor','solicitacao_existente','disponivel'}


def uuid(value):
    try: return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError): raise ValueError('Operação de certificado inválida.') from None


def one(value):
    if isinstance(value,list): value = value[0] if len(value)==1 else None
    if not isinstance(value,dict): raise RepositoryError('Não foi possível confirmar a certificação.')
    return value


def validated_row(value, uid, code, fid=None):
    row=one(value)
    if (row.get('origem')!='certificacao_direta' or row.get('instrutor_discord_id')!=uid
            or row.get('curso_codigo')!=code or (fid is not None and row.get('id')!=fid)):
        raise PermissionError('Certificação não autorizada.')
    return row


def lookup(repo, args, city):
    data=one(repo._request('rpc/hp_rh_certificacao_manual_consultar',payload={**args,'p_id_cidade':city}))
    if data.get('situacao') not in STATES or type(data.get('permitido')) is not bool:
        raise RepositoryError('Não foi possível confirmar a disponibilidade do curso.')
    if data['permitido'] != (data['situacao']=='disponivel'):
        raise RepositoryError('Disponibilidade de certificação divergente.')
    if data['situacao']!='nao_localizado' and (data.get('id_cidade')!=city or not isinstance(data.get('nome'),str)):
        raise RepositoryError('Não foi possível confirmar o aluno.')
    return data


def owned_formation(repo, args, city, data):
    if data.get('situacao') not in ('certificado_emitido','certificado_pendente'):return None
    # Use the current employee identity, not a potentially reassigned historical city ID.
    person=one(repo._request('rh_funcionarios',{'id_cidade':'eq.'+city,'select':'discord_id','limit':1}))
    rows=repo._request('rh_formacoes_concluidas',{'funcionario_discord_id':'eq.'+person['discord_id'],
        'curso_codigo':'eq.'+args['p_curso'],'origem':'eq.certificacao_direta',
        'instrutor_discord_id':'eq.'+args['p_instrutor'],'select':FIELDS,'limit':1})
    if rows==[]:return None
    row=validated_row(rows,args['p_instrutor'],args['p_curso'])
    if row.get('funcionario_discord_id')!=person['discord_id']:raise RepositoryError('Aluno divergente.')
    return row


def blocked(row):
    return bool(row.get('certificado_publicado_em') or row.get('certificado_mensagem_id') or
                row.get('certificado_entrega_incerta') or row.get('certificado_envio_token'))


def values(row):
    return {'nome':row['certificado_aluno_nome'],'id':row['id_cidade_original'],
            'medico_nome':row['instrutor_nome'],'medico_fonte':row['certificado_fonte'],'resultado':'APROVADO'}


def checked_pdf(key,fields,actor):
    pdf=render_certificate(key,fields,actor)
    if not isinstance(pdf,bytes) or not pdf.startswith(b"%PDF-"):
        raise ValueError("Certificado não gerado.")
    return pdf


def delivery(repo, actor, row, authorized, publisher=publish):
    if row.get('certificado_publicado_em'):
        return {'ok':True,'message':'Certificado já publicado no Discord.','retryable':False}
    if blocked(row):return {'ok':False,'message':'Entrega pendente de conferência pelo RH.','retryable':False}
    if row.get('certificado_situacao')!='emitido' or not row.get('certificado_emitido_em'):
        raise ValueError('Gere o certificado antes da publicação.')
    code=row['curso_codigo'];key=document_key(code)
    # Prepare the document and validate configuration before reserving a send.
    pdf=checked_pdf(key,values(row),actor)
    url=webhook_url(COURSES[code][1])
    title='Certificado de '+{'aeromedico':'Aeromédico','socorrista':'Socorrista','gam':'GAM'}[code]
    details={'patient':row['certificado_aluno_nome'],'patient_id':row['id_cidade_original'],'doctor':row['instrutor_nome']}
    content=message_content(title,details,datetime.now(TZ),True)
    payload=document_components(content,[{'id':0,'filename':'certificado-'+code+'.pdf'}])
    args={'p_id':row['id'],'p_instrutor':actor['discord_id'],'p_token':str(uuid4())}
    try: claimed=repo._request('rpc/hp_rh_certificacao_manual_claim',payload={**args,'p_cursos':authorized})
    except RepositoryError:return {'ok':False,'message':'Não foi possível confirmar a reserva. Confira com o RH antes de reenviar.','retryable':False}
    if claimed==[]:return {'ok':False,'message':'Publicação já realizada, em andamento ou aguardando conferência.','retryable':False}
    snapshot=validated_row(claimed,actor['discord_id'],code,row['id'])
    if snapshot.get('certificado_envio_token')!=args['p_token'] or values(snapshot)!=values(row):
        return {'ok':False,'message':'Reserva divergente. Confira com o RH.','retryable':False}
    mid=None;uncertain=False
    try:
        mid=publisher({**snapshot,'discord_mensagem_id':None},payload,url=url,pdf=pdf)
        if not isinstance(mid,str) or not re.fullmatch(r'[0-9]{17,20}',mid):mid=None;uncertain=True
    except HTTPError as exc:uncertain=not (400<=exc.code<500)
    except Exception:uncertain=True
    try:
        final=validated_row(repo._request('rpc/hp_rh_certificacao_manual_entrega',payload={**args,'p_msg':mid,'p_incerto':uncertain}),actor['discord_id'],code,row['id'])
    except (RepositoryError,PermissionError,ValueError):
        return {'ok':False,'message':'Entrega não confirmada. Confira o canal com o RH antes de reenviar.','retryable':False}
    if final.get('certificado_publicado_em') and final.get('certificado_mensagem_id')==mid and mid:
        return {'ok':True,'message':'Certificado publicado no Discord.','retryable':False}
    if final.get('certificado_entrega_incerta') or uncertain:
        return {'ok':False,'message':'Entrega não confirmada. Solicite conferência ao RH.','retryable':False}
    return {'ok':False,'message':'Certificado salvo. Discord recusou o envio; tente novamente.','retryable':True}


def manual_action(payload,actor,repo=None):
    fields={'manual_certificate_lookup':{'action','curso','id_cidade'},
            'manual_certificate_generate':{'action','curso','id_cidade','fonte','chave'},
            'manual_certificate_failure':{'action','curso','id_cidade','fonte','parecer'},
            'manual_certificate_publish':{'action','curso','id'}}
    action=payload.get('action');code=payload.get('curso')
    if action not in fields or set(payload)!=fields[action] or code not in COURSES:raise ValueError('Operação inválida.')
    repo=repo or SupabaseRepository()
    identity=public_identity(synchronize(actor,repo),actor)
    uid=actor['discord_id'];authorized=identity['permissoes']['instrutor_cursos'];key=document_key(code)
    if code not in authorized:raise PermissionError('Curso não autorizado.')
    fonts=course_fonts(key,actor.get('signature_roles',[]))
    if code=='gam' and not gam_template_ready():raise ValueError('Timbrado do GAM indisponível.')
    args={'p_instrutor':uid,'p_cursos':authorized,'p_curso':code}
    if action=='manual_certificate_publish':
        fid=uuid(payload['id'])
        row=validated_row(repo._request('rh_formacoes_concluidas',{'id':'eq.'+fid,'select':FIELDS,'limit':1}),uid,code,fid)
        return delivery(repo,actor,row,authorized)
    city=payload['id_cidade']
    if not isinstance(city,str) or not re.fullmatch(r'[0-9]{1,30}',city):raise ValueError('Informe um ID válido.')
    data=lookup(repo,args,city)
    row=owned_formation(repo,args,city,data)
    resumable=row is not None and not blocked(row)
    if action=='manual_certificate_lookup':
        result={k:data.get(k) for k in ('situacao','permitido','nome','id_cidade','responsavel','situacao_solicitacao','solicitacao_id')}
        result.update(instrutor=identity['nome'],pode_retomar=resumable)
        if row is not None:
            result.update(formacao_id=row['id'],fonte=row.get('certificado_fonte'),
                entrega_incerta=bool(row.get('certificado_entrega_incerta') or row.get('certificado_envio_token')),
                publicado=bool(row.get('certificado_publicado_em')))
        return result
    font=payload['fonte']
    if font not in fonts:raise PermissionError('Fonte não autorizada.')
    if action=='manual_certificate_failure':
        if not data['permitido']:raise ValueError('Aluno indisponível; utilize a solicitação original.')
        v=validate_fields(key,{'nome':data['nome'],'id':city,'medico_nome':identity['nome'],
            'medico_fonte':font,'resultado':'REPROVADO','parecer':payload['parecer']},actor)
        return send_training_failure(actor,key,v)
    fid=uuid(payload['chave'])
    if data['permitido']:
        v={'nome':data['nome'],'id':city,'medico_nome':identity['nome'],'medico_fonte':font,'resultado':'APROVADO'}
        # A rendering failure must not create a completed course.
        pdf=checked_pdf(key,v,actor)
        row=validated_row(repo._request('rpc/hp_rh_certificacao_manual_registrar',payload={**args,'p_id_cidade':city,'p_fonte':font,'p_chave':fid}),uid,code,fid)
        if blocked(row):raise ValueError('Certificado já publicado ou aguardando conferência.')
        if values(row)!=v:pdf=checked_pdf(key,values(row),actor)
    elif resumable and row['id']==fid and row.get('certificado_fonte')==font:
        pdf=checked_pdf(key,values(row),actor)
    else:raise ValueError('Certificação indisponível. Consulte novamente o ID e a solicitação original.')
    saved=validated_row(repo._request('rpc/hp_rh_certificacao_manual_emitir',payload={'p_id':fid,'p_instrutor':uid,'p_cursos':authorized}),uid,code,fid)
    if saved.get('certificado_situacao')!='emitido' or not saved.get('certificado_emitido_em') or values(saved)!=values(row) or saved.get('funcionario_discord_id')!=row.get('funcionario_discord_id'):
        raise RepositoryError('Não foi possível confirmar a emissão.')
    return pdf
