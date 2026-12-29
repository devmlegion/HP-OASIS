"""Persisted UI completion, independent of the academic approval."""
from supabase_repository import RepositoryError

def finalized(repo,row):
    data=repo._request("rpc/hp_rh_certificacao_etapa_v1",payload={"p_id":row["id"]})
    if not isinstance(data,dict) or type(data.get("finalizado")) is not bool:
        raise RepositoryError("Etapa da certificação não confirmada.")
    return data["finalizado"]

def finish(repo,row,actor):
    d=repo._request("rpc/hp_rh_certificacao_etapa_v1",payload={"p_id":row["id"],"p_responsavel":actor["discord_id"]})
    if not isinstance(d,dict) or d.get("finalizado") is not True:
        raise RepositoryError("Finalização do curso não confirmada.")
    return {"ok":True,"message":"Curso finalizado. O certificado original foi preservado."}
