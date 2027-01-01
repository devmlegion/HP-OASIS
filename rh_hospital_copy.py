"""Local draft: immutable hospital reprints through the existing grouped publisher."""
import base64
import hashlib
import secrets
from datetime import datetime
from uuid import UUID
from discord_documents import TZ, MAX_PDF_BYTES, document_details
from rh_document_controls import clinical_reprint, identifier, city_id
from rh_availability import require_document
from rh_patient_grouped_delivery import process
from render_document import render_document
from supabase_repository import RepositoryError

def state(repo, uid, doc):
    return repo._request("rpc/hp_segunda_via_estado_v1",payload={"p_func":uid,"p_documento":doc})

def get_pdf(repo, uid, doc):
    return repo._request("rpc/hp_segunda_via_pdf_v1",payload={"p_func":uid,"p_documento":doc})

def bytes_from(row):
    pdf=base64.b64decode(row["arquivo"],validate=True)
    if not 5<=len(pdf)<=MAX_PDF_BYTES or not pdf.startswith(b"%PDF-") or hashlib.sha256(pdf).hexdigest()!=row["sha256"]:
        raise RepositoryError("PDF preservado divergente.")
    return pdf

def action(payload,actor,repo,validate_fields):
    uid=actor["discord_id"]
    op=payload.get("action")
    key=payload.get("tipo")
    city=city_id(payload.get("id_cidade"))
    if op=="copy_hospital_lookup":
        if set(payload)!={"action","tipo","id_cidade","offset"}:raise ValueError("Busca inválida.")
        result=clinical_reprint(actor,repo,key,city,offset=payload["offset"])
        for row in result["documents"]:
            row.update(state(repo,uid,identifier(row["id"])))
        return result
    if op not in ("copy_hospital_prepare","copy_hospital_send") or set(payload)!={"action","tipo","id_cidade","documento_id"}:
        raise ValueError("Operação inválida.")
    doc=identifier(payload["documento_id"])
    original=clinical_reprint(actor,repo,key,city,doc=doc)
    if not original:raise ValueError("Documento original não localizado.")
    row=get_pdf(repo,uid,doc)
    if row["estado"]=="disponivel" and op=="copy_hospital_prepare":
        require_document(repo,key,True)
        values=dict(original["dados_originais"])
        values.update(medico_nome=original["medico_nome"],medico_fonte=original["fonte_assinatura"])
        issued=datetime.fromisoformat(original["emitido_em"].replace("Z","+00:00"))
        if issued.tzinfo is None:raise ValueError("Data original inválida.")
        issued=issued.astimezone(TZ)
        validate_fields(key,values)
        details=document_details(key,values,issued)
        if details["patient_id"]!=original["id_paciente"]:raise ValueError("Identidade original divergente.")
        pdf=render_document(key,values,True,issued=issued,reissued=datetime.now(TZ))
        if not 5<=len(pdf)<=MAX_PDF_BYTES or not pdf.startswith(b"%PDF-"):raise ValueError("PDF inválido.")
        try:
            repo._request("rpc/hp_paciente_agrupado_registrar_v1",payload={
                "p_func":uid,"p_fonte":"documento","p_referencia":doc,"p_tipo":key,"p_segunda":True,
                "p_operacao":secrets.token_hex(32),"p_paciente":city.lstrip("0"),"p_dados":details,
                "p_sha":hashlib.sha256(pdf).hexdigest(),"p_arquivo":base64.b64encode(pdf).decode("ascii")})
        except RepositoryError:
            # A competing prepare may have won. The unique original guard
            # prevents duplication. If no authoritative record exists, fail closed.
            row=get_pdf(repo,uid,doc)
            if row["estado"]=="disponivel":raise
        row=get_pdf(repo,uid,doc)
    if row["estado"]!="preparado":return row
    pdf=bytes_from(row)
    if op=="copy_hospital_prepare":return pdf
    require_document(repo,key,True)
    result=process(actor,str(UUID(row["id"])),key,True,pdf,repo)
    receipt=state(repo,uid,doc)
    # Institutional delivery is authoritative for the charge. The grouped
    # follow-up can still need reconciliation; do not POST a second copy again.
    if receipt["estado"]=="publicado":
        return {**receipt,"ok":True,"agrupamento_pendente":not result.get("ok")}
    return {**result,**receipt}
