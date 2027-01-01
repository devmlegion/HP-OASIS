"""Local draft: one institutional second-copy message per original certification."""
import base64
import hashlib
import re
from uuid import UUID
from urllib.error import HTTPError

from discord_documents import MAX_PDF_BYTES, DOCUMENT_COLOR, document_components, webhook_url, _plain_text
from rh_document_controls import reprint_action, require_manager, city_id, identifier
from rh_patient_grouped import CHANNELS, snowflake
from rh_patient_grouped_delivery import checked_url, safe_open, decode_response, file_receipt, request_for

TITLES = {
    "aeromedico": "Aeromédico", "socorrista": "Socorrista", "gam": "GAM",
    "psicologia": "Especialização em Psicologia", "obstetricia": "Especialização em Obstetrícia",
    "pediatria": "Especialização em Pediatria", "cirurgia": "Especialização em Cirurgia",
    "anestesiologia": "Especialização em Anestesiologia",
}
REJECTIONS = {400, 401, 403, 404, 413, 429}


def verified_file(row):
    pdf = base64.b64decode(row["arquivo"], validate=True)
    if not 5 <= len(pdf) <= MAX_PDF_BYTES or not pdf.startswith(b"%PDF-") or hashlib.sha256(pdf).hexdigest() != row["sha256"]:
        raise ValueError("PDF preservado divergente.")
    return pdf


def payload_for(code, row):
    name, city = row["nome"], city_id(row["id_cidade"])
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Nome original indisponível.")
    filename = f"2a-via-certificado-{code}.pdf"
    content = f"**2ª Via - Certificado de {_plain_text(TITLES[code])}**\n**Aluno:** {_plain_text(name)}\n**ID:** {city}"
    # A historical certificate may not have an instructor or conclusion date
    # stored as metadata; never fabricate either value.
    if row.get("instrutor_nome"):
        content += "\n**Instrutor responsável:** " + _plain_text(row["instrutor_nome"])
    if row.get("data_conclusao"):
        from datetime import date
        content += "\n**Conclusão:** " + date.fromisoformat(row["data_conclusao"]).strftime("%d/%m/%Y")
    return document_components(content, [{"id": 0, "filename": filename}], color=DOCUMENT_COLOR), filename


def deliver(code, row, base, settle, *, opener=safe_open):
    """Transport after durable reservation. At most one POST, never PATCH."""
    try:
        pdf = verified_file(row)
        payload, filename = payload_for(code, row)
        req = request_for(base, None, payload, pdf, filename)
    except Exception:
        settle("recusado", None, None)
        return "recusado"
    try:
        result = file_receipt(decode_response(opener, req))
        mid, canal = result.get("id"), result.get("channel_id")
        if canal != CHANNELS["segunda_via"] or not snowflake(mid):
            raise ValueError("Canal ou mensagem divergente.")
        if len(result["attachments"]) != 1 or result["attachments"][0]["filename"] != filename:
            raise ValueError("Anexo divergente.")
        if settle("publicado", mid, canal) == "publicado":
            return "publicado"
    except HTTPError as exc:
        if exc.code in REJECTIONS:
            settle("recusado", None, None)
            return "recusado"
    except Exception:
        pass
    try:
        settle("incerto", None, None)
    except Exception:
        pass
    return "incerto"


def action(payload, actor, repo, *, opener=safe_open):
    require_manager(actor, repo)
    op, code = payload.get("action"), payload.get("curso")
    if code not in TITLES or op not in {"copy_certificate_lookup", "copy_certificate_prepare", "copy_certificate_send"}:
        raise ValueError("Operação inválida.")
    city = city_id(payload.get("id_cidade"))
    expected = {"action","curso","id_cidade"} | ({"formacao_id"} if op != "copy_certificate_lookup" else set())
    if set(payload) != expected:
        raise ValueError("Dados inválidos.")
    args = {"p_func": actor["discord_id"], "p_curso": code, "p_cidade": city}
    query = "rpc/hp_rh_certificado_copia_"
    known = repo._request(query+"consultar_v1", payload=args)
    if op == "copy_certificate_lookup":
        if not isinstance(known, dict) or type(known.get("encontrado")) is not bool:
            raise ValueError("Consulta indisponível.")
        return known
    fid = identifier(payload["formacao_id"])
    if not known.get("encontrado") or known.get("formacao_id") != fid:
        raise ValueError("Certificado original divergente.")
    if known["estado"] not in ("disponivel", "preparado"):
        return known
    args["p_formacao"] = fid
    if op == "copy_certificate_prepare":
        pdf = None
        if known["estado"] == "disponivel":
            pdf = reprint_action({"action":"certificate_reprint_generate","curso":code,"id_cidade":city}, actor, repo)
        row = repo._request(query+"preparar_v1", payload={**args,"p_sha":hashlib.sha256(pdf).hexdigest() if pdf else None,
                    "p_arquivo":base64.b64encode(pdf).decode("ascii") if pdf else None})
        return verified_file(row) if row["estado"] == "preparado" else row
    if known["estado"] != "preparado":
        raise ValueError("Gere a segunda via antes de enviar.")
    # The current webhook resolver blocks preview/homologation. Validate the
    # destination before obtaining a reservation, and only use an approved URL.
    base = checked_url(webhook_url("RH"), "segunda_via", opener)
    row = repo._request(query+"reservar_v1", payload=args)
    if row["estado"] != "reservado":
        return row
    token = str(UUID(row["token"]))
    def settle(state, mid, canal):
        return repo._request(query+"receber_v1", payload={
            "p_func":actor["discord_id"],"p_formacao":fid,"p_token":token,
            "p_estado":state,"p_mensagem":mid,"p_canal":canal})
    state = deliver(code, row, base, settle, opener=opener)
    return {"estado":state, "ok":state=="publicado", "retryable":state=="recusado", "uncertain":state=="incerto"}
