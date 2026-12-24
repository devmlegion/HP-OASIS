"""Immutable in-game clinical consultations; authorization is checked again by SQL."""
from rh_document_controls import identity_for, active, identifier, patient_id
from supabase_repository import SupabaseRepository, RepositoryError

GROUPS = {
    "Psicólogo": {"psicologia","adoption","weapons","apprentice"},
    "Obstetra": {"obstetricia","prenatal"},
    "Pediatra": {"pediatria"},
}
CODES = set().union(*GROUPS.values())
REQUIRED_PROTOCOL = {"adoption":"adoption","weapons":"weapons","apprentice":"apprentice",
                     "ultra3":"prenatal","ultra6":"prenatal","gestante":"prenatal"}
DIRECTION = {"Diretor","Diretora"}

def protocol_scope(identity):
    if not active(identity): return set()
    role=identity.get("cargo")
    return set(CODES if role in DIRECTION else GROUPS.get(role,set()))

def clean_text(value, limit):
    if not isinstance(value,str) or not 1<=len(value.strip())<=limit or "\x00" in value:
        raise ValueError("Preencha os campos do atendimento corretamente.")
    return value.strip()

def result_dict(result):
    if not isinstance(result,dict):
        raise RepositoryError("Atendimento não confirmado.")
    return result

def protocol_action(payload, actor, repo=None):
    schemas={
        "protocol_start":{"action","codigo","id_paciente","nome_paciente"},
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
    if action.startswith("protocol_manage"):
        if identity["cargo"] not in DIRECTION or not identity.get("permissoes",{}).get("gerenciar_provas"):
            raise PermissionError("Gerenciamento exclusivo da Direção.")
        code=payload["codigo"]
        if code not in CODES|{"puzzles"}: raise ValueError("Protocolo inválido.")
        base=None; questions=None
        if action.endswith("save"):
            base=payload["versao"]
            questions=payload["questoes"]
            if type(base) is not int or base<1 or not isinstance(questions,list): raise ValueError("Versão inválida.")
            expected=15 if code in GROUPS["Psicólogo"] else 20
            if (code=="puzzles" and not 15<=len(questions)<=100) or (code!="puzzles" and len(questions)!=expected):
                raise ValueError("Quantidade de perguntas inválida.")
            fields={"pergunta","esperada"} if code=="puzzles" else {"pergunta"}
            seen=set(); normalized=[]
            for q in questions:
                if not isinstance(q,dict) or set(q)!=fields: raise ValueError("Pergunta inválida.")
                nq={k:clean_text(v,500 if k=="pergunta" else 250) for k,v in q.items()}
                if nq["pergunta"].casefold() in seen: raise ValueError("Pergunta duplicada.")
                seen.add(nq["pergunta"].casefold()); normalized.append(nq)
            questions=normalized
        return result_dict(repo._request("rpc/hp_protocolo_gerenciar",payload={"p_func":uid,"p_codigo":code,"p_base":base,"p_questoes":questions}))
    if action=="protocol_recover":
        code=payload["codigo"]; city=patient_id(payload["id_paciente"])
        if code not in scope or code not in set(REQUIRED_PROTOCOL.values()): raise PermissionError("Recuperação exclusiva de atendimento vinculado à emissão.")
        data=result_dict(repo._request("rpc/hp_atendimento_recuperar",payload={"p_func":uid,"p_codigo":code,"p_paciente":city}))
        if not isinstance(data.get("rows"),list):raise RepositoryError("Atendimentos indisponíveis.")
        rows=[]
        for row in data["rows"]:
            if row.get("codigo")!=code or row.get("id_paciente")!=city or not row.get("finalizado_em"):
                raise RepositoryError("Atendimento divergente.")
            identifier(row.get("id"))
            rows.append({k:row.get(k) for k in ("id","codigo","id_paciente","nome_paciente","laudo","atendimento","iniciado_em","finalizado_em")})
        return {"rows":rows}
    if action=="protocol_start":
        if payload["codigo"] not in scope: raise PermissionError("Especialidade não autorizada.")
        result=result_dict(repo._request("rpc/hp_atendimento_iniciar",payload={"p_func":uid,
            "p_codigo":payload["codigo"],"p_paciente":patient_id(payload["id_paciente"]),"p_nome":clean_text(payload["nome_paciente"],150)}))
    else:
        responses=payload["respostas"]
        if not isinstance(responses,list) or len(responses)!=20: raise ValueError("Responda as 20 perguntas.")
        result=result_dict(repo._request("rpc/hp_atendimento_finalizar",payload={"p_func":uid,
            "p_id":identifier(payload["id"]),"p_respostas":[clean_text(r,300) for r in responses],"p_laudo":clean_text(payload["laudo"],4000)}))
    if result.get("profissional_discord_id")!=uid or result.get("codigo") not in scope:
        raise RepositoryError("Atendimento divergente.")
    identifier(result.get("id"))
    if not isinstance(result.get("questoes"),list) or len(result["questoes"])!=20:
        raise RepositoryError("Protocolo incompleto.")
    # No internal database metadata beyond the authenticated professional's own session.
    return {k:result.get(k) for k in ("id","codigo","id_paciente","nome_paciente","questoes","respostas","laudo","atendimento","iniciado_em","finalizado_em")}

def issue_protocol(actor, repo, key, protocol_id, details, issued, values, original):
    code=REQUIRED_PROTOCOL.get(key)
    if not code or code not in protocol_scope(identity_for(actor,repo)):
        raise PermissionError("Emissão exclusiva da especialidade responsável.")
    return result_dict(repo._request("rpc/hp_atendimento_emitir",payload={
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
