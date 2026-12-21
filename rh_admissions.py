"""Admission review notices; database verifies manager permissions and individual receipts."""
from datetime import date,datetime
from zoneinfo import ZoneInfo
import re
from rh_identity import synchronize,public_identity
from supabase_repository import SupabaseRepository,RepositoryError

TZ=ZoneInfo("America/Sao_Paulo")

def admission_days(value):
    if not isinstance(value,str):return None
    try:return max(0,(datetime.now(TZ).date()-date.fromisoformat(value)).days)
    except ValueError:return None

def consult(repo,actor,action="contar",offset=0,employee=None,admitted=None):
    if type(offset) is not int or not 0<=offset<=100000:raise ValueError("Página inválida.")
    result=repo._request("rpc/hp_rh_admissoes_alertas",payload={
        "p_solicitante":actor["discord_id"],"p_acao":action,"p_offset":offset,
        "p_funcionario":employee,"p_admissao":admitted})
    if not isinstance(result,dict) or type(result.get("pendentes")) is not int or result["pendentes"]<0 or type(result.get("mais")) is not bool or not isinstance(result.get("funcionarios"),list) or len(result["funcionarios"])>20:
        raise RepositoryError("Avisos de admissão indisponíveis.")
    rows=[]
    for r in result["funcionarios"]:
        if not isinstance(r,dict) or not re.fullmatch(r"[0-9]{17,20}",str(r.get("funcionario_discord_id",""))) or not re.fullmatch(r"[0-9]{1,30}",str(r.get("id_cidade",""))) or any(not isinstance(r.get(k),str) for k in ("nome","cargo","data_admissao")) or type(r.get("dias_servico")) is not int or r["dias_servico"]<7:
            raise RepositoryError("Avisos de admissão inconsistentes.")
        rows.append({k:r[k] for k in ("funcionario_discord_id","id_cidade","nome","cargo","data_admissao","dias_servico")})
    return {"pendentes":result["pendentes"],"funcionarios":rows,"mais":result["mais"]}

def admissions_action(payload,actor,repo=None):
    action=payload.get("action")
    if action=="admissions_list" and set(payload)<={"action","offset"}:
        operation="listar";offset=payload.get("offset",0);employee=admitted=None
    elif action=="admissions_ack" and set(payload)=={"action","employee","admitted"}:
        operation="ciente";offset=0;employee=payload["employee"];admitted=payload["admitted"]
        if not isinstance(employee,str) or not re.fullmatch(r"[0-9]{17,20}",employee) or not isinstance(admitted,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",admitted):raise ValueError("Avaliação inválida.")
        date.fromisoformat(admitted)
    else:raise ValueError("Operação de avaliação inválida.")
    repo=repo or SupabaseRepository()
    if not public_identity(synchronize(actor,repo),actor)["permissoes"]["gestao_rh"]:raise PermissionError("Consulta exclusiva do RH e da direção.")
    return consult(repo,actor,operation,offset,employee,admitted)
