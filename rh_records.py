"""Read-only functional records, with server-side identity and scope verification."""
import re
from rh_identity import synchronize,public_identity,ROLE_NAMES
from rh_admissions import admission_days
from supabase_repository import SupabaseRepository,RepositoryError
from rh_specializations import FOUNDING_DIRECTION,habilitation_records

PAGE=20
PERSON_FIELDS=("nome","id_cidade","cargo","situacao","data_admissao","atualizado_em")
SUMMARY_FIELDS=("cursos_concluidos","promocoes","advertencias","ausencias")
HISTORY_FIELDS=("id","tipo_movimentacao","observacao","responsavel_nome","responsavel_cargo","registrado_em","cargo_anterior","cargo_destino","curso","situacao_discord","data_conclusao","certificado_situacao","certificado_publicado_em")
TECH_ROLES={"AdministrativoHP","FarmáciaHP","FarmaciaHP"}

def plain(value):
    return value if isinstance(value,(str,int,float)) and not isinstance(value,bool) else None

def role(value):
    if not isinstance(value,str) or value in TECH_ROLES:return None
    return ROLE_NAMES.get(value,value)

def normalize(data,expected,offset):
    if isinstance(data,list):data=data[0] if len(data)==1 else None
    if not isinstance(data,dict):raise RepositoryError("Não foi possível localizar a ficha funcional.")
    person=data.get("funcionario")
    summary=data.get("resumo")
    history=data.get("historico")
    if not isinstance(person,dict) or str(person.get("id_cidade"))!=expected:
        raise RepositoryError("Ficha funcional não localizada ou inconsistente.")
    if not isinstance(summary,dict) or not isinstance(history,list) or len(history)>PAGE:
        raise RepositoryError("Não foi possível confirmar os registros da ficha.")
    result_person={k:plain(person.get(k)) for k in PERSON_FIELDS}
    result_person["cargo"]=role(person.get("cargo"))
    result_person["id_cidade"]=expected
    result_person["dias_admissao"]=admission_days(result_person.get("data_admissao"))
    if not result_person["nome"] or not result_person["cargo"] or result_person["situacao"] not in ("ativo","ausente","suspenso","exonerado"):
        raise RepositoryError("Dados funcionais inconsistentes.")
    counts={}
    for key in SUMMARY_FIELDS:
        value=summary.get(key)
        if type(value) is not int or value<0:raise RepositoryError("Resumo funcional inconsistente.")
        counts[key]=value
    items=[]
    for r in history:
        if not isinstance(r,dict):raise RepositoryError("Histórico funcional inconsistente.")
        h={k:plain(r.get(k)) for k in HISTORY_FIELDS}
        for key in ("cargo_anterior","cargo_destino","responsavel_cargo"):h[key]=role(h[key])
        h["retificada"]=r.get("retificada") is True
        conference=r.get("conferencia")
        if conference is not None:
            if (h["tipo_movimentacao"] not in ("promocao","rebaixamento","exoneracao","alteracao_funcao")
                    or not isinstance(conference,dict)
                    or not isinstance(conference.get("registrado_em"),str)):
                raise RepositoryError("Conferência funcional inconsistente.")
            h["conferencia"]={k:plain(conference.get(k)) for k in
                ("registrado_em","responsavel_nome","responsavel_cargo","observacao")}
            h["conferencia"]["responsavel_cargo"]=role(h["conferencia"]["responsavel_cargo"])
        items.append(h)
    total=data.get("total_historico")
    if type(total) is not int or total<0:raise RepositoryError("Total do histórico inválido.")
    more=data.get("mais")
    next_offset=data.get("proximo_offset")
    if type(more) is not bool or (more and (type(next_offset) is not int or next_offset<=offset)):
        raise RepositoryError("Paginação da ficha inválida.")
    return {"funcionario":result_person,"resumo":counts,"historico":items,
            "total_historico":total,"mais":more,"proximo_offset":next_offset if more else None}

def record_action(payload,actor,repo=None):
    action=payload.get("action")
    fields={"my_record":{"action","offset"},"staff_record":{"action","offset","id_cidade"}}
    if not isinstance(action,str) or action not in fields or set(payload)-fields[action]:
        raise ValueError("Operação de ficha funcional inválida.")
    offset=payload.get("offset",0)
    if type(offset) is not int or not 0<=offset<=1000000:
        raise ValueError("Página inválida.")
    repo=repo or SupabaseRepository()
    identity=public_identity(synchronize(actor,repo),actor)
    target=None
    if action=="staff_record":
        if not identity["permissoes"]["gestao_rh"]:
            raise PermissionError("Consulta de terceiros exclusiva do RH e da direção.")
        target=payload.get("id_cidade")
        if not isinstance(target,str) or not re.fullmatch(r"[0-9]{1,30}",target.strip()):
            raise ValueError("Informe o ID da cidade do funcionário.")
        target=target.strip()
    elif not identity["permissoes"]["ficha"]:
        raise PermissionError("Ficha funcional não autorizada.")
    # The own-record path never accepts a target ID from the browser.
    result=repo._request("rpc/hp_rh_agrupada_consultar_ficha_vinculo_v1",payload={
        "p_solicitante":actor["discord_id"],"p_id_cidade":target,
        "p_offset":offset,"p_limite":PAGE})
    record=normalize(result,target or identity["id_cidade"],offset)
    from rh_cmo import removal_status
    for item in record["historico"]:
        if item["tipo_movimentacao"]=="exoneracao" and not item["retificada"]:
            item["cmo_remocao"]=removal_status(repo,item["id"],history=True)
    # Institutional recognition is separate from completed courses and reports.
    owner=actor["discord_id"] if not target or target==identity["id_cidade"] else None
    if owner is None and (identity["permissoes"].get("acompanhar_cursos") is True
                          or record["funcionario"]["cargo"] in ("Diretor","Diretora")):
        matches=repo._request("rh_funcionarios",{"id_cidade":"eq."+target,
            "discord_id":"in.("+",".join(FOUNDING_DIRECTION.values())+")",
            "select":"discord_id,id_cidade","limit":2})
        if not isinstance(matches,list) or len(matches)>1 or any(
            not isinstance(r,dict) or r.get("id_cidade")!=target or r.get("discord_id") not in FOUNDING_DIRECTION.values() for r in matches):
            raise RepositoryError("Habilitação funcional não confirmada.")
        owner=matches[0]["discord_id"] if matches else None
    if owner in FOUNDING_DIRECTION.values():
        record["habilitacoes_institucionais"]=habilitation_records(repo,owner)
    if identity["permissoes"].get("acompanhar_cursos") is True:
        record["laudos_restritos"]=True
    return record

def staff_board(payload,actor,repo=None):
    if payload.get("action")!="staff_board" or set(payload)-{"action","busca","cargo","situacao","offset"}:
        raise ValueError("Consulta de funcionários inválida.")
    offset=payload.get("offset",0)
    if type(offset) is not int or not 0<=offset<=1000000:
        raise ValueError("Página inválida.")
    search=payload.get("busca","")
    if not isinstance(search,str) or len(search.strip())>100:raise ValueError("Busca inválida.")
    code=payload.get("cargo","")
    if not isinstance(code,str) or code and code not in ROLE_NAMES:raise ValueError("Cargo inválido.")
    state=payload.get("situacao","todos")
    if state not in ("todos","ativo","ausente","suspenso","exonerado"):raise ValueError("Situação inválida.")
    repo=repo or SupabaseRepository()
    identity=public_identity(synchronize(actor,repo),actor)
    if not identity["permissoes"]["gestao_rh"]:
        raise PermissionError("Quadro de funcionários exclusivo do RH e da direção.")
    value=repo._request("rpc/hp_rh_quadro_funcionarios",payload={
        "p_solicitante":actor["discord_id"],"p_busca":search.strip() or None,"p_cargo":code or None,
        "p_situacao":state,"p_offset":offset,"p_limite":PAGE})
    if isinstance(value,list):value=value[0] if len(value)==1 else None
    if not isinstance(value,dict):raise RepositoryError("Quadro de funcionários indisponível.")
    summary=value.get("resumo");rows=value.get("funcionarios")
    if not isinstance(summary,dict) or not isinstance(rows,list) or len(rows)>PAGE:
        raise RepositoryError("Quadro de funcionários inconsistente.")
    counts={}
    for k in ("vinculados","ativos","ausentes","suspensos","exonerados"):
        n=summary.get(k)
        if type(n) is not int or n<0:raise RepositoryError("Resumo funcional inconsistente.")
        counts[k]=n
    people=[]
    for r in rows:
        if not isinstance(r,dict):raise RepositoryError("Cadastro funcional inconsistente.")
        c=r.get("cargo_codigo");state=r.get("situacao");city=str(r.get("id_cidade",""))
        if c not in ROLE_NAMES or state not in ("ativo","ausente","suspenso","exonerado") or not re.fullmatch(r"[0-9]{1,30}",city):
            raise RepositoryError("Cadastro funcional inconsistente.")
        people.append({"id_cidade":city,"nome":plain(r.get("nome")),"cargo":ROLE_NAMES[c],
            "cargo_codigo":c,"situacao":state,"data_admissao":plain(r.get("data_admissao"))})
    total=value.get("total_resultados");more=value.get("mais");next_offset=value.get("proximo_offset")
    if type(total) is not int or total<0 or type(more) is not bool or (more and (type(next_offset) is not int or next_offset<=offset)):
        raise RepositoryError("Paginação do quadro inválida.")
    return {"resumo":counts,"funcionarios":people,"total_resultados":total,"mais":more,
        "proximo_offset":next_offset if more else None,
        "cargos":[{"codigo":c,"nome":n} for c,n in ROLE_NAMES.items()]}
