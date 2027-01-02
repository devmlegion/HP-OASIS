"""HP-OASIS Vercel HTTP handler. All private routes check Discord authorization."""
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import json,sys,re,os,hashlib,secrets

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from discord_auth import Config,AuthError,authorize,callback,session,cookie,SESSION_COOKIE,STATE_COOKIE,unseal,read_cookie
from render_document import render_document,TZ,STYLES,SECOND,MAPS
from datetime import datetime
from history_service import history_action
from repasse_service import finance_action
from supabase_repository import RepositoryError,CatalogConflict,SurgicalSaleRejection,SecondCopySaleRejection,SupabaseRepository
from discord_documents import make_ticket,send_pdf,DeliveryError,MAX_PDF_BYTES,document_details,send_training_failure
from clinical_documents import render_clinical,TITLES as CLINICAL_TITLES,BLOOD_TYPES
from training_documents import COURSES,render_certificate,validate_fields as validate_training,gam_template_ready
from specialty_fonts import signature_options as role_signature_options,course_fonts,personal_course_fonts
from rh_identity import synchronize as rh_synchronize, public_identity as rh_public_identity
from rh_absences import absence_action
from rh_courses import courses_action
from rh_document_controls import (reprint_action,records_action,require_manager,clinical_reprint,
                                  note_fields,register_record,identifier,RECORD_TYPES,REQUIRED_RECORDS,ARCHIVE_NOTICE)
from rh_specializations import refresh_permissions, SPECIALIZATION_FIELDS
from rh_clinical_protocols import protocol_action, issue_protocol, REQUIRED_PROTOCOL, verify_prenatal_history, verify_care_history, protocol_scope, patient_profile
from rh_records import record_action,staff_board
from rh_movements import movement_action
from rh_admissions import admissions_action
from rh_progression import progression_action
import rh_cmo
from rh_presence import presence_action,grant as presence_grant,authorize as presence_authorize

# O marcador só isola o histórico temporário do assistente. Não autentica.
ASSISTANT_COOKIE="hp_assistente_sessao"
def assistant_cookie(value="",clear=False):
    return ASSISTANT_COOKIE+"="+value+"; Path=/; Secure; HttpOnly; SameSite=Lax"+("; Max-Age=0" if clear else "")

def homologacao():
    return (os.environ.get("VERCEL_ENV")=="preview" or os.environ.get("HP_HOMOLOGACAO")=="1")

def exigir_direcao_homologacao(actor):
    if homologacao() and actor.get("rh_direction") is not True:
        raise PermissionError("Homologação exclusiva da Direção.")

ROUTES={
    "/painel":"panel","/script.js":"script","/style.css":"style",
    "/api/auth/login":"login","/api/auth/callback":"callback",
    "/api/auth/session":"session","/api/auth/logout":"logout",
    "/api/documents/generate":"pdf","/api/documents/send":"send","/api/records/vaccination":"vaccination",
    "/api/records/pregnancy":"pregnancy","/api/repasse":"repasse","/api/rh":"rh","/api/rh/presence":"presence","/api/rh/cmo":"cmo"
}
# Match the required fields in the panel; clients cannot bypass them with a direct API call.
import rh_surgery_draft as surgery
import rh_availability as availability
REQUIRED_FIELDS={
    surgery.PROTOCOL_CODE:" ".join(surgery.PATIENT_FIELDS),
    "adoption":"nome_mae id_mae telefone_mae idade_mae nome_filho id_filho sexo_filho nascimento_filho endereco parecer",
    "weapons":"nome id nascimento sexo idade telefone endereco parecer",
    "apprentice":"nome nascimento sexo id responsavel id_responsavel telefone_responsavel parecer",
    "birth":"nome_bebe id_bebe data_nascimento hora_nascimento peso sexo nome_mae id_mae telefone_mae local_parto tipo_parto",
    "pregnancyTest":"nome id telefone data_exame tipo_teste resultado",
    "ultra3":"nome id telefone data_exame",
    "ultra6":"nome id telefone data_exame",
    "vaccination":"nome_crianca id_crianca nascimento_crianca sexo_crianca responsavel id_responsavel parentesco telefone_responsavel",
    "gestante":"nome id telefone previsao_parto"
}
def validate_document_fields(key,values):
    if not isinstance(key,str) or key not in REQUIRED_FIELDS or not isinstance(values,dict):
        raise ValueError("Documento ou dados inválidos.")
    for field in (REQUIRED_FIELDS[key]+" medico_nome medico_fonte").split():
        value=values.get(field)
        if not isinstance(value,(str,int,float)) or isinstance(value,bool) or not str(value).strip():
            raise ValueError("Preencha todos os campos obrigatórios do documento.")
    if key==surgery.PROTOCOL_CODE:
        surgery.require_release()
        surgery.validate_document(values)
    if key=="birth" and (values["tipo_parto"] not in ("Parto Normal","Parto Cesárea","Parto Fora do Hospital") or values["local_parto"] not in ("No Hospital","Em casa")):
        raise ValueError("Selecione um tipo e local de parto válidos.")

def panel_html(source,access):
    if access=="admin":return source
    if access not in ("pharmacy","instructor"):raise AuthError("Acesso não autorizado.",403)
    # Omit the entire patient interface in the server response, including its actions.
    source,n1=re.subn(r'<div class="summary-patient-action">.*?</div>',"",source,count=1,flags=re.S)
    source,n2=re.subn(r'<div class="patient-overlay" id="patientOverlay".*?</section>\s*</div>',"",source,count=1,flags=re.S)
    if n1!=1 or n2!=1:raise ValueError("Estrutura do painel inválida.")
    return source

def signature_options(actor):
    return role_signature_options(actor.get("access"),actor.get("signature_roles",[]))

def validate_signature_access(values,actor):
    if not isinstance(values,dict):raise ValueError("Dados inválidos.")
    allowed=signature_options(actor)
    for field,value in values.items():
        if field=="medico_fonte" or re.fullmatch(r"vacina_fonte_\d+",field):
            if value not in STYLES:raise ValueError("Escolha uma fonte válida para a assinatura.")
            if value not in allowed:raise PermissionError("Fonte de assinatura não autorizada para seu cargo.")

def panel_script(source,access,signature_roles=(),rh_direction=False,discord_id=None):
    if access not in ("admin","pharmacy","instructor"):raise AuthError("Acesso não autorizado.",403)
    source=surgery.filter_catalog_source(source)
    if access in ("pharmacy","instructor"):
        # Never send the restricted prices, catalog or document routines to FarmáciaHP.
        source,item_count=re.subn(r'/\* HP_ADMIN_ITEMS_BEGIN \*/.*?/\* HP_ADMIN_ITEMS_END \*/',"",source,flags=re.S)
        if item_count!=1:raise ValueError("Estrutura dos itens médicos inválida.")
        source,count=re.subn(r'/\* HP_ADMIN_BEGIN \*/.*?/\* HP_ADMIN_END \*/',"",source,flags=re.S)
        if count!=3 or "HP_ADMIN_BEGIN" in source or "HP_ADMIN_END" in source:
            raise ValueError("Estrutura do catálogo inválida.")
    if access=="instructor":
        source,n=re.subn(r'^const data = \[.*?\n\];',"const data = [];",source,count=1,flags=re.S)
        if n!=1:raise ValueError("Estrutura do catálogo inválida.")
        source=source.split("// Financeiro HP: independent",1)[0]
    roles=list(signature_roles)
    courses=[{"key":key,"title":title,"fonts":list(personal_course_fonts(key,{"signature_roles":roles,"discord_id":discord_id}))} for key,title in COURSES.items() if {"trainingAero":"aero","trainingSoc":"soc","trainingGam":"soc"}[key] in roles and (key!="trainingGam" or gam_template_ready())]
    header="const HP_ACCESS_LEVEL = "+json.dumps(access)+";\nconst HP_SIGNATURE_ROLES = "+json.dumps(roles)+";\n"
    if access=="admin":
        header+="const HP_SIGNATURE_OPTIONS = "+json.dumps(signature_options({"access":access,"signature_roles":roles}),ensure_ascii=False)+";\n"
    header+="const HP_COURSES = "+json.dumps(courses,ensure_ascii=False)+";\n"
    header+="const HP_RH_DIRECTION = "+json.dumps(bool(rh_direction or set(roles)&{"director","directress"}))+";\n"
    from rh_patient_grouped_migration import MIGRATION_ENABLED
    header+="const HP_GROUPED_MIGRATION_AVAILABLE = "+json.dumps(bool(MIGRATION_ENABLED and os.environ.get("HP_GROUPED_MIGRATION")=="1" and not homologacao() and access=="admin" and set(roles)&{"director","directress"}))+";\n"
    from rh_discord_config import enabled as discord_config_enabled, OWNER as discord_config_owner
    header+="const HP_DISCORD_CONFIG_AVAILABLE = "+json.dumps(bool(discord_config_enabled() and access=="admin" and discord_id==discord_config_owner and "director" in roles))+";\n"
    from rh_course_grouped_migration import enabled as course_migration_enabled
    header+="const HP_COURSE_GROUPED_MIGRATION_AVAILABLE = "+json.dumps(bool(course_migration_enabled() and access=="admin" and discord_id==discord_config_owner and "director" in roles))+";\n"
    return header+source

class handler(BaseHTTPRequestHandler):
    def route(self):
        parts=urlsplit(self.path)
        params={k:v[0] for k,v in parse_qs(parts.query).items() if v}
        return ROUTES.get(parts.path,params.get("_hp","") if parts.path in ("/api/hp","/api/hp.py") else ""),params
    def reply(self,status,data=b"",ctype="application/json; charset=utf-8",cookies=(),location=None,extra_headers=()):
        if isinstance(data,str):data=data.encode()
        self.send_response(status)
        self.send_header("Content-Type",ctype);self.send_header("Cache-Control","no-store, private")
        self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Length",str(len(data)))
        pending=getattr(self,"_renewed_session_cookie",None)
        if pending and not any(c.startswith(SESSION_COOKIE+"=") for c in cookies):
            self.send_header("Set-Cookie",pending)
        self._renewed_session_cookie=None
        for c in cookies:self.send_header("Set-Cookie",c)
        if location:self.send_header("Location",location)
        for name,value in extra_headers:self.send_header(name,value)
        self.end_headers()
        if data:self.wfile.write(data)
    def json(self,status,data,cookies=()):
        self.reply(status,json.dumps(data,ensure_ascii=False),cookies=cookies)
    def auth_failure(self,e):
        data={"message":str(e)}
        headers=[]
        if e.retry_after is not None:
            data["retry_after"]=e.retry_after
            headers.append(("Retry-After",str(e.retry_after)))
        return self.reply(e.status,json.dumps(data,ensure_ascii=False),cookies=[cookie(SESSION_COOKIE,"",0),assistant_cookie(clear=True)] if e.status in (401,403) else (),extra_headers=headers)
    def redir(self,location,cookies=()):
        self.reply(303,cookies=cookies,location=location)
    def session_header(self):
        pending=getattr(self,"_renewed_session_cookie",None)
        return pending.split(";",1)[0] if pending else self.headers.get("Cookie","")
    def current(self,config,recheck=True):
        from rh_identity import check_functional_access
        return check_functional_access(session(config,self.session_header(),recheck=recheck,
                       renew=lambda value:setattr(self,"_renewed_session_cookie",value)))
    def current_rh(self,config):
        from rh_identity import check_functional_access
        return check_functional_access(session(config,self.session_header(),include_member=True,
                       renew=lambda value:setattr(self,"_renewed_session_cookie",value)))
    def do_GET(self):
        route,params=self.route()
        try:
            config=Config.load()
            if route=="login":
                header=self.headers.get("Cookie","")
                if read_cookie(header,SESSION_COOKIE):
                    try:
                        # Validate the encrypted session and current Discord roles on re-entry.
                        from rh_identity import check_functional_access
                        check_functional_access(session(config,header,force_recheck=True,
                            renew=lambda value:setattr(self,"_renewed_session_cookie",value)))
                    except AuthError as e:
                        if e.status!=401:raise
                        # Expired/invalid local session: start a new OAuth round-trip.
                        location,c=authorize(config)
                        return self.redir(location,[cookie(SESSION_COOKIE,"",0),c])
                    return self.redir("/painel")
                location,c=authorize(config);return self.redir(location,[c])
            if route=="callback":
                cookies=callback(config,params,self.headers.get("Cookie",""))
                return self.redir("/painel",list(cookies)+[assistant_cookie(secrets.token_urlsafe(24))])
            if route in ("panel","script","style"):
                actor=self.current(config)
                exigir_direcao_homologacao(actor)
                if homologacao() and route=="panel" and params.get("homologacao")!="1":
                    return self.reply(200,rh_cmo.gate(self.current_rh(config),preview_mode=True),"text/html; charset=utf-8")
                if not homologacao() and route in ("panel","script"):
                    repo=SupabaseRepository()
                    record=rh_cmo.signed(actor,repo)
                    if not record:
                        if route=="script":return self.json(403,{"message":"Assine o regulamento oficial."})
                        return self.reply(200,rh_cmo.gate(self.current_rh(config),repo),"text/html; charset=utf-8")
                    if route=="panel":
                        try:rh_cmo.ensure_card(repo,actor,record)
                        except RepositoryError:pass
                filenames={"panel":("index.html","text/html; charset=utf-8"),"script":("script.js","text/javascript; charset=utf-8"),"style":("style.css","text/css; charset=utf-8")}
                filename,ctype=filenames[route]
                source=(ROOT/filename).read_text(encoding="utf-8")
                if route=="panel":source=panel_html(source,actor["access"])
                extra_cookies=[]
                if route=="script":
                    source=panel_script(source,actor["access"],actor["signature_roles"],actor.get("rh_direction",False),actor["discord_id"])
                    if actor["access"]=="admin" and set(actor["signature_roles"])&{"director","directress"}:
                        marker=read_cookie(self.headers.get("Cookie",""),ASSISTANT_COOKIE)
                        if not isinstance(marker,str) or not re.fullmatch(r"[A-Za-z0-9_-]{32}",marker):
                            marker=secrets.token_urlsafe(24)
                            extra_cookies.append(assistant_cookie(marker))
                        namespace=hashlib.sha256((str(actor["discord_id"])+":"+marker).encode()).hexdigest()
                        source="const HP_ASSISTANT_SESSION = "+json.dumps(namespace)+";\n"+source
                return self.reply(200,source,ctype,cookies=extra_cookies)
            if route=="session":
                return self.json(200,self.current(config))
            return self.json(404,{"message":"Rota não encontrada."})
        except AuthError as e:
            expired=cookie(SESSION_COOKIE,"",0)
            if route in ("login","callback","panel"):
                return self.redir("/?erro="+("indisponivel" if e.status==503 else "acesso")+("&aguarde="+str(e.retry_after) if e.retry_after is not None else ""),[expired,cookie(STATE_COOKIE,"",0)] if e.status!=503 else [cookie(STATE_COOKIE,"",0)])
            return self.auth_failure(e)
        except PermissionError as e:return self.json(403,{"message":str(e)})
        except RepositoryError as e:return self.json(503,{"message":str(e)})
        except Exception:
            return self.json(500,{"message":"Não foi possível concluir a solicitação."})
    def do_POST(self):
        route,_=self.route()
        try:
            config=Config.load()
            if self.headers.get("Origin")!=config.origin:
                return self.json(403,{"message":"Origem da solicitação não autorizada."})
            if route=="logout":
                return self.json(200,{"ok":True},[cookie(SESSION_COOKIE,"",0),assistant_cookie(clear=True)])
            actor=self.current_rh(config) if route in ("rh","cmo") else self.current(config)
            if route not in ("pdf","send","vaccination","pregnancy","repasse","rh","presence","cmo"):
                return self.json(404,{"message":"Rota não encontrada."})
            exigir_direcao_homologacao(actor)
            if homologacao() and route=="send":raise PermissionError("Publicação no Discord bloqueada na homologação.")
            if route!="cmo" and not homologacao():rh_cmo.require_signed(actor)
            if route in ("vaccination","pregnancy") and actor["access"]!="admin":
                return self.json(403,{"message":"Operação exclusiva do cargo AdministrativoHP."})
            if route=="repasse" and actor["access"] not in ("admin","pharmacy"):
                return self.json(403,{"message":"Operação financeira não autorizada."})
            if route in ("pdf","send") and actor["access"]!="admin" and not set(actor.get("signature_roles",[]))&{"aero","soc"}:
                return self.json(403,{"message":"Operação de documentos não autorizada."})
            n=int(self.headers.get("Content-Length","0"))
            if route=="send":
                if not 0<n<=MAX_PDF_BYTES or self.headers.get("Content-Type","")!="application/pdf":
                    raise ValueError("PDF inválido ou grande demais.")
                ticket=self.headers.get("X-HP-PDF-Ticket","")
                if not ticket or len(ticket)>4096:raise ValueError("Documento não autorizado.")
                ticket_data=unseal(config,ticket,"pdf_ticket")
                if ticket_data.get("second") is True:
                    raise PermissionError("Segunda via: utilize a nova consulta em Documentos HP-SUL.")
                if ticket_data.get("key")==surgery.PROTOCOL_CODE:
                    surgery.require_release()
                    from rh_document_controls import identity_for
                    if surgery.PROTOCOL_CODE not in protocol_scope(identity_for(self.current_rh(config),SupabaseRepository())):
                        raise PermissionError("Envio exclusivo da Psicologia e Direção.")
                repo=SupabaseRepository()
                return self.json(200,send_pdf(config,actor,ticket,self.rfile.read(n),repo=repo))
            if not 0<n<=65536:raise ValueError("Dados inválidos.")
            if self.headers.get("Content-Type","").split(";")[0].strip()!="application/json":
                raise ValueError("Formato de dados inválido.")
            payload=json.loads(self.rfile.read(n))
            if not isinstance(payload,dict):raise ValueError("Dados inválidos.")
            if route=="cmo":
                return self.json(200,rh_cmo.action(payload,actor,preview_mode=homologacao()))
            if route=="presence":
                return self.json(200,presence_action(config,payload,actor))
            if route=="rh":
                if str(payload.get("action","")).startswith("assistant_"):
                    if homologacao() and payload.get("action") in ("assistant_save","assistant_review_link","assistant_review_discard"):
                        raise PermissionError("Alteração bloqueada na homologação.")
                    from rh_assistant import action as assistant_action
                    try:return self.json(200,assistant_action(payload,actor,record_unanswered=not homologacao()))
                    except PermissionError:return self.json(403,{"message":"Acesso ao assistente não autorizado."})
                    except ValueError as e:return self.json(400,{"message":str(e) if payload.get("action")=="assistant_save" else "Pergunta ou consulta inválida."})
                    except Exception:return self.json(503,{"message":"Não foi possível confirmar a informação. Consulte o SIS-HPSUL."})
                if str(payload.get("action","")).startswith("monthly_award_"):
                    if homologacao():raise PermissionError("Destaque bloqueado na homologação.")
                    from rh_monthly_award import action as award_action
                    return self.json(200,award_action(payload,actor))
                if str(payload.get("action","")).startswith("discord_config_"):
                    from rh_discord_config import action as discord_config_action
                    return self.json(200,discord_config_action(payload,actor))
                if str(payload.get("action","")).startswith("course_grouped_migration_"):
                    if homologacao():raise PermissionError("Migração bloqueada na homologação.")
                    from rh_course_grouped_migration import action as course_migration_action
                    return self.json(200,course_migration_action(payload,actor))
                if str(payload.get("action","")).startswith("patient_grouped_migration_"):
                    from rh_patient_grouped_migration import migration_action
                    if homologacao():raise PermissionError("Migracao bloqueada na homologação.")
                    return self.json(200,migration_action(payload,actor))
                if payload.get("action") in ("availability_list","availability_set"):
                    if homologacao() and payload["action"]=="availability_set":raise PermissionError("Alteração bloqueada na homologação.")
                    return self.json(200,availability.action(payload,actor))
                if payload.get("action")=="surgery_authorization":
                    availability.require(SupabaseRepository(),["servico:autorizacao_cirurgica","item:"+str(payload.get("procedimento",""))])
                    return self.json(200,surgery.authorization_lookup(payload,actor))
                if str(payload.get("action","")).startswith("manual_certificate_"):
                    raise PermissionError("Certificação manual substituída pela segunda via de certificados emitidos.")
                if str(payload.get("action","")).startswith(("copy_certificate_","copy_hospital_")):
                    if homologacao() and not str(payload["action"]).endswith("_lookup"):raise PermissionError("Emissão bloqueada na homologação.")
                    repo=SupabaseRepository()
                    if payload["action"].startswith("copy_certificate_"):
                        from rh_certificate_copy import action as copy_action
                        result=copy_action(payload,actor,repo)
                    else:
                        from rh_hospital_copy import action as copy_action
                        result=copy_action(payload,actor,repo,validate_document_fields)
                    if isinstance(result,bytes):return self.reply(200,result,"application/pdf")
                    return self.json(200,result)
                if payload.get("action") in ("certificate_reprint_lookup","certificate_reprint_generate"):
                    raise PermissionError("Segunda via: utilize a nova consulta de certificados.")
                if str(payload.get("action","")).startswith(("protocol_","psychology_")):
                    return self.json(200,protocol_action(payload,actor))
                if payload.get("action") in ("prontuario_list","prontuario_complemento","prontuario_cirurgias"):
                    return self.json(200,records_action(payload,actor))
                if payload=={"action":"identity"}:
                    row=rh_synchronize(actor)
                    return self.json(200,refresh_permissions(rh_public_identity(row,actor),SupabaseRepository(),actor))
                if payload.get("action") in ("absence_list","absence_register","absence_update","absence_publish"):
                    return self.json(200,absence_action(payload,actor))
                if payload.get("action") in ("course_list","course_request","course_response","course_instructor_list","course_analyze","course_complete","course_certificate","course_certificate_download","course_certificate_finish","course_publish") or payload.get("action") in tuple(SPECIALIZATION_FIELDS):
                    result=courses_action(payload,actor)
                    if isinstance(result,bytes):return self.reply(200,result,"application/pdf")
                    return self.json(200,result)
                if payload.get("action") in ("admissions_list","admissions_ack"):
                    return self.json(200,admissions_action(payload,actor))
                if payload.get("action") in ("progression_list","progression_ack"):
                    return self.json(200,progression_action(payload,actor))
                if payload.get("action") in ("my_record","staff_record"):
                    return self.json(200,record_action(payload,actor))
                if payload.get("action")=="staff_board":
                    return self.json(200,{**staff_board(payload,actor),"presence_grant":presence_grant(config,actor)})
                if payload=={"action":"presence_authorize"}:
                    return self.json(200,presence_authorize(config,actor))
                if payload.get("action") in ("movement_context","movement_register","movement_confirm","movement_publish","movement_cmo_remove"):
                    return self.json(200,movement_action(config,payload,actor))
                raise ValueError("Operação de RH inválida.")
            if route=="repasse":
                result=finance_action(payload,actor)
                if isinstance(result,bytes):return self.reply(200,result,"application/pdf")
                return self.json(200,result)
            if route=="pdf":
                key=payload.get("key")
                second=payload.get("second",False)
                if not isinstance(second,bool):raise ValueError("Segunda via inválida.")
                if second:raise PermissionError("Segunda via: utilize a nova consulta em Documentos HP-SUL.")
                if not isinstance(key,str):raise ValueError("Documento inválido.")
                if key in COURSES:
                    raise PermissionError("Use a certificação com consulta de ID em Formação e Certificação.")
                if key in CLINICAL_TITLES:
                    availability.require_document(SupabaseRepository(),key,second)
                    if second or set(payload)-{"key","second","values"}:raise ValueError("Emissão inválida.")
                    issued=datetime.now(TZ)
                    values=payload.get("values")
                    pdf=render_clinical(key,values,actor,issued)
                    if key=="blood":SupabaseRepository().register_blood_type(values,{**actor,"name":values["medico_nome"].strip()})
                    ticket=make_ticket(config,actor,key,False,pdf,values,issued)
                    return self.reply(200,pdf,"application/pdf",extra_headers=[("X-HP-PDF-Ticket",ticket)])
                if actor["access"]!="admin":raise PermissionError("Documento exclusivo do cargo AdministrativoHP.")
                if key not in REQUIRED_FIELDS:raise ValueError("Documento inválido.")
                if not second or payload.get("action")!="search":
                    availability.require_document(SupabaseRepository(),key,second,payload.get("values"))
                if second:
                    if key not in SECOND:raise ValueError("Documento sem segunda via disponível.")
                    # Reprints accept only the lookup identity, never editable document data.
                    if payload.get("action")=="search":
                        if set(payload)-{"key","second","action","id_paciente","offset"}:raise ValueError("Busca inválida.")
                        repo=SupabaseRepository()
                        return self.json(200,clinical_reprint(self.current_rh(config),repo,key,payload.get("id_paciente"),payload.get("offset",0)))
                    if set(payload)-{"key","second","id_paciente","document_id"}:raise ValueError("A segunda via não permite editar os dados originais.")
                    repo=SupabaseRepository()
                    if not payload.get("document_id"):raise ValueError("Selecione o documento original.")
                    row=clinical_reprint(self.current_rh(config),repo,key,payload.get("id_paciente"),doc=payload.get("document_id"))
                    if not row:return self.json(404,{"message":"Não existe registro deste documento para o ID informado."})
                    values=dict(row["dados_originais"])
                    values.update(medico_nome=row["medico_nome"],medico_fonte=row["fonte_assinatura"])
                    issued=datetime.fromisoformat(row["emitido_em"].replace("Z","+00:00"))
                    if issued.tzinfo is None:raise ValueError("Data original inválida.")
                    issued=issued.astimezone(TZ)
                    validate_document_fields(key,values)
                    if document_details(key,values,issued)["patient_id"]!=row["id_paciente"]:raise ValueError("Registro original inconsistente.")
                    # Original authorization is preserved, not re-selected by the current operator.
                    pdf=render_document(key,values,True,issued=issued,reissued=datetime.now(TZ))
                    ticket=make_ticket(config,actor,key,True,pdf,values,issued,documento_id=identifier(payload["document_id"]))
                else:
                    needs_protocol=key in REQUIRED_PROTOCOL
                    allowed_payload={"key","second","values","atendimento_id"} if needs_protocol else ({"key","second","values","prontuario"} if key in RECORD_TYPES else {"key","second","values"})
                    if set(payload)-allowed_payload:raise ValueError("Emissão inválida.")
                    if needs_protocol and not payload.get("atendimento_id"):raise ValueError("Conclua o Protocolo de Atendimento Clínico antes da emissão.")
                    note=note_fields(payload.get("prontuario"),required=key in REQUIRED_RECORDS) if key in RECORD_TYPES and not needs_protocol else None
                    values=payload.get("values")
                    validate_document_fields(key,values)
                    validate_signature_access(values,actor)
                    issued=datetime.now(TZ)
                    if key in SECOND:
                        repo=SupabaseRepository()
                        if key=="vaccination":
                            # Read the saved vaccination history on the server; do not trust vaccine rows from the browser.
                            saved=repo.vaccination(values["id_crianca"])
                            if saved is None:raise ValueError("Busque e salve a carteira de vacinação antes de emitir.")
                            if not saved.get("tipagem_id") or saved.get("tipo_sanguineo") not in BLOOD_TYPES or not saved.get("alergias"):raise ValueError("Registre a tipagem sanguínea e o teste alérgico antes de emitir.")
                            values={**saved,"medico_nome":values["medico_nome"],"medico_fonte":values["medico_fonte"]}
                            validate_document_fields(key,values)
                        # Only fields used by the renderer are archived. No PDFs or unrelated form data.
                        allowed=(set(MAPS[key]["fields"])-{"issued","validity"})|{"medico_nome","medico_fonte","parecer"}
                        values={name:str(value or "").strip() for name,value in values.items() if name in allowed and isinstance(value,(str,int,float)) and not isinstance(value,bool)}
                        validate_document_fields(key,values)
                    if key=="gestante":
                        # Use the persisted active pregnancy, never the browser's historical rows.
                        saved_pregnancy=SupabaseRepository().pregnancy(str(values["id"]).strip())
                        if not saved_pregnancy or not saved_pregnancy.get("gestacao_id"):
                            raise ValueError("Salve a carteirinha da gestante antes da emissão.")
                        values={**saved_pregnancy["fields"],"medico_nome":values["medico_nome"],"medico_fonte":values["medico_fonte"]}
                        validate_document_fields(key,values)
                    if key in RECORD_TYPES or needs_protocol:
                        allowed=(set(MAPS[key]["fields"])-{"issued","validity"})|{"medico_nome","medico_fonte","parecer"}
                        if key==surgery.PROTOCOL_CODE:allowed.add("procedimento")
                        values={name:value for name,value in values.items() if name in allowed}
                    if key in REQUIRED_RECORDS or key==surgery.PROTOCOL_CODE:
                        values["observacoes"]=ARCHIVE_NOTICE
                    if key=="birth":
                        if note is None:
                            raise ValueError("Informe o laudo interno antes de gerar o documento.")
                        birth_id=str(values["id_bebe"]).strip()
                        found=repo._request("rpc/hp_birth_original_existe_v1",payload={
                            "p_func":actor["discord_id"],"p_paciente":birth_id})
                        if type(found) is not bool:
                            raise RepositoryError("Não foi possível verificar o Laudo de Nascimento original.")
                        if found:
                            raise ValueError("Laudo de Nascimento já emitido. Solicite segunda via.")
                    pdf=render_document(key,values,False,issued=issued)
                    ticket=make_ticket(config,actor,key,False,pdf,values,issued,prontuario=note is not None or needs_protocol)
                    original=None
                    if key in SECOND:
                        details=document_details(key,values,issued)
                        original={"tipo_documento":key,"id_paciente":details["patient_id"],"nome_paciente":details["patient"],"dados_originais":values,"medico_nome":details["doctor"],"medico_discord_id":actor["discord_id"],"fonte_assinatura":values["medico_fonte"],"emitido_em":issued.isoformat()}
                    if needs_protocol:
                        receipt=issue_protocol(self.current_rh(config),SupabaseRepository(),key,payload["atendimento_id"],document_details(key,values,issued),issued,values,original)
                        if receipt.get("repetido") is True:
                            if key in ("adoption","weapons","apprentice",surgery.PROTOCOL_CODE):
                                raise RepositoryError("Laudo original já emitido. Não é permitido gerar outro.")
                            issued=datetime.fromisoformat(receipt["emitido_em"].replace("Z","+00:00")).astimezone(TZ)
                            pdf=render_document(key,values,False,issued=issued)
                            ticket=make_ticket(config,actor,key,False,pdf,values,issued,prontuario=True)
                        # The immutable protocol/document pair identifies this emission.
                        ticket=make_ticket(config,actor,key,False,pdf,values,issued,prontuario=True,atendimento_id=identifier(payload["atendimento_id"]))
                    elif note is not None:
                        registered=register_record(self.current_rh(config),SupabaseRepository(),key,document_details(key,values,issued),issued,note,original)
                        if key=="birth":
                            try: document_id=identifier(registered.get("documento_id"))
                            except ValueError: raise RepositoryError("Documento registrado, mas o vínculo da emissão não foi confirmado. Consulte a Direção.") from None
                            ticket=make_ticket(config,actor,key,False,pdf,values,issued,prontuario=True,documento_id=document_id)
                    elif original is not None:
                        repo.save_emitted_document(original)
                return self.reply(200,pdf,"application/pdf",extra_headers=[("X-HP-PDF-Ticket",ticket)])
            repo=SupabaseRepository()
            rh_actor=self.current_rh(config)
            from rh_document_controls import identity_for
            if ("pediatria" if route=="vaccination" else "prenatal") not in protocol_scope(identity_for(rh_actor,repo)):
                raise PermissionError("Histórico exclusivo da especialidade responsável.")
            if payload.get("action")=="save":
                availability.require_document(repo,"vaccination" if route=="vaccination" else "gestante")
                validate_signature_access(payload.get("values"),actor)
                verify_care_history(rh_actor,repo,route,payload.get("atendimento_id"),payload.get("values"))
            if payload.get("action")=="load":
                code="pediatria" if route=="vaccination" else "prenatal"
                profile=patient_profile(repo,code,payload.get("id"),rh_actor["discord_id"])
                result=history_action(route,{"action":"load","id":profile["id_paciente"]},actor,repo)
                if route=="pregnancy":
                    result["fields"]={**(result.get("fields") or {}),**({"nome":profile["nome_paciente"]} if profile.get("nome_paciente") else {}),**({"telefone":profile["telefone"]} if profile.get("telefone") else {}),"id":profile["id_paciente"]}
                return self.json(200,result)
            return self.json(200,history_action(route,payload,actor,repo))
        except AuthError as e:
            return self.auth_failure(e)
        except PermissionError as e:return self.json(403,{"message":str(e)})
        except CatalogConflict as e:return self.json(409,{"message":str(e),"code":"catalog_changed"})
        except SurgicalSaleRejection as e:return self.json(400,{"message":str(e)})
        except SecondCopySaleRejection as e:return self.json(409,{"message":str(e),"code":"second_copy_changed"})
        except RepositoryError as e:return self.json(409,{"message":str(e)})
        except DeliveryError as e:return self.json(502,{"message":str(e)})
        except (ValueError,TypeError,KeyError) as e:return self.json(400,{"message":str(e)})
        except Exception:return self.json(500,{"message":"Não foi possível concluir a solicitação."})
