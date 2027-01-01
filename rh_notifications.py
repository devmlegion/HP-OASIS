"""Course notification queries; recipients and permissions are enforced by SQL."""
from uuid import UUID
from supabase_repository import RepositoryError
from rh_specializations import SPECIALIZATIONS, institutional_courses

KINDS={"curso_solicitado","curso_agendado","curso_reagendamento_proposto",
       "curso_reagendamento_aceito","curso_reagendamento_recusado","curso_cancelado",
       "curso_recusado","curso_aprovado","curso_reprovado","curso_certificado_emitido","especializacao_estagio_solicitado","especializacao_supervisor_designado","especializacao_estagio_aceito","especializacao_laudo_enviado","especializacao_prova_disponivel","especializacao_resultado_teorico"}
DESTINATIONS={"aluno","instrutor","direcao"}
COUNTS=("total","aluno","instrutor","direcao","pendentes_acao","formacao_staff","especializacao_staff")
OPERATIONAL={"aeromedico","socorrista","gam"}

def course_group(code):
    return "formacao" if code in OPERATIONAL else "especializacao"


def scope(actor, repo=None):
    # Only the verified, server-side session supplies role information.
    roles=set(actor.get("signature_roles",[]))
    courses=[code for role,code in (("aero","aeromedico"),("soc","socorrista"),("soc","gam")) if role in roles]
    direction=actor.get("rh_direction") is True or bool(roles & {"director","directress"})
    if repo is not None:
        # Read the functional role without synchronizing or writing on a heartbeat.
        uid=actor["discord_id"]
        rows=repo._request("rh_funcionarios",{"discord_id":"eq."+uid,
            "select":"discord_id,cargo_codigo,situacao","limit":2})
        if not isinstance(rows,list) or len(rows)>1 or any(
                not isinstance(r,dict) or r.get("discord_id")!=uid for r in rows):
            raise RepositoryError("Não foi possível confirmar o escopo das notificações.")
        role=rows[0].get("cargo_codigo") if rows and rows[0].get("situacao") in ("ativo","ausente") else None
        if not role or role=="jovem_aprendiz":
            courses=[]
        else:
            courses.extend(code for code,(_,_,required) in SPECIALIZATIONS.items() if required==role)
        direction=direction and role in ("diretor","diretora")
        if direction:
            try: courses.extend(sorted(institutional_courses(repo,uid,role)))
            except RepositoryError: pass
    return {"p_func":actor["discord_id"],"p_cursos":courses,"p_direcao":direction}


def identifier(value):
    if not isinstance(value,str):raise ValueError("Notificação inválida.")
    try:return str(UUID(value))
    except ValueError:raise ValueError("Notificação inválida.") from None


def consult(repo,actor,offset=0,limit=20,kind="all",course="",group="todos",destination="all"):
    if type(offset) is not int or not 0<=offset<=1000000 or type(limit) is not int or not 1<=limit<=50:
        raise ValueError("Página inválida.")
    if kind not in ("all","action","info") or course not in ("","aeromedico","socorrista","gam",*SPECIALIZATIONS):
        raise ValueError("Filtro invalido.")
    if group not in ("todos","formacao","especializacao") or destination not in ("all","staff","student"):
        raise ValueError("Filtro invalido.")
    if course and group!="todos" and course_group(course)!=group:
        raise ValueError("Curso fora da categoria selecionada.")
    permission=scope(actor,repo)
    params={**permission,"p_offset":offset,"p_limite":limit,"p_tipo":kind,"p_curso":course,
            "p_grupo":group,"p_destino":destination}
    data=repo._request("rpc/hp_rh_notificacoes_cursos_grupo_v2",payload=params)
    def invalid():raise RepositoryError("Não foi possível consultar as notificações.")
    if not isinstance(data,dict) or any(type(data.get(k)) is not int or data[k]<0 for k in COUNTS):invalid()
    if sum(data[k] for k in DESTINATIONS)!=data["total"] or data["pendentes_acao"]>data["total"]:invalid()
    if data["formacao_staff"]+data["especializacao_staff"]!=data["instrutor"]+data["direcao"]:invalid()
    if (group=="formacao" and data["especializacao_staff"]) or (group=="especializacao" and data["formacao_staff"]):invalid()
    if (destination=="staff" and data["aluno"]) or (destination=="student" and (data["instrutor"] or data["direcao"])):invalid()
    if (not permission["p_direcao"] and data["direcao"]) or (not permission["p_cursos"] and data["instrutor"]):invalid()
    rows=data.get("notificacoes")
    if not isinstance(rows,list) or len(rows)>limit or type(data.get("mais")) is not bool or data.get("proximo_offset")!=offset+limit:invalid()
    safe=[]
    seen=set()
    for r in rows:
        if (not isinstance(r,dict) or r.get("tipo") not in KINDS or r.get("destino") not in DESTINATIONS
                or type(r.get("exige_acao")) is not bool
                or any(not isinstance(r.get(k),str) for k in ("id","curso_codigo","curso","funcionario_nome","funcionario_id_cidade","autor_nome","registrado_em"))):invalid()
        if course and r["curso_codigo"]!=course:invalid()
        if r["curso_codigo"] not in OPERATIONAL and r["curso_codigo"] not in SPECIALIZATIONS:invalid()
        if group!="todos" and course_group(r["curso_codigo"])!=group:invalid()
        if destination=="staff" and r["destino"]=="aluno":invalid()
        if destination=="student" and r["destino"]!="aluno":invalid()
        if kind=="action" and not r["exige_acao"]:invalid()
        if kind=="info" and r["exige_acao"]:invalid()
        if r["destino"]=="instrutor" and r["curso_codigo"] not in permission["p_cursos"]:invalid()
        if r["destino"]=="direcao" and not permission["p_direcao"]:invalid()
        try:
            nid=identifier(r["id"])
            sid=r.get("solicitacao_id"); fid=r.get("formacao_id")
            if (sid is None)==(fid is None):invalid()
            identifier(sid if sid is not None else fid)
            if fid is not None and (r["exige_acao"] or r["destino"]=="instrutor" or r["tipo"] not in {"curso_aprovado","curso_certificado_emitido"}):invalid()
        except ValueError:invalid()
        if nid in seen:invalid()
        seen.add(nid)
        safe.append({k:r.get(k) for k in ("id","solicitacao_id","formacao_id","tipo","curso_codigo","curso","funcionario_nome","funcionario_id_cidade","autor_nome","horario_em","registrado_em","destino","exige_acao")})
        if r["tipo"]=="especializacao_resultado_teorico":
            score=r.get("acertos_teoricos")
            if r["destino"]!="aluno" or not r["exige_acao"] or type(score) is not int or not 0<=score<=10:invalid()
            safe[-1]["acertos_teoricos"]=score
        if r["tipo"]=="especializacao_prova_disponivel" and (r["destino"]!="aluno" or not r["exige_acao"]):invalid()
        if r["tipo"]=="curso_reagendamento_aceito" and isinstance(r.get("instrutor_nome"),str) and r["instrutor_nome"].strip():
            safe[-1]["instrutor_nome"]=r["instrutor_nome"]
    cancelled=[n["id"] for n in safe if n["tipo"]=="curso_cancelado"]
    if cancelled:
        tagged=repo._request("rpc/hp_rh_notificacoes_exoneracao_v1",payload={"p_ids":cancelled})
        if not isinstance(tagged,list) or any(i not in cancelled for i in tagged):invalid()
        for n in safe:
            if n["id"] in tagged:n["cancelamento_exoneracao"]=True
    return {**{k:data[k] for k in COUNTS},"notificacoes":safe,
            "mais":data["mais"],"proximo_offset":data["proximo_offset"]}


def acknowledge(repo,actor,value):
    result=repo._request("rpc/hp_rh_notificacoes_cursos_ciente_v3",payload={**scope(actor,repo),"p_id":identifier(value)})
    if type(result) is not bool:raise RepositoryError("Não foi possível confirmar a leitura.")
    if not result:raise ValueError("Notificação indisponível ou aguardando uma ação.")
    return {"ok":True}
