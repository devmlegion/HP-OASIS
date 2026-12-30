"""Specialist training and assessments; certificate emission remains gated."""
SPECIALIZATIONS = {
    "psicologia": ("Especialização em Psicologia", "trainingPsicologia", "psicologo"),
    "obstetricia": ("Especialização em Obstetrícia", "trainingObstetricia", "obstetra"),
    "pediatria": ("Especialização em Pediatria", "trainingPediatria", "pediatra"),
    "cirurgia": ("Especialização em Cirurgia", "trainingCirurgia", "cirurgiao"),
    "anestesiologia": ("Especialização em Anestesiologia", "trainingAnestesiologia", "anestesista"),
}
ELIGIBLE = {
    "medico_residente", "instrutor_aeromedico", "instrutor_socorrista",
    "medico_especialista", "psicologo", "obstetra", "pediatra", "cirurgiao",
    "anestesista", "coordenador_medico", "medico_administrativo", "diretor", "diretora",
}

def prepared_courses(role, direction=False):
    return [
        {"codigo": code, "nome": name, "situacao": "em_breve", "disponivel": False,
         "grupo": "especializacao"}
        for code, (name, _, required) in SPECIALIZATIONS.items()
        if direction or role == required
    ]

def student_courses(role):
    return prepared_courses(role, True) if role in ELIGIBLE else []

# Theoretical questions and threshold are fixed by the approved policy.
QUESTION_COUNT = 10
MIN_CORRECT = 6
PRACTICAL_STATES = ("pendente", "aprovado", "reprovado")
MAX_REPORT = 2000

def assessment_result(correct=None, practical="pendente", report=None):
    """A partial assessment is never a final failure or approval."""
    if correct is not None and (type(correct) is not int or not 0 <= correct <= QUESTION_COUNT):
        raise ValueError("Informe uma quantidade de acertos entre 0 e 10.")
    if practical not in PRACTICAL_STATES:
        raise ValueError("Resultado prático inválido.")
    if report is not None and (not isinstance(report,str) or len(report) > MAX_REPORT):
        raise ValueError("Laudo inválido; utilize até 2000 caracteres.")
    if correct is None or practical == "pendente" or not (report or "").strip():
        return "pendente"
    return "aprovado" if correct >= MIN_CORRECT and practical == "aprovado" else "reprovado"

def assessment_policy():
    return {"questoes":QUESTION_COUNT,"minimo_acertos":MIN_CORRECT,"limite_laudo":MAX_REPORT}

from pathlib import Path
from uuid import UUID
import re

ASSETS = Path(__file__).resolve().parent / "assets" / "pdf"
MAX_PDF = 8 * 1024 * 1024

def guide_path(code):
    if code not in SPECIALIZATIONS:
        raise ValueError("Especialização inválida.")
    return ASSETS / "estudos" / (code + ".pdf")

def pdf_ready(path, pages=1):
    try:
        import fitz
        if not path.is_file() or not 0 < path.stat().st_size <= MAX_PDF:
            return False
        with fitz.open(path) as doc:
            return doc.is_pdf and not doc.needs_pass and len(doc)==pages
    except (OSError, ValueError, RuntimeError, ImportError):
        return False

def assets_ready(code):
    from training_documents import specialization_template_ready
    return pdf_ready(guide_path(code)) and specialization_template_ready(SPECIALIZATIONS[code][1])

def valid_uuid(value):
    try: return isinstance(value,str) and bool(UUID(value))
    except (ValueError, TypeError): return False

def availability(repo, options):
    from supabase_repository import RepositoryError
    from training_documents import SPECIALIZATION_FONTS
    if not options: return []
    codes={o["codigo"] for o in options}
    query="in.("+",".join(sorted(codes))+")"
    courses=repo._request("rh_cursos",{"codigo":query,"select":"codigo,ativo"})
    configs=repo._request("rh_especializacoes_config",{"curso_codigo":query,
        "select":"curso_codigo,cargo_especialista,prova_atual_id,total_questoes,minimo_acertos,certificado_liberado,fontes_certificado"})
    if not isinstance(courses,list) or not isinstance(configs,list):
        raise RepositoryError("Não foi possível consultar as especializações.")
    if any(r.get("codigo") not in codes for r in courses) or any(r.get("curso_codigo") not in codes for r in configs):
        raise RepositoryError("Configuração de especialização divergente.")
    active={r["codigo"] for r in courses if r.get("ativo") is True}
    ready={r["curso_codigo"] for r in configs if r["curso_codigo"] in active
           and valid_uuid(r.get("prova_atual_id"))
           and r.get("cargo_especialista")==SPECIALIZATIONS[r["curso_codigo"]][2]
           and r.get("total_questoes")==QUESTION_COUNT and r.get("minimo_acertos")==MIN_CORRECT
           and r.get("certificado_liberado") is True
           and isinstance(r.get("fontes_certificado"),list) and bool(r["fontes_certificado"])
           and all(isinstance(f,str) and f in SPECIALIZATION_FONTS for f in r["fontes_certificado"])
           and assets_ready(r["curso_codigo"])}
    return [{**o,"disponivel":o["codigo"] in ready,
             "situacao":"disponivel" if o["codigo"] in ready else "em_breve"} for o in options]

INSTITUTIONAL_COURSES={"diretor": {"psicologia","cirurgia","anestesiologia"},
                       "diretora": {"obstetricia","pediatria"}}
FOUNDING_DIRECTION={"diretor":"276886226378686464","diretora":"1004495605269282926"}

def founding_role(identity,actor):
    role={"Diretor":"diretor","Diretora":"diretora"}.get(identity.get("cargo"))
    if (role and identity.get("situacao") in ("ativo","ausente")
            and identity.get("permissoes",{}).get("acompanhar_cursos") is True
            and actor.get("discord_id")==FOUNDING_DIRECTION[role]):return role
    return None

def institutional_courses(repo, uid, role):
    from supabase_repository import RepositoryError
    allowed=INSTITUTIONAL_COURSES.get(role,set())
    if not allowed or not isinstance(uid,str) or not re.fullmatch(r"[0-9]{17,20}",uid):return set()
    rows=repo._request("rh_especializacoes_habilitacoes",{
        "funcionario_discord_id":"eq."+uid,
        "select":"funcionario_discord_id,curso_codigo,cargo_institucional","limit":6})
    if not isinstance(rows,list) or len(rows)>len(allowed) or any(
        not isinstance(r,dict) or r.get("funcionario_discord_id")!=uid
        or r.get("cargo_institucional")!=role or r.get("curso_codigo") not in allowed for r in rows):
        raise RepositoryError("Habilitações institucionais divergentes.")
    codes={r["curso_codigo"] for r in rows}
    if len(codes)!=len(rows):raise RepositoryError("Habilitações institucionais duplicadas.")
    return codes

def instructor_options(perms):
    # Management visibility is never an instructor authorization.
    return perms.get("especializacoes_instrutor", [] if perms.get("acompanhar_cursos") else perms.get("especializacoes_gestao",[]))

def refresh_permissions(identity, repo, actor=None):
    from supabase_repository import RepositoryError
    perms=identity["permissoes"]
    for key in ("especializacoes_aluno","especializacoes_gestao"):
        try: perms[key]=availability(repo,perms.get(key,[]))
        except RepositoryError: perms[key]=[{**c,"disponivel":False,"situacao":"em_breve"} for c in perms.get(key,[])]
    uid=(actor or {}).get("discord_id")
    direction_role={"Diretor":"diretor","Diretora":"diretora"}.get(identity.get("cargo"))
    # Recognition is attached to the person, not to their current job title.
    # The institutional recognition model currently supports the two founders.
    recognition_role=next((role for role,person in FOUNDING_DIRECTION.items() if person==uid),direction_role)
    codes=set()
    if recognition_role:
        try:
            codes=institutional_courses(repo,uid,recognition_role)
        except RepositoryError:
            # Do not allow requests when existing institutional rights cannot be checked.
            perms["especializacoes_aluno"]=[{**c,"disponivel":False,"situacao":"revisao_habilitacao"}
                                          for c in perms["especializacoes_aluno"]]
        else:
            perms["especializacoes_aluno"]=[{**c,"disponivel":False,"situacao":"habilitacao_institucional"}
                                          if c["codigo"] in codes else c for c in perms["especializacoes_aluno"]]
    if perms.get("acompanhar_cursos"):
        perms["especializacoes_instrutor"]=[c for c in perms["especializacoes_gestao"]
                                            if direction_role==recognition_role and c["codigo"] in codes]
    else:
        perms["especializacoes_instrutor"]=list(perms["especializacoes_gestao"])
    return identity

SAFE_EVALUATION="solicitacao_id,curso_codigo,fluxo_versao,avaliador_pratico_discord_id,designado_por_discord_id,decidido_por_discord_id,prova_id,acertos_teoricos,teorica_registrada_em,resultado_pratico,pratica_registrada_em,resultado_calculado,decisao_direcao,decidido_em,estagio_solicitado_em,estagio_aceito_em,consultas_realizadas"

def evaluation(repo,sid,code):
    from supabase_repository import RepositoryError
    rows=repo._request("rh_especializacoes_avaliacoes",{"solicitacao_id":"eq."+sid,
        "curso_codigo":"eq."+code,"select":SAFE_EVALUATION,"limit":2})
    if not isinstance(rows,list) or len(rows)>1 or any(
        r.get("solicitacao_id")!=sid or r.get("curso_codigo")!=code for r in rows):
        raise RepositoryError("Não foi possível confirmar as avaliações.")
    return rows[0] if rows else None

def assessment_view(repo,row,identity,actor,current):
    from supabase_repository import RepositoryError
    perms=identity["permissoes"];uid=actor["discord_id"];code=row["curso_codigo"]
    own=row["funcionario_discord_id"]==uid
    direction=bool(perms.get("acompanhar_cursos"))
    student=own and any(c["codigo"]==code for c in perms.get("especializacoes_aluno",[]))
    specialist=not own and any(c["codigo"]==code for c in instructor_options(perms))
    if not (own or direction or specialist): return {}
    a=evaluation(repo,row["id"],code) or {}
    v2=a.get("fluxo_versao")==2
    pending=a.get("decisao_direcao")=="pendente"
    scheduled=row["situacao"]=="agendado" and bool(row.get("agendado_em"))
    live=v2 and pending and scheduled
    theory=bool(a.get("teorica_registrada_em"))
    asked=bool(a.get("estagio_solicitado_em"))
    assigned=bool(a.get("avaliador_pratico_discord_id"))
    accepted=bool(a.get("estagio_aceito_em"))
    report=bool(a.get("pratica_registrada_em"))
    assigned_to_actor=a.get("avaliador_pratico_discord_id")==uid
    supervisor=specialist and assigned_to_actor
    confidential=direction and not own and not assigned_to_actor
    designator=a.get("designado_por_discord_id")==uid
    count=a.get("consultas_realizadas",0)
    result={"fluxo_versao":a.get("fluxo_versao"),"teorica_concluida":theory,"estagio_solicitado":asked,
            "supervisor_designado":assigned,"supervisor_responsavel":bool(supervisor),"estagio_aceito":accepted,"laudo_enviado":report,
            "consultas_realizadas":count,"decisao_direcao":a.get("decisao_direcao"),"decidido_em":a.get("decidido_em"),
            "pode_guia":bool(student and v2 and row["situacao"]!="cancelado" and pdf_ready(guide_path(code))),
            "pode_teorica":bool(student and live and not theory),
            "pode_solicitar_estagio":bool(student and live and theory and not asked),
            "pode_designar":bool(direction and not own and live and asked and not assigned),
            "pode_aceitar_estagio":bool(supervisor and live and assigned and not accepted),
            "pode_registrar_consulta":bool(supervisor and live and accepted and not report and count<5),
            "pode_enviar_laudo":bool(supervisor and live and accepted and not report and count==5),
            "pode_ver_laudos":bool(confidential and v2 and report),
            "pode_decidir":bool(confidential and designator and live and report and theory and count==5),
            "decisao_repetivel":bool(confidential and designator and v2 and not pending and a.get("decidido_por_discord_id")==uid)}
    # Display only the assigned supervisor's institutional name, never the Discord ID.
    if assigned and (own or direction or specialist):
        supervisor_id=a["avaliador_pratico_discord_id"]
        # A temporary lookup failure must not hide the course or its permitted actions.
        try:
            people=repo._request("rh_funcionarios",{"discord_id":"eq."+supervisor_id,
                "select":"discord_id,nome","limit":2})
        except RepositoryError:
            people=None
        if (isinstance(people,list) and len(people)==1 and isinstance(people[0],dict)
                and people[0].get("discord_id")==supervisor_id
                and isinstance(people[0].get("nome"),str) and people[0]["nome"].strip()):
            result["supervisor_nome"]=people[0]["nome"]
    if student or confidential: result["acertos_teoricos"]=a.get("acertos_teoricos")
    if confidential: result["resultado_calculado"]=a.get("resultado_calculado")
    return result

SPECIALIZATION_FIELDS={name:{"action","id",*fields} for name,fields in {
    "specialization_guide":(), "specialization_theory_open":(), "specialization_theory_submit":("respostas",),
    "specialization_stage_request":(), "specialization_supervisors":(), "specialization_designate":("id_cidade",),
    "specialization_stage_accept":(), "specialization_stage_consult":("chave",),
    "specialization_stage_report":("resultado","laudo"), "specialization_decide":("decisao","parecer"),
    "specialization_laudos":(), "specialization_certificate_generate":("fonte",),
    "specialization_certificate_download":(), "specialization_certificate_publish":(), "specialization_certificate_finish":()}.items()}

REPORT_FIELDS=("solicitacao_id","curso_codigo","funcionario_nome","funcionario_id_cidade","acertos_teoricos",
    "consultas_realizadas","resultado_pratico","resultado_calculado","supervisor_nome","laudo_supervisor",
    "laudo_enviado_em","designado_por_nome","decisao_direcao","parecer_direcao","decidido_por_nome","decidido_em")

def theory_response(result):
    from supabase_repository import RepositoryError
    if isinstance(result,dict) and result.get("total_questoes")==10 and result.get("minimo_acertos")==6:
        if result.get("situacao")=="concluida" and type(result.get("acertos")) is int and 0<=result["acertos"]<=10 and result.get("aprovado") is (result["acertos"]>=6):
            return {k:result[k] for k in ("situacao","acertos","aprovado","total_questoes","minimo_acertos")}
        if result.get("situacao")=="disponivel":
            qs=result.get("questoes")
            if isinstance(qs,list) and len(qs)==10 and all(isinstance(q,dict) and q.get("numero")==i and isinstance(q.get("enunciado"),str) and isinstance(q.get("alternativas"),list) and len(q["alternativas"])==4 and all(isinstance(x,str) for x in q["alternativas"]) for i,q in enumerate(qs,1)):
                return {"situacao":"disponivel","total_questoes":10,"minimo_acertos":6,
                    "questoes":[{k:q[k] for k in ("numero","enunciado","alternativas")} for q in qs]}
    raise RepositoryError("Prova não confirmada.")

SPECIALIZATION_FIELDS["specialization_record_list"]={"action","id_cidade","offset"}
SPECIALIZATION_FIELDS.update({
    "specialization_habilitation_list":{"action"},
    "specialization_habilitation_recognize":{"action","curso","parecer"},
    "specialization_habilitation_generate":{"action","curso"},
    "specialization_habilitation_download":{"action","curso"},
    "specialization_habilitation_publish":{"action","curso"},
})

def habilitation_records(repo,uid):
    from supabase_repository import RepositoryError
    if uid not in FOUNDING_DIRECTION.values():return []
    role=next(k for k,v in FOUNDING_DIRECTION.items() if v==uid)
    peer=FOUNDING_DIRECTION["diretora" if role=="diretor" else "diretor"]
    rows=repo._request("rh_especializacoes_habilitacoes",{
        "funcionario_discord_id":"eq."+uid,
        "select":"funcionario_discord_id,curso_codigo,cargo_institucional,autorizado_por_discord_id,registrado_em,certificado_emitido_em,discord_certificado_publicado_em,discord_certificado_entrega_incerta,discord_certificado_envio_em","limit":6})
    if not isinstance(rows,list) or len(rows)>len(INSTITUTIONAL_COURSES[role]) or any(
        not isinstance(r,dict) or r.get("funcionario_discord_id")!=uid or r.get("cargo_institucional")!=role
        or r.get("autorizado_por_discord_id")!=peer or r.get("curso_codigo") not in INSTITUTIONAL_COURSES[role]
        or not isinstance(r.get("registrado_em"),str)
        or any(r.get(k) is not None and not isinstance(r[k],str) for k in ("certificado_emitido_em","discord_certificado_publicado_em","discord_certificado_envio_em"))
        or type(r.get("discord_certificado_entrega_incerta",False)) is not bool for r in rows):
        raise RepositoryError("Registro de habilitação divergente.")
    if len({r["curso_codigo"] for r in rows})!=len(rows):raise RepositoryError("Habilitações duplicadas.")
    return [{"curso_codigo":r["curso_codigo"],"curso":SPECIALIZATIONS[r["curso_codigo"]][0],
             "registrado_em":r["registrado_em"],"autorizado_por":"Diretora" if role=="diretor" else "Diretor",
             "certificado_emitido":bool(r.get("certificado_emitido_em")),"publicado":bool(r.get("discord_certificado_publicado_em")),
             "entrega_incerta":r.get("discord_certificado_entrega_incerta",False),"em_envio":bool(r.get("discord_certificado_envio_em"))} for r in rows]

def habilitation_management(payload,actor,identity,repo):
    from supabase_repository import RepositoryError
    role=founding_role(identity,actor)
    if not role:raise PermissionError("Reconhecimento inicial exclusivo da Direção responsável.")
    uid=actor["discord_id"];peer_role="diretora" if role=="diretor" else "diretor";peer=FOUNDING_DIRECTION[peer_role]
    if payload["action"] in {"specialization_habilitation_generate","specialization_habilitation_download","specialization_habilitation_publish"}:
        from rh_specialization_certificates import institutional_action
        return institutional_action(payload,actor,identity,repo)
    if payload["action"]=="specialization_habilitation_recognize":
        code=payload.get("curso");report=payload.get("parecer")
        if not isinstance(code,str) or code not in INSTITUTIONAL_COURSES[peer_role]:
            raise PermissionError("Habilitação não autorizada.")
        if not isinstance(report,str) or not 1<=len(report.strip())<=MAX_REPORT:
            raise ValueError("Informe o parecer institucional de até 2000 caracteres.")
        result=repo._request("rpc/hp_rh_especializacao_reconhecer_habilitacao",payload={
            "p_funcionario":peer,"p_curso_codigo":code,"p_responsavel":uid,"p_parecer":report.strip()})
        if isinstance(result,list):result=result[0] if len(result)==1 else None
        if (not isinstance(result,dict) or result.get("funcionario_discord_id")!=peer or result.get("curso_codigo")!=code
                or result.get("autorizado_por_discord_id")!=uid or result.get("cargo_institucional")!=peer_role
                or result.get("parecer")!=report.strip() or not isinstance(result.get("registrado_em"),str)):
            raise RepositoryError("Reconhecimento não confirmado. Consulte o registro antes de repetir.")
    registered={r["curso_codigo"]:r for r in habilitation_records(repo,peer)}
    return {"destinatario":"Diretora — Yasmin Legion" if peer_role=="diretora" else "Diretor — Maske Legion",
            "cursos":[{"codigo":code,"nome":SPECIALIZATIONS[code][0],"reconhecida":code in registered,
                       "registrado_em":registered.get(code,{}).get("registrado_em"),
                       **{k:registered.get(code,{}).get(k,False) for k in ("certificado_emitido","publicado","entrega_incerta","em_envio")}} for code in sorted(INSTITUTIONAL_COURSES[peer_role])],
            "minhas_habilitacoes":habilitation_records(repo,uid)}

# Question-bank operations never use the student RPC or expose answer keys
# through the general identity/course catalog.
SPECIALIZATION_FIELDS.update({
    "specialization_exam_catalog":{"action"},
    "specialization_exam_get":{"action","curso"},
    "specialization_exam_save":{"action","curso","base_id","questoes"},
})

def normalize_exam_questions(questions):
    if not isinstance(questions,list) or len(questions)!=QUESTION_COUNT:
        raise ValueError("A prova deve conter dez questões.")
    def checked_text(value,limit):
        if not isinstance(value,str) or not 1<=len(value.strip())<=limit or "\x00" in value:
            raise ValueError("Preencha todos os campos dentro dos limites informados.")
        return value.strip()
    result=[]; used=set()
    for q in questions:
        if not isinstance(q,dict) or set(q)!={"enunciado","alternativas","correta"}:
            raise ValueError("Questão inválida.")
        label=checked_text(q["enunciado"],500)
        if label.lower() in used:
            raise ValueError("As dez perguntas devem ser distintas.")
        used.add(label.lower())
        if not isinstance(q["alternativas"],list) or len(q["alternativas"])!=4:
            raise ValueError("Informe quatro alternativas por questão.")
        options=[checked_text(x,250) for x in q["alternativas"]]
        if len({x.lower() for x in options})!=4:
            raise ValueError("As alternativas de cada questão devem ser diferentes.")
        if type(q["correta"]) is not int or not 1<=q["correta"]<=4:
            raise ValueError("Selecione uma alternativa correta por questão.")
        result.append({"enunciado":label,"alternativas":options,"correta":q["correta"]})
    return result

def exam_management(payload,actor,identity,repo):
    from supabase_repository import RepositoryError
    perms=identity["permissoes"]
    if perms.get("gerenciar_provas") is not True or perms.get("acompanhar_cursos") is not True or identity.get("situacao") not in ("ativo","ausente"):
        raise PermissionError("Gerenciamento de provas exclusivo da Direção.")
    action=payload["action"]
    if action=="specialization_exam_catalog":
        rows=repo._request("rh_especializacoes_config",{
            "curso_codigo":"in.("+",".join(sorted(SPECIALIZATIONS))+")",
            "select":"curso_codigo,prova_atual_id"})
        if not isinstance(rows,list) or any(not isinstance(r,dict) or r.get("curso_codigo") not in SPECIALIZATIONS or (r.get("prova_atual_id") is not None and not valid_uuid(r["prova_atual_id"])) for r in rows):
            raise RepositoryError("Não foi possível consultar as provas.")
        indexed={r["curso_codigo"]:r for r in rows}
        if len(indexed)!=len(rows) or set(indexed)!=set(SPECIALIZATIONS):
            raise RepositoryError("Configuração das provas incompleta.")
        return {"cursos":[{"codigo":code,"nome":SPECIALIZATIONS[code][0],"prova_cadastrada":indexed[code]["prova_atual_id"] is not None} for code in sorted(indexed)]}
    code=payload.get("curso")
    if not isinstance(code,str) or code not in SPECIALIZATIONS:
        raise ValueError("Especialização inválida.")
    saving=action=="specialization_exam_save"
    base=payload.get("base_id")
    if saving and base is not None and not valid_uuid(base):
        raise ValueError("Versão da prova inválida.")
    questions=normalize_exam_questions(payload.get("questoes")) if saving else None
    response=repo._request("rpc/hp_rh_especializacao_gerenciar_prova",payload={
        "p_direcao":actor["discord_id"],"p_curso_codigo":code,
        "p_acao":"salvar" if saving else "consultar","p_base_id":base if saving else None,
        "p_questoes":questions})
    if not isinstance(response,dict) or response.get("curso_codigo")!=code or type(response.get("curso_ativo")) is not bool:
        raise RepositoryError("Prova não confirmada.")
    pid=response.get("prova_id"); version=response.get("versao"); stamp=response.get("registrado_em")
    if pid is None:
        if saving or version is not None or stamp is not None or response.get("questoes")!=[]:
            raise RepositoryError("Prova não confirmada.")
        clean=[]
    else:
        if not valid_uuid(pid) or type(version) is not int or version<1 or not isinstance(stamp,str) or not stamp:
            raise RepositoryError("Versão da prova não confirmada.")
        try: clean=normalize_exam_questions(response.get("questoes"))
        except ValueError: raise RepositoryError("Questões da prova não confirmadas.") from None
        if saving and clean!=questions:
            raise RepositoryError("Conteúdo salvo divergente. Reabra a prova.")
    return {"curso_codigo":code,"curso_nome":SPECIALIZATIONS[code][0],
            "curso_ativo":response["curso_ativo"],"prova_id":pid,"versao":version,
            "registrado_em":stamp,"questoes":clean}


def record_list(payload,identity,repo,actor=None):
    from supabase_repository import RepositoryError
    if identity["permissoes"].get("acompanhar_cursos") is not True:
        raise PermissionError("Laudos reservados à Direção.")
    city=payload.get("id_cidade");offset=payload.get("offset")
    if not isinstance(city,str) or not re.fullmatch(r"[0-9]{1,30}",city) or type(offset) is not int or not 0<=offset<=1000000:
        raise ValueError("Consulta inválida.")
    people=repo._request("rh_funcionarios",{"id_cidade":"eq."+city,"select":"discord_id,id_cidade","limit":2})
    if not isinstance(people,list) or len(people)!=1 or people[0].get("id_cidade")!=city:
        raise RepositoryError("Funcionário não localizado.")
    uid=people[0]["discord_id"]
    viewer=(actor or {}).get("discord_id")
    if not isinstance(viewer,str) or not re.fullmatch(r"[0-9]{17,20}",viewer):
        raise PermissionError("Identidade da Direção não confirmada.")
    if uid==viewer:return {"rows":[],"next_offset":None}
    rows=repo._request("rh_especializacoes_avaliacoes",{
        "select":"solicitacao_id,curso_codigo,pratica_registrada_em,decisao_direcao,avaliador_pratico_discord_id,rh_solicitacoes_cursos!inner(funcionario_discord_id)",
        "rh_solicitacoes_cursos.funcionario_discord_id":"eq."+uid,
        "avaliador_pratico_discord_id":"neq."+viewer,
        "fluxo_versao":"eq.2","pratica_registrada_em":"not.is.null",
        "order":"pratica_registrada_em.desc,solicitacao_id.desc","offset":offset,"limit":21})
    if not isinstance(rows,list) or len(rows)>21 or any(
        r.get("rh_solicitacoes_cursos",{}).get("funcionario_discord_id")!=uid or r.get("avaliador_pratico_discord_id") in (None,viewer) or not valid_uuid(r.get("solicitacao_id")) or r.get("curso_codigo") not in SPECIALIZATIONS for r in rows):
        raise RepositoryError("Laudos não confirmados.")
    return {"rows":[{**{k:r.get(k) for k in ("solicitacao_id","curso_codigo","pratica_registrada_em","decisao_direcao")},
        "curso":SPECIALIZATIONS[r["curso_codigo"]][0]} for r in rows[:20]],
        "next_offset":offset+20 if len(rows)>20 else None}

def mutate(payload, actor, identity, repo, current):
    from rh_courses import identifier, SELECT, notify
    from supabase_repository import RepositoryError
    action=payload.get("action");uid=actor["discord_id"]
    if action not in SPECIALIZATION_FIELDS or set(payload)!=SPECIALIZATION_FIELDS[action]:
        raise ValueError("Operação de especialização inválida.")
    if action=="specialization_record_list":return record_list(payload,identity,repo,actor)
    if action.startswith("specialization_habilitation_"):return habilitation_management(payload,actor,identity,repo)
    if action.startswith("specialization_exam_"):return exam_management(payload,actor,identity,repo)
    sid=identifier(payload.get("id"))
    rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+sid,"select":SELECT,"limit":1})
    if not isinstance(rows,list) or len(rows)!=1 or rows[0].get("id")!=sid or rows[0].get("curso_codigo") not in SPECIALIZATIONS:
        raise PermissionError("Especialização não autorizada.")
    row=rows[0]; code=row["curso_codigo"];perms=identity["permissoes"]
    own=row["funcionario_discord_id"]==uid
    student=own and any(c["codigo"]==code for c in perms.get("especializacoes_aluno",[]))
    direction=perms.get("acompanhar_cursos") is True
    specialist=not own and any(c["codigo"]==code for c in instructor_options(perms))
    if action.startswith("specialization_certificate_"):
        if not action.endswith("_download"):
            from rh_availability import require
            require(repo,["curso:"+code])
        from rh_specialization_certificates import action as certificate_action
        return certificate_action(payload,actor,identity,repo,row,assessment_view(repo,row,identity,actor,current))
    if not (student or direction or specialist):raise PermissionError("Especialização não autorizada.")
    if action not in ("specialization_laudos",):
        from rh_availability import require
        require(repo,["curso:"+code])
    view=assessment_view(repo,row,identity,actor,current)
    if view.get("fluxo_versao")!=2:raise PermissionError("Solicitação não pertence ao novo fluxo.")
    args={"p_solicitacao_id":sid}
    def require(ok):
        if not ok:raise PermissionError("Operação não autorizada.")
    def call(name,**kw):
        return repo._request("rpc/hp_rh_especializacao_"+name,payload={**args,**kw})
    if action=="specialization_guide":
        require(view.get("pode_guia"))
        return guide_path(code).read_bytes()
    if action in ("specialization_theory_open","specialization_theory_submit"):
        require(student)
        answers=payload.get("respostas")
        if action.endswith("submit") and (not isinstance(answers,list) or len(answers)!=10 or any(type(x) is not int or not 1<=x<=4 for x in answers)):
            raise ValueError("Responda às dez questões.")
        return theory_response(call("prova",p_aluno=uid,p_respostas=answers))
    if action=="specialization_supervisors":
        require(direction and not own and view.get("pode_designar"))
        result=call("supervisores",p_direcao=uid)
        if not isinstance(result,list) or any(not isinstance(r,dict) or not isinstance(r.get("id_cidade"),str) or not isinstance(r.get("nome"),str) for r in result):
            raise RepositoryError("Não foi possível consultar supervisores.")
        return {"supervisores":[{k:r[k] for k in ("id_cidade","nome")} for r in result]}
    if action=="specialization_laudos":
        require(direction and view.get("pode_ver_laudos"))
        result=call("laudos",p_direcao=uid)
        if not isinstance(result,dict) or result.get("solicitacao_id")!=sid or result.get("curso_codigo")!=code:
            raise RepositoryError("Laudo não confirmado.")
        return {k:result.get(k) for k in REPORT_FIELDS}
    if action in ("specialization_stage_request","specialization_designate","specialization_stage_accept"):
        stage={"specialization_stage_request":"solicitar","specialization_designate":"designar","specialization_stage_accept":"aceitar"}[action]
        city=payload.get("id_cidade")
        require(student if stage=="solicitar" else direction and not own if stage=="designar" else view.get("supervisor_responsavel"))
        if stage=="designar" and (not isinstance(city,str) or not re.fullmatch(r"[0-9]{1,30}",city)):raise ValueError("Supervisor inválido.")
        result=call("estagio",p_responsavel=uid,p_acao=stage,p_id_cidade=city)
        message={"solicitar":"Estágio solicitado.","designar":"Supervisor designado.","aceitar":"Acompanhamento aceito."}[stage]
    elif action in ("specialization_stage_consult","specialization_stage_report"):
        require(view.get("supervisor_responsavel"))
        consult=action.endswith("consult")
        key=identifier(payload["chave"]) if consult else None
        state=payload.get("resultado");report=payload.get("laudo")
        if not consult and (state not in ("aprovado","reprovado") or not isinstance(report,str) or not report.strip() or len(report)>MAX_REPORT):
            raise ValueError("Informe o resultado e o laudo de até 2000 caracteres.")
        result=call("supervisao",p_supervisor=uid,p_acao="registrar_consulta" if consult else "enviar_laudo",p_chave=key,p_resultado=state,p_laudo=report)
        message="Consulta registrada." if consult else "Laudo enviado à Direção. Não poderá ser alterado."
    else:
        require(view.get("pode_decidir") or view.get("decisao_repetivel"))
        decision=payload["decisao"];report=payload["parecer"]
        if decision not in ("aprovado","reprovado") or not isinstance(report,str) or not report.strip() or len(report)>MAX_REPORT:
            raise ValueError("Informe o parecer final de até 2000 caracteres.")
        result=call("decidir_v2",p_responsavel=uid,p_decisao=decision,p_parecer=report)
        if not isinstance(result,dict) or result.get("solicitacao_id")!=sid or result.get("decisao_direcao")!=decision:
            raise RepositoryError("Decisão não confirmada.")
        saved=repo._request("rh_solicitacoes_cursos",{"id":"eq."+sid,"select":SELECT,"limit":1})
        if not isinstance(saved,list) or len(saved)!=1 or saved[0].get("id")!=sid or saved[0].get("situacao")!=decision:
            raise RepositoryError("Decisão registrada; atualize a solicitação.")
        _,delivery=notify(repo,saved[0],actor)
        return {"ok":True,"message":"Decisão registrada. "+delivery}
    if not isinstance(result,dict) or result.get("solicitacao_id")!=sid:
        raise RepositoryError("Operação não confirmada. Atualize a solicitação.")
    return {"ok":True,"message":message}
