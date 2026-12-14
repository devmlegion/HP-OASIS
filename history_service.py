"""History service shared by local tests and future protected production routes."""
from supabase_repository import SupabaseRepository, RepositoryError

def history_action(kind, payload, identity, repository=None):
    if not isinstance(identity,dict) or not identity.get("discord_id") or not identity.get("name"):
        raise PermissionError("Acesso não autorizado.")
    if kind not in ("vaccination","pregnancy") or not isinstance(payload,dict):
        raise ValueError("Solicitação inválida.")
    repo=repository if repository is not None else SupabaseRepository()
    action=payload.get("action")
    if action=="load":
        id_value=str(payload.get("id") or "").strip()
        if not id_value or len(id_value)>80:raise ValueError("Informe um ID válido.")
        data=repo.vaccination(id_value) if kind=="vaccination" else repo.pregnancy(id_value)
        if kind=="vaccination":return {"fields":data,"found":data is not None}
        return {"fields":data["fields"] if data else None,"found":bool(data),"gestacao_id":data.get("gestacao_id") if data else None}
    if action=="save":
        values=payload.get("values")
        if not isinstance(values,dict):raise ValueError("Dados inválidos.")
        # The RP name is chosen by the professional, not the Discord ID.
        name=str(values.get("medico_nome") or "").strip()
        if not name or len(name)>120:raise ValueError("Informe o nome do profissional responsável.")
        actor={"discord_id":identity["discord_id"],"name":name}
        if kind=="vaccination":
            repo.save_vaccination(values,actor)
            id_value=values["id_crianca"]
        else:
            repo.save_pregnancy(values,actor)
            id_value=values["id"]
        try:
            result=history_action(kind,{"action":"load","id":id_value},identity,repo)
        except RepositoryError as err:
            raise RepositoryError("O histórico foi gravado, mas não pôde ser recarregado. Busque novamente pelo ID.") from err
        if not result.get("found"):
            raise RepositoryError("O histórico foi gravado, mas não pôde ser recuperado. Busque novamente pelo ID.")
        return result
    raise ValueError("Ação inválida.")
