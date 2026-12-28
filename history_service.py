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
        current=repo.vaccination(values.get("id_crianca")) if kind=="vaccination" else repo.pregnancy(values.get("id"))
        fields=(current or {}) if kind=="vaccination" else (current or {}).get("fields",{})
        # Do not accept alterations to previously registered identity, laboratory
        # data or completed history rows. Missing historical values may be filled.
        protected=("nome_crianca","nascimento_crianca","sexo_crianca","responsavel","id_responsavel","parentesco","telefone_responsavel","tipo_sanguineo","alergias") if kind=="vaccination" else ("nome","telefone","previsao_parto")
        for k in protected:
            if fields.get(k) not in (None,"") and str(values.get(k,"")).strip()!=str(fields[k]).strip():
                raise ValueError("Dados anteriores protegidos. Recarregue o cadastro.")
        for k,v in fields.items():
            if "_data_" not in k or not k.startswith(("vacina_","gest_consulta_","gest_exame_")) or not v:continue
            i=k.rsplit("_",1)[1]
            companion=("vacina_obs_" if k.startswith("vacina_") else "gest_consulta_idade_" if k.startswith("gest_consulta_") else "gest_exame_resultado_")+i
            if str(values.get(k,""))!=str(v) or str(values.get(companion,"") or "")!=str(fields.get(companion,"") or ""):
                raise ValueError("Registros anteriores protegidos. Recarregue o histórico.")
        if kind=="vaccination":
            repo.save_vaccination(values,actor,protocol_id=payload["atendimento_id"]) if payload.get("atendimento_id") else repo.save_vaccination(values,actor)
            id_value=values["id_crianca"]
        else:
            repo.save_pregnancy(values,actor,protocol_id=payload["atendimento_id"]) if payload.get("atendimento_id") else repo.save_pregnancy(values,actor)
            id_value=values["id"]
        try:
            result=history_action(kind,{"action":"load","id":id_value},identity,repo)
        except RepositoryError as err:
            raise RepositoryError("O histórico foi gravado, mas não pôde ser recarregado. Busque novamente pelo ID.") from err
        if not result.get("found"):
            raise RepositoryError("O histórico foi gravado, mas não pôde ser recuperado. Busque novamente pelo ID.")
        return result
    raise ValueError("Ação inválida.")
