"""Monthly recognition, based exclusively on the finished existing ranking."""
from datetime import date
from supabase_repository import SupabaseRepository, RepositoryError

def action(payload,actor,repo=None):
    repo=repo or SupabaseRepository()
    op=payload.get("action")
    uid=actor["discord_id"]
    admin=actor.get("access")=="admin" and "director" in actor.get("signature_roles",[])
    if op in ("monthly_award_get","monthly_award_history") and set(payload)=={"action"}:
        history=op.endswith("history")
        if history and not admin:raise PermissionError("Histórico exclusivo do Diretor.")
        result=repo._request("rpc/hp_destaques_consultar_v1",payload={"p_func":uid,"p_historico":history})
    elif op=="monthly_award_visibility" and set(payload)=={"action","month","hidden"}:
        if not admin:raise PermissionError("Operação exclusiva do Diretor.")
        try:
            month=date.fromisoformat(payload["month"])
            if month.day!=1 or type(payload["hidden"]) is not bool:raise ValueError()
        except (TypeError,ValueError):raise ValueError("Destaque inválido.") from None
        result=repo._request("rpc/hp_destaques_visibilidade_v1",payload={"p_func":uid,"p_mes":month.isoformat(),"p_oculto":payload["hidden"]})
    else:raise ValueError("Operação inválida.")
    if not isinstance(result,dict) or type(result.get("gerenciar")) is not bool:
        raise RepositoryError("Destaque indisponível.")
    # Explicit allowlist: no financial values or Discord user IDs in the response.
    def safe(row):
        if row is None:return None
        if not isinstance(row,dict) or not isinstance(row.get("nome"),str) or type(row.get("oculto")) is not bool:
            raise RepositoryError("Destaque inconsistente.")
        return {k:row.get(k) for k in ("mes_referencia","nome","id_cidade","oculto")}
    allowed=admin and result["gerenciar"]
    return {"gerenciar":allowed,"destaque":safe(result.get("destaque")),
            "historico":[safe(r) for r in result.get("historico") or []] if allowed and op!="monthly_award_get" else []}
