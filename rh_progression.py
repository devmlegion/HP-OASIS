"""Weekly progression review; only SQL determines eligibility, never an automatic promotion."""
from datetime import date
import math,re
from rh_identity import synchronize,public_identity,ROLE_NAMES
from supabase_repository import SupabaseRepository,RepositoryError

def consult(repo,actor,action="contar",offset=0,employee=None,week=None):
    if type(offset) is not int or not 0<=offset<=100000:raise ValueError("Página inválida.")
    result=repo._request("rpc/hp_rh_progressao_alertas_v1",payload={
        "p_solicitante":actor["discord_id"],"p_acao":action,"p_offset":offset,
        "p_funcionario":employee,"p_semana":week})
    if not isinstance(result,dict) or type(result.get("pendentes")) is not int or result["pendentes"]<0 or type(result.get("mais")) is not bool or not isinstance(result.get("funcionarios"),list) or len(result["funcionarios"])>20:
        raise RepositoryError("Avaliações de progressão indisponíveis.")
    rows=[]
    for r in result["funcionarios"]:
        if not isinstance(r,dict) or not re.fullmatch(r"[0-9]{17,20}",str(r.get("funcionario_discord_id",""))) or not re.fullmatch(r"[0-9]{1,30}",str(r.get("id_cidade",""))) or any(not isinstance(r.get(k),str) for k in ("nome","semana","inicio_periodo")) or r.get("cargo_codigo") not in ROLE_NAMES or r.get("destino_codigo") not in ROLE_NAMES:
            raise RepositoryError("Avaliações de progressão inconsistentes.")
        metrics=r.get("metricas");manual=r.get("criterios_manuais")
        # SQL intentionally returns NULL for specialties whose activity is not yet
        # counted automatically; preserve this and require the manual check.
        def valid_metric(k,v):
            if not isinstance(k,str):return False
            if k=="atendimentos_especializados" and v is None:
                return r["cargo_codigo"] in ("medico_especialista","cirurgiao","anestesista")
            return type(v) in (int,float) and math.isfinite(v) and v>=0
        if not isinstance(metrics,dict) or any(not valid_metric(k,v) for k,v in metrics.items()) or not isinstance(manual,list) or any(not isinstance(v,str) for v in manual):
            raise RepositoryError("Critérios de progressão inconsistentes.")
        try:date.fromisoformat(r["semana"]);date.fromisoformat(r["inicio_periodo"])
        except ValueError:raise RepositoryError("Período de progressão inconsistente.") from None
        rows.append({**{k:r[k] for k in ("nome","id_cidade","funcionario_discord_id","semana","inicio_periodo","metricas","criterios_manuais")},
            "cargo":ROLE_NAMES[r["cargo_codigo"]],"destino":ROLE_NAMES[r["destino_codigo"]]})
    return {"pendentes":result["pendentes"],"funcionarios":rows,"mais":result["mais"]}

def progression_action(payload,actor,repo=None):
    action=payload.get("action")
    if action=="progression_list" and set(payload)<={"action","offset"}:
        operation="listar";offset=payload.get("offset",0);employee=week=None
    elif action=="progression_ack" and set(payload)=={"action","employee","week"}:
        operation="ciente";offset=0;employee=payload["employee"];week=payload["week"]
        if not isinstance(employee,str) or not re.fullmatch(r"[0-9]{17,20}",employee) or not isinstance(week,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",week):raise ValueError("Avaliação inválida.")
        date.fromisoformat(week)
    else:raise ValueError("Operação de avaliação inválida.")
    repo=repo or SupabaseRepository()
    if not public_identity(synchronize(actor,repo),actor)["permissoes"]["gestao_rh"]:raise PermissionError("Consulta exclusiva do RH e da direção.")
    return consult(repo,actor,operation,offset,employee,week)
