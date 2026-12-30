"""Immutable in-game clinical consultations; authorization is checked again by SQL."""
import os
import rh_surgery_draft as surgery
from rh_document_controls import identity_for, active, identifier, patient_id, city_id
from supabase_repository import SupabaseRepository, RepositoryError

GROUPS = {
    "Psicólogo": {"psicologia","adoption","weapons","apprentice"},
    "Obstetra": {"obstetricia","prenatal"},
    "Pediatra": {"pediatria"},
}
CODES = set().union(*GROUPS.values())
REQUIRED_PROTOCOL = {"adoption":"adoption","weapons":"weapons","apprentice":"apprentice",
                     "ultra3":"prenatal","ultra6":"prenatal","gestante":"prenatal",
                     "vaccination":"pediatria","pregnancyTest":"obstetricia",surgery.PROTOCOL_CODE:surgery.PROTOCOL_CODE}
DIRECTION = {"Diretor","Diretora"}

def protocol_scope(identity):
    if not active(identity): return set()
    role=identity.get("cargo")
    scope=set(CODES if role in DIRECTION else GROUPS.get(role,set()))
    if surgery.ENABLED and role in DIRECTION | {"Psicólogo"}: scope.add(surgery.PROTOCOL_CODE)
    return scope

def clean_text(value, limit):
    if not isinstance(value,str) or not 1<=len(value.strip())<=limit or "\x00" in value:
        raise ValueError("Preencha os campos do atendimento corretamente.")
    return value.strip()

def result_dict(result):
    if not isinstance(result,dict):
        raise RepositoryError("Atendimento não confirmado.")
    return result

REGISTRY_CODES={"pediatria","obstetricia","prenatal"}
PSYCHOLOGY_DOCUMENTS={"adoption","weapons","apprentice"}

def patient_profile(repo,code,value,uid):
    if code==surgery.PROTOCOL_CODE:return surgery.patient_history(repo,uid,value)
    if code not in REGISTRY_CODES:raise ValueError("Cadastro não aplicável.")
    city=city_id(value)
    if not city.lstrip("0"):raise ValueError("Informe um ID válido.")
    profile=result_dict(repo._request("rpc/hp_atendimento_perfil_v1",payload={"p_func":uid,"p_codigo":code,"p_paciente":city}))
    if city_id(profile.get("id_paciente")).lstrip("0")!=city.lstrip("0"):
        raise RepositoryError("Cadastro divergente.")
    return {k:profile.get(k) for k in ("id_paciente","nome_paciente","telefone")}

def verify_registry_identity(repo,code,city,name,uid):
    profile=patient_profile(repo,code,city,uid)
    if profile["id_paciente"]!=city or (profile["nome_paciente"] and profile["nome_paciente"].casefold()!=name.casefold()):
        raise ValueError("Identificação divergente. Consulte novamente o cadastro pelo ID.")
    return profile

def protocol_action(payload, actor, repo=None):
    schemas={
        "protocol_activity":{"action","id"},
        "protocol_pending_list":{"action"},
        "protocol_pending_decide":{"action","id","decision","reason"},
        "protocol_start":{"action","codigo","id_paciente","nome_paciente"},
        "protocol_patient":{"action","codigo","id_paciente"},
        "psychology_status":{"action","codigo","id_paciente"},
        "psychology_start":{"action","codigo","id_paciente","nome_paciente","modalidade","estabelecimento","anterior"},
        "protocol_finish":{"action","id","respostas","laudo"},
        "protocol_recover":{"action","codigo","id_paciente"},
        "protocol_manage_read":{"action","codigo"},
        "protocol_manage_save":{"action","codigo","versao","questoes"},
    }
    action=payload.get("action")
    if action not in schemas or set(payload)!=schemas[action]:
        raise ValueError("Operação de atendimento inválida.")
    repo=repo or SupabaseRepository()
    identity=identity_for(actor,repo)
    scope=protocol_scope(identity)
    if not scope: raise PermissionError("Atendimento exclusivo da especialidade ou Direção.")
    uid=actor["discord_id"]
    preview=os.environ.get("VERCEL_ENV")=="preview" or os.environ.get("HP_HOMOLOGACAO")=="1"
    if action=="protocol_activity":
        if preview:return {"ok":True}
        return {"ok":repo._request("rpc/hp_atendimento_atividade_registrar_v1",payload={"p_func":uid,"p_id":identifier(payload["id"])}) is True}
    if action in ("protocol_pending_list","protocol_pending_decide"):
        if identity["cargo"] not in DIRECTION:raise PermissionError("Exclusivo da Direção.")
        params={"p_func":uid,"p_acao":"listar"}
        if action=="protocol_pending_decide":
            if preview:raise PermissionError("Alteração de atendimentos pendentes bloqueada na homologação.")
            decision=payload["decision"]
            if decision not in ("manter","excluir"):raise ValueError("Decisão inválida.")
            params.update(p_acao=decision,p_id=identifier(payload["id"]),p_motivo=clean_text(payload["reason"],500) if decision=="excluir" else None)
        return result_dict(repo._request("rpc/hp_atendimento_pendentes_v1",payload=params))
    if action.startswith("protocol_manage"):
        if identity["cargo"] not in DIRECTION or not identity.get("permissoes",{}).get("gerenciar_provas"):
            raise PermissionError("Gerenciamento exclusivo da Direção.")
        code=payload["codigo"]
        if code not in CODES|{"puzzles"}|({surgery.PROTOCOL_CODE} if surgery.ENABLED else set()): raise ValueError("Protocolo inválido.")
        base=None; questions=None
        if action.endswith("save"):
            base=payload["versao"]
            questions=payload["questoes"]
            if type(base) is not int or base<1 or not isinstance(questions,list): raise ValueError("Versão inválida.")
            expected=len(surgery.QUESTIONS) if code==surgery.PROTOCOL_CODE else 15 if code in GROUPS["Psicólogo"] else 20
            if (code=="puzzles" and not 15<=len(questions)<=100) or (code!="puzzles" and len(questions)!=expected):
                raise ValueError("Quantidade de perguntas inválida.")
            fields={"pergunta","esperada"} if code=="puzzles" else {"pergunta"}
            seen=set(); normalized=[]
            for q in questions:
                if not isinstance(q,dict) or set(q)!=fields: raise ValueError("Pergunta inválida.")
                nq={k:clean_text(v,500 if k=="pergunta" else 250) for k,v in q.items()}
                if nq["pergunta"].casefold() in seen: raise ValueError("Pergunta duplicada.")
                seen.add(nq["pergunta"].casefold()); normalized.append(nq)
            if code==surgery.PROTOCOL_CODE and normalized[0]["pergunta"]!=surgery.QUESTIONS[0]:
                raise ValueError("A pergunta de identificação do procedimento permanece protegida.")
            questions=normalized
        return result_dict(repo._request("rpc/hp_pre_cirurgica_gerenciar_v1" if code==surgery.PROTOCOL_CODE else "rpc/hp_protocolo_gerenciar",payload={"p_func":uid,"p_codigo":code,"p_base":base,"p_questoes":questions}))
    if action=="psychology_status":
        code=payload["codigo"];city=city_id(payload["id_paciente"])
        if code not in scope or code not in PSYCHOLOGY_DOCUMENTS:raise PermissionError("Atendimento exclusivo da Psicologia.")
        if not city.lstrip("0"):raise ValueError("Informe um ID válido.")
        data=result_dict(repo._request("rpc/hp_psicologia_estado_v2",payload={"p_func":uid,"p_tipo":code,"p_paciente":city}))
        if type(data.get("vigente")) is not bool:raise RepositoryError("Validade indisponível.")
        return {k:data.get(k) for k in ("original_emitido_em","ultima_avaliacao_em","valido_ate","vigente","estabelecimento")}
    if action=="protocol_patient":
        if payload["codigo"] not in scope:raise PermissionError("Especialidade não autorizada.")
        return patient_profile(repo,payload["codigo"],payload["id_paciente"],uid)
    if action=="protocol_recover":
        code=payload["codigo"]; city=patient_id(payload["id_paciente"])
        if code not in scope or code not in set(REQUIRED_PROTOCOL.values()): raise PermissionError("Recuperação exclusiva de atendimento vinculado à emissão.")
        if code in REGISTRY_CODES:city=patient_profile(repo,code,city,uid)["id_paciente"]
        rpc="rpc/hp_pre_cirurgica_recuperar_v1" if code==surgery.PROTOCOL_CODE else "rpc/hp_atendimento_recuperar"
        data=result_dict(repo._request(rpc,payload={"p_func":uid,"p_codigo":code,"p_paciente":city}))
        if not isinstance(data.get("rows"),list):raise RepositoryError("Atendimentos indisponíveis.")
        rows=[]
        for row in data["rows"]:
            if row.get("codigo")!=code or str(row.get("id_paciente","")).strip().lstrip("0")!=city.lstrip("0") or not row.get("finalizado_em"):
                raise RepositoryError("Atendimento divergente.")
            identifier(row.get("id"))
            clean={k:row.get(k) for k in ("id","codigo","id_paciente","nome_paciente","laudo","atendimento","iniciado_em","finalizado_em")}
            if code in REGISTRY_CODES:clean["id_cadastro"]=city
            if code==surgery.PROTOCOL_CODE:
                if row.get("procedimento") not in surgery.PROCEDURE_NAMES:raise RepositoryError("Procedimento divergente.")
                clean["procedimento"]=row["procedimento"]
            rows.append(clean)
        return {"rows":rows}
    if action in ("protocol_start","psychology_start","protocol_recover"):
        from rh_availability import require, PROTOCOL_ITEMS
        require(repo,["item:"+c for c in PROTOCOL_ITEMS.get(payload["codigo"],())])
    if action=="psychology_start":
        code=payload["codigo"];city=city_id(payload["id_paciente"]);name=clean_text(payload["nome_paciente"],150)
        mode=payload["modalidade"]
        if code not in scope or code not in PSYCHOLOGY_DOCUMENTS:raise PermissionError("Atendimento exclusivo da Psicologia.")
        if not city.lstrip("0") or mode not in ("emissao","reavaliacao","mudanca_estabelecimento"):
            raise ValueError("Atendimento inválido.")
        establishment=clean_text(payload["estabelecimento"],150) if payload["estabelecimento"] is not None else None
        previous=clean_text(payload["anterior"],150) if payload["anterior"] is not None else None
        if (code=="apprentice") != bool(establishment) or (mode!="mudanca_estabelecimento" and previous is not None) or (mode=="mudanca_estabelecimento" and code!="apprentice") or (mode!="emissao" and code=="adoption"):
            raise ValueError("Informe o estabelecimento e o motivo corretamente.")
        result=result_dict(repo._request("rpc/hp_psicologia_iniciar_v2",payload={"p_func":uid,"p_codigo":code,"p_paciente":city,"p_nome":name,"p_modalidade":mode,"p_estabelecimento":establishment,"p_anterior":previous}))
        if result.get("modalidade")!=mode or result.get("codigo")!=code:raise RepositoryError("Modalidade divergente.")
    elif action=="protocol_start":
        if payload["codigo"] not in scope: raise PermissionError("Especialidade não autorizada.")
        code=payload["codigo"];city=patient_id(payload["id_paciente"]);name=clean_text(payload["nome_paciente"],150)
        if code=="apprentice":
            raise ValueError("Atualize a página e informe o estabelecimento no protocolo de Jovem Aprendiz.")
        if code in REGISTRY_CODES or code==surgery.PROTOCOL_CODE:
            if code==surgery.PROTOCOL_CODE:city=city_id(city).lstrip("0")
            profile=verify_registry_identity(repo,code,city,name,uid)
            name=profile["nome_paciente"] or name
        result=result_dict(repo._request("rpc/hp_pre_cirurgica_iniciar_v1" if code==surgery.PROTOCOL_CODE else "rpc/hp_atendimento_iniciar",payload={"p_func":uid,
            "p_codigo":code,"p_paciente":city,"p_nome":name}))
    else:
        responses=payload["respostas"]
        if not isinstance(responses,list) or len(responses) not in ({20,len(surgery.QUESTIONS)} if surgery.ENABLED else {20}): raise ValueError("Responda todas as perguntas do protocolo." if surgery.ENABLED else "Responda as 20 perguntas.")
        short=len(responses)==len(surgery.QUESTIONS)
        if short and responses[0] not in surgery.PROCEDURE_NAMES:raise ValueError("Selecione um procedimento cirúrgico válido.")
        result=result_dict(repo._request("rpc/hp_pre_cirurgica_finalizar_v1" if short else "rpc/hp_atendimento_finalizar",payload={"p_func":uid,
            "p_id":identifier(payload["id"]),"p_respostas":[clean_text(r,300) for r in responses],"p_laudo":clean_text(payload["laudo"],4000)}))
    if result.get("profissional_discord_id")!=uid or result.get("codigo") not in scope:
        raise RepositoryError("Atendimento divergente.")
    identifier(result.get("id"))
    expected=len(surgery.QUESTIONS) if result["codigo"]==surgery.PROTOCOL_CODE else 20
    if not isinstance(result.get("questoes"),list) or len(result["questoes"])!=expected:
        raise RepositoryError("Protocolo incompleto.")
    if action in ("protocol_start","psychology_start") and not result.get("finalizado_em") and not preview:
        if repo._request("rpc/hp_atendimento_atividade_registrar_v1",payload={"p_func":uid,"p_id":result["id"]}) is not True:
            raise RepositoryError("Atendimento indisponível. Atualize e tente novamente.")
    # No internal database metadata beyond the authenticated professional's own session.
    public={k:result.get(k) for k in ("id","codigo","id_paciente","nome_paciente","questoes","respostas","laudo","atendimento","iniciado_em","finalizado_em","modalidade","estabelecimento","estabelecimento_anterior")}
    if result["codigo"]==surgery.PROTOCOL_CODE:
        public["cirurgias_anteriores"]=surgery.patient_history(repo,uid,result["id_paciente"])["historico"]
    if result["codigo"]==surgery.PROTOCOL_CODE and result.get("finalizado_em"):
        if not isinstance(result.get("respostas"),list) or len(result["respostas"])!=expected or result["respostas"][0] not in surgery.PROCEDURE_NAMES:
            raise RepositoryError("Procedimento divergente.")
        public["procedimento"]=result["respostas"][0]
    if result["codigo"] in REGISTRY_CODES:
        profile=patient_profile(repo,result["codigo"],result["id_paciente"],uid)
        public["id_cadastro"]=profile["id_paciente"]
    return public

def issue_protocol(actor, repo, key, protocol_id, details, issued, values, original):
    code=REQUIRED_PROTOCOL.get(key)
    if not code or code not in protocol_scope(identity_for(actor,repo)):
        raise PermissionError("Emissão exclusiva da especialidade responsável.")
    if key in ("vaccination","pregnancyTest","ultra3","ultra6","gestante"):
        profile=verify_registry_identity(repo,code,details["patient_id"],details["patient"],actor["discord_id"])
        if profile.get("telefone") and values.get("telefone")!=profile["telefone"]:
            raise ValueError("Telefone divergente do cadastro existente.")
    rpc="rpc/hp_pre_cirurgica_emitir_v1" if key==surgery.PROTOCOL_CODE else "rpc/hp_atendimento_emitir"
    if key==surgery.PROTOCOL_CODE:surgery.validate_document(values)
    return result_dict(repo._request(rpc,payload={
        "p_func":actor["discord_id"],"p_id":identifier(protocol_id),"p_tipo":key,
        "p_paciente":patient_id(details["patient_id"]),"p_nome":clean_text(details["patient"],150),
        "p_emitido":issued.isoformat(),"p_dados":values,"p_original":original}))

def verify_prenatal_history(actor,repo,protocol_id,values):
    if not isinstance(values,dict):raise ValueError("Dados inválidos.")
    if "prenatal" not in protocol_scope(identity_for(actor,repo)):
        raise PermissionError("Pré-natal exclusivo da especialidade responsável.")
    ok=repo._request("rpc/hp_atendimento_verificar",payload={"p_func":actor["discord_id"],
        "p_id":identifier(protocol_id),"p_codigo":"prenatal","p_paciente":patient_id(values.get("id")),
        "p_nome":clean_text(values.get("nome"),150)})
    if ok is not True:raise PermissionError("Conclua o protocolo de pré-natal deste paciente.")

def verify_care_history(actor,repo,kind,protocol_id,values):
    if not isinstance(values,dict):raise ValueError("Dados inválidos.")
    code="pediatria" if kind=="vaccination" else "prenatal"
    if code not in protocol_scope(identity_for(actor,repo)):raise PermissionError("Atendimento exclusivo da especialidade responsável.")
    idkey,namekey=("id_crianca","nome_crianca") if kind=="vaccination" else ("id","nome")
    city=patient_id(values.get(idkey));name=clean_text(values.get(namekey),150)
    verify_registry_identity(repo,code,city,name,actor["discord_id"])
    ok=repo._request("rpc/hp_atendimento_verificar",payload={"p_func":actor["discord_id"],
        "p_id":identifier(protocol_id),"p_codigo":code,"p_paciente":city,"p_nome":name})
    if ok is not True:raise PermissionError("Conclua o protocolo de atendimento deste paciente.")
