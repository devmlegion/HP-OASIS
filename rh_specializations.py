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

def valid_theory_url(value):
    from urllib.parse import urlsplit
    if not isinstance(value,str) or not value.strip() or any(c.isspace() for c in value):
        return False
    try:
        parts=urlsplit(value)
        return bool(parts.scheme=="https" and parts.hostname and not parts.username and not parts.password)
    except ValueError:
        return False


def availability(repo, options):
    """Use the database as the authority. No URL or activation is written."""
    if not options:
        return []
    from supabase_repository import RepositoryError
    codes = {o["codigo"] for o in options}
    query = "in.(" + ",".join(sorted(codes)) + ")"
    courses = repo._request("rh_cursos", {"codigo":query,"select":"codigo,ativo"})
    config = repo._request("rh_especializacoes_config", {"curso_codigo":query,
        "select":"curso_codigo,cargo_especialista,url_prova_teorica,total_questoes,minimo_acertos"})
    if not isinstance(courses,list) or not isinstance(config,list):
        raise RepositoryError("Não foi possível consultar as especializações.")
    if any(r.get("codigo") not in codes for r in courses) or any(r.get("curso_codigo") not in codes for r in config):
        raise RepositoryError("Configuração de especialização divergente.")
    active = {r["codigo"] for r in courses if r.get("ativo") is True}
    ready = {r["curso_codigo"] for r in config if valid_theory_url(r.get("url_prova_teorica"))
             and r.get("cargo_especialista")==SPECIALIZATIONS[r["curso_codigo"]][2]
             and r.get("total_questoes")==QUESTION_COUNT and r.get("minimo_acertos")==MIN_CORRECT}
    return [{**o,"disponivel":o["codigo"] in active & ready,
             "situacao":"disponivel" if o["codigo"] in active & ready else "em_breve"} for o in options]


def refresh_permissions(identity, repo):
    perms=identity["permissoes"]
    from supabase_repository import RepositoryError
    # If configuration cannot be read, preserve operational services and fail closed.
    for key in ("especializacoes_aluno","especializacoes_gestao"):
        try:perms[key]=availability(repo,perms.get(key,[]))
        except RepositoryError:perms[key]=[{**c,"disponivel":False,"situacao":"em_breve"} for c in perms.get(key,[])]
    return identity


def evaluation(repo, sid, code):
    from supabase_repository import RepositoryError
    rows=repo._request("rh_especializacoes_avaliacoes",{
        "solicitacao_id":"eq."+sid,"curso_codigo":"eq."+code,"select":
        "solicitacao_id,curso_codigo,avaliador_teorico_discord_id,avaliador_pratico_discord_id,"
        "designado_por_discord_id,acertos_teoricos,teorica_registrada_em,resultado_pratico,"
        "laudo_pratico,pratica_registrada_em,resultado_calculado,decisao_direcao,parecer_direcao,"
        "decidido_em,decidido_por_discord_id","limit":2})
    if not isinstance(rows,list) or len(rows)>1 or any(
        r.get("solicitacao_id")!=sid or r.get("curso_codigo")!=code for r in rows):
        raise RepositoryError("Não foi possível confirmar as avaliações.")
    return rows[0] if rows else None


def assessment_view(repo,row,identity,actor,current):
    from datetime import datetime
    perms=identity["permissoes"]
    uid=actor["discord_id"]
    code=row["curso_codigo"]
    own=row["funcionario_discord_id"]==uid
    direction=perms.get("acompanhar_cursos") and not own
    visible=next((c for c in perms.get("especializacoes_gestao",[]) if c["codigo"]==code),None)
    a=evaluation(repo,row["id"],code)
    scheduled=row.get("agendado_em")
    can=bool(visible and visible["disponivel"] and not own and row["situacao"]=="agendado" and scheduled)
    started=can and datetime.fromisoformat(scheduled.replace("Z","+00:00"))<=current
    pending=a and a.get("decisao_direcao")=="pendente"
    complete=bool(a and a.get("resultado_calculado") in ("aprovado","reprovado")
                  and a.get("teorica_registrada_em") and a.get("pratica_registrada_em"))
    # Never expose raw Discord identifiers to the browser.
    public={k:a.get(k) for k in ("acertos_teoricos","resultado_pratico","laudo_pratico",
             "resultado_calculado","decisao_direcao","parecer_direcao",
             "teorica_registrada_em","pratica_registrada_em","decidido_em")} if a else {}
    if own:
        # Student sees scores and statuses, not the internal practical/direction report.
        public.pop("laudo_pratico",None)
        if public.get("decisao_direcao")=="pendente":public.pop("parecer_direcao",None)
    if started and pending and a["avaliador_teorico_discord_id"]==uid:
        config=repo._request("rh_especializacoes_config",{"curso_codigo":"eq."+code,"select":"curso_codigo,url_prova_teorica","limit":1})
        if isinstance(config,list) and len(config)==1 and config[0].get("curso_codigo")==code:
            url=config[0].get("url_prova_teorica")
            if valid_theory_url(url):public["url_prova_teorica"]=url
    return {**public,"designada":bool(a),"pode_designar":bool(can and direction and not a and row.get("instrutor_discord_id")),
            "pode_teorica":bool(started and pending and a["avaliador_teorico_discord_id"]==uid),
            "pode_pratica":bool(started and pending and a["avaliador_pratico_discord_id"]==uid and row.get("instrutor_discord_id")==uid),
            "pode_decidir":bool(started and pending and direction and complete)}


def mutate(payload, actor, identity, repo, current):
    # All mutations go through the already tested transactional RPCs.
    from rh_courses import identifier, SELECT, public_course, notify
    from supabase_repository import RepositoryError
    uid=actor["discord_id"]
    action=payload.get("action")
    fields={"specialization_designate":{"action","id","id_cidade"},
            "specialization_theory":{"action","id","acertos"},
            "specialization_practice":{"action","id","resultado","laudo"},
            "specialization_decide":{"action","id","decisao","parecer"}}
    if action not in fields or set(payload)!=fields[action]:
        raise ValueError("Operação de especialização inválida.")
    sid=identifier(payload.get("id"))
    rows=repo._request("rh_solicitacoes_cursos",{"id":"eq."+sid,"select":SELECT,"limit":1})
    if not isinstance(rows,list) or len(rows)!=1 or rows[0].get("id")!=sid or rows[0].get("curso_codigo") not in SPECIALIZATIONS:
        raise PermissionError("Especialização não autorizada.")
    row=rows[0];code=row["curso_codigo"]
    if not any(c["codigo"]==code for c in identity["permissoes"].get("especializacoes_gestao",[])):
        raise PermissionError("Especialidade não autorizada.")
    view=assessment_view(repo,row,identity,actor,current)
    args={"p_solicitacao_id":sid}
    if action=="specialization_designate":
        city=payload["id_cidade"]
        import re
        if not view["pode_designar"]:raise PermissionError("Designação não autorizada.")
        if not isinstance(city,str) or not re.fullmatch(r"[0-9]{1,30}",city):raise ValueError("Informe um ID válido.")
        rpc="hp_rh_especializacao_designar_avaliador";args.update(p_responsavel=uid,p_id_cidade=city)
    elif action=="specialization_theory":
        if not view["pode_teorica"]:raise PermissionError("Avaliação teórica não autorizada.")
        correct=payload["acertos"]
        if type(correct) is not int or not 0<=correct<=QUESTION_COUNT:raise ValueError("Informe acertos entre 0 e 10.")
        rpc="hp_rh_especializacao_registrar_avaliacao";args.update(p_avaliador=uid,p_etapa="teorica",p_acertos=correct)
    elif action=="specialization_practice":
        if not view["pode_pratica"]:raise PermissionError("Avaliação prática não autorizada.")
        result,report=payload["resultado"],payload["laudo"]
        assessment_result(None,result,report)
        rpc="hp_rh_especializacao_registrar_avaliacao";args.update(p_avaliador=uid,p_etapa="pratica",p_resultado_pratico=result,p_laudo=report)
    else:
        if not view["pode_decidir"]:raise PermissionError("Decisão não autorizada.")
        decision,report=payload["decisao"],payload["parecer"]
        if decision not in ("aprovado","reprovado") or not isinstance(report,str) or len(report)>MAX_REPORT or (decision=="reprovado" and not report.strip()):
            raise ValueError("Decisão ou parecer inválido.")
        if decision=="aprovado" and view["resultado_calculado"]!="aprovado":raise ValueError("Aluno não atingiu os critérios.")
        rpc="hp_rh_especializacao_decidir";args.update(p_responsavel=uid,p_decisao=decision,p_parecer=report)
    result=repo._request("rpc/"+rpc,payload=args)
    if isinstance(result,list):result=result[0] if len(result)==1 else None
    if not isinstance(result,dict) or result.get("solicitacao_id")!=sid or result.get("curso_codigo")!=code:
        raise RepositoryError("Operação não confirmada. Atualize a solicitação.")
    msg="Avaliação registrada."
    if action=="specialization_designate":msg="Avaliadores designados."
    if action=="specialization_decide":
        if result.get("decisao_direcao")!=decision:raise RepositoryError("Decisão não confirmada.")
        saved=repo._request("rh_solicitacoes_cursos",{"id":"eq."+sid,"select":SELECT,"limit":1})
        if not isinstance(saved,list) or len(saved)!=1 or saved[0].get("id")!=sid or saved[0].get("situacao")!=decision:
            raise RepositoryError("Decisão registrada; atualize para conferir a solicitação.")
        _,delivery=notify(repo,saved[0],actor)
        return {"ok":True,"message":"Decisão registrada. "+delivery}
    return {"ok":True,"message":msg}
