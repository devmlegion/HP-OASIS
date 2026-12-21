"""Course notification queries; recipients and permissions are enforced by SQL."""
from uuid import UUID
from supabase_repository import RepositoryError

KINDS={"curso_solicitado","curso_agendado","curso_reagendamento_proposto",
       "curso_reagendamento_aceito","curso_reagendamento_recusado","curso_cancelado",
       "curso_recusado","curso_aprovado","curso_reprovado","curso_certificado_emitido"}
DESTINATIONS={"aluno","instrutor","direcao"}
COUNTS=("total","aluno","instrutor","direcao","pendentes_acao")


def scope(actor):
    # Only the verified, server-side session supplies role information.
    roles=set(actor.get("signature_roles",[]))
    return {"p_func":actor["discord_id"],
            "p_cursos":[code for role,code in (("aero","aeromedico"),("soc","socorrista"),("soc","gam")) if role in roles],
            "p_direcao":actor.get("rh_direction") is True or bool(roles & {"director","directress"})}


def identifier(value):
    if not isinstance(value,str):raise ValueError("Notificação inválida.")
    try:return str(UUID(value))
    except ValueError:raise ValueError("Notificação inválida.") from None


def consult(repo,actor,offset=0,limit=20):
    if type(offset) is not int or not 0<=offset<=1000000 or type(limit) is not int or not 1<=limit<=50:
        raise ValueError("Página inválida.")
    data=repo._request("rpc/hp_rh_notificacoes_cursos_consultar",payload={
        **scope(actor),"p_offset":offset,"p_limite":limit})
    def invalid():raise RepositoryError("Não foi possível consultar as notificações.")
    if not isinstance(data,dict) or any(type(data.get(k)) is not int or data[k]<0 for k in COUNTS):invalid()
    if sum(data[k] for k in DESTINATIONS)!=data["total"] or data["pendentes_acao"]>data["total"]:invalid()
    rows=data.get("notificacoes")
    if not isinstance(rows,list) or len(rows)>limit or type(data.get("mais")) is not bool or data.get("proximo_offset")!=offset+limit:invalid()
    safe=[]
    seen=set()
    for r in rows:
        if (not isinstance(r,dict) or r.get("tipo") not in KINDS or r.get("destino") not in DESTINATIONS
                or type(r.get("exige_acao")) is not bool
                or any(not isinstance(r.get(k),str) for k in ("id","solicitacao_id","curso_codigo","curso","funcionario_nome","funcionario_id_cidade","autor_nome","registrado_em"))):invalid()
        try:
            nid=identifier(r["id"]);sid=identifier(r["solicitacao_id"])
        except ValueError:invalid()
        if nid in seen:invalid()
        seen.add(nid)
        safe.append({k:r.get(k) for k in ("id","solicitacao_id","tipo","curso_codigo","curso","funcionario_nome","funcionario_id_cidade","autor_nome","horario_em","registrado_em","destino","exige_acao")})
    return {**{k:data[k] for k in COUNTS},"notificacoes":safe,
            "mais":data["mais"],"proximo_offset":data["proximo_offset"]}


def acknowledge(repo,actor,value):
    result=repo._request("rpc/hp_rh_notificacoes_cursos_ciente",payload={**scope(actor),"p_id":identifier(value)})
    if type(result) is not bool:raise RepositoryError("Não foi possível confirmar a leitura.")
    if not result:raise ValueError("Notificação indisponível ou aguardando uma ação.")
    return {"ok":True}
