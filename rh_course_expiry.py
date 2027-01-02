"""Publish audited automatic course expirations using the existing group receipt."""
from supabase_repository import RepositoryError
from rh_courses import SELECT, course_history, identifier, instant
from rh_course_grouped_flow import state, deliver_group
from rh_patient_grouped import snowflake
from rh_patient_grouped_delivery import safe_open

def pending_ids(repo):
    data = repo._request("rpc/hp_rh_curso_expiracao_pendentes_v1", payload={})
    if not isinstance(data, list) or len(data) > 100:
        raise RepositoryError("Fila de cancelamentos indisponível.")
    ids = []
    for item in data:
        if not isinstance(item, dict) or set(item) != {"solicitacao_id"}:
            raise RepositoryError("Fila de cancelamentos divergente.")
        ids.append(identifier(item["solicitacao_id"]))
    if len(ids) != len(set(ids)):
        raise RepositoryError("Fila de cancelamentos duplicada.")
    return ids


def publish_expiry(repo, request_id, *, opener=safe_open):
    """Never POST a new group or a certificate, including a changed reservation."""
    key = identifier(request_id)
    audit = repo._request("rpc/hp_rh_curso_expiracao_publicacao_v1", payload={"p_id": key})
    if not isinstance(audit, dict) or audit.get("solicitacao_id") != key:
        raise PermissionError("Cancelamento automático não auditado.")
    mid = audit.get("agrupamento_mensagem_id")
    if not snowflake(mid):
        raise RepositoryError("Agrupamento original não confirmado.")
    rows = repo._request("rh_solicitacoes_cursos", {"id": "eq." + key,
                         "discord_canal_separado": "eq.true", "select": SELECT, "limit": 1})
    if not isinstance(rows, list) or len(rows) != 1:
        raise RepositoryError("Solicitação não localizada.")
    row = rows[0]
    if (row.get("id") != key or row.get("situacao") != "cancelado"
            or row.get("discord_canal_separado") is not True
            or row.get("certificado_emitido_em") or row.get("discord_certificado_mensagem_id")
            or not instant(audit.get("cancelado_em"))
            or instant(row.get("finalizado_em")) != instant(audit["cancelado_em"])):
        raise PermissionError("Solicitação ou certificado divergente.")
    mode, records = state(repo, [row])
    info = records[key]
    if (mode != "agrupado" or info.get("mensagem_id") != mid
            or info.get("incerto") or info.get("reserva_estado")):
        raise PermissionError("Agrupamento divergente ou aguardando conferência.")
    event = course_history(repo, row)
    if not event or not event.get("dados_novos", {}).get("cancelamento_automatico_prazo"):
        raise RepositoryError("Histórico automático não confirmado.")
    if info.get("confirmado_em") and instant(info["revisao"]) == instant(row["atualizado_em"]):
        return {"ok": True, "message": "Agrupamento já confirmado.", "mensagem_id": mid}
    _, message = deliver_group(repo, row, opener=opener, expected_message_id=mid)
    mode, records = state(repo, [row])
    info = records[key]
    done = bool(mode == "agrupado" and info.get("mensagem_id") == mid
                and info.get("confirmado_em") and not info.get("incerto")
                and not info.get("reserva_estado")
                and instant(info["revisao"]) == instant(row["atualizado_em"]))
    return {"ok": done, "message": message, "mensagem_id": mid}

