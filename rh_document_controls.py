"""Administrative certificate copies and restricted in-game patient records."""
import re
from uuid import UUID
from datetime import datetime
from supabase_repository import SupabaseRepository, RepositoryError
from rh_identity import synchronize, public_identity
from rh_courses import COURSES, document_key
from rh_specializations import SPECIALIZATIONS
from training_documents import (render_certificate, render_specialization_certificate,
                                SPECIALIZATION_FONTS)
from specialty_fonts import course_fonts
from discord_documents import MAX_PDF_BYTES

MANAGERS = {"Diretor", "Diretora", "Médico Administrativo"}
DIRECTION = {"Diretor", "Diretora"}
READ_TYPES = {"Psicólogo": {"adoption", "weapons", "apprentice"},
              "Pediatra": {"adoption", "apprentice", "birth"},
              "Obstetra": {"birth"}}
WRITE_TYPES = {"Psicólogo": {"adoption", "weapons", "apprentice"},
               "Obstetra": {"birth"}}
RECORD_TYPES = {"adoption", "weapons", "apprentice", "birth"}
REQUIRED_RECORDS = RECORD_TYPES - {"birth"}
REPRINT_TYPES = {"adoption", "apprentice", "birth", "vaccination"}
ARCHIVE_NOTICE = "Laudo inserido nos Documentos/Prontuários do HPSUL"

def active(identity):
    return identity.get("situacao") in ("ativo", "ausente")

def manager(identity):
    return active(identity) and identity.get("cargo") in MANAGERS

def record_scope(identity, write=False):
    if not active(identity): return set()
    role = identity.get("cargo")
    if role in DIRECTION: return set(RECORD_TYPES)
    return set((WRITE_TYPES if write else READ_TYPES).get(role, set()))

def identity_for(actor, repo):
    return public_identity(synchronize(actor, repo), actor)

def require_manager(actor, repo):
    if not manager(identity_for(actor, repo)):
        raise PermissionError("Segunda via exclusiva do Médico Administrativo e da Direção.")

def city_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,30}", value.strip()):
        raise ValueError("Informe um ID válido.")
    return value.strip()

def patient_id(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80:
        raise ValueError("Informe um ID válido.")
    return value.strip()

def identifier(value):
    try: return str(UUID(value))
    except (ValueError, TypeError, AttributeError): raise ValueError("Registro inválido.") from None

def note_fields(value, required=True):
    if value is None and not required: return None
    if not isinstance(value, dict) or set(value) != {"laudo", "observacoes"}:
        raise ValueError("Informe o laudo interno antes de gerar o documento.")
    clean = {}
    for key, limit in (("laudo", 4000), ("observacoes", 2000)):
        field = value[key]
        if not isinstance(field, str) or len(field.strip()) > limit or "\x00" in field:
            raise ValueError("Registro interno inválido ou extenso demais.")
        clean[key] = field.strip()
    if not clean["laudo"]:
        raise ValueError("Informe o laudo interno antes de gerar o documento.")
    return clean

def register_record(actor, repo, kind, details, issued, note, original):
    if kind not in RECORD_TYPES or kind not in record_scope(identity_for(actor, repo), True):
        raise PermissionError("Registro interno exclusivo da especialidade responsável.")
    clean = note_fields(note)
    result = repo._request("rpc/hp_prontuario_registrar_emissao", payload={
        "p_responsavel": actor["discord_id"], "p_tipo": kind,
        "p_id_paciente": patient_id(details["patient_id"]), "p_nome_paciente": details["patient"],
        "p_emitido_em": issued.isoformat(), "p_laudo": clean["laudo"],
        "p_observacoes": clean["observacoes"], "p_documento": original})
    if not isinstance(result, dict) or not result.get("id"):
        raise RepositoryError("Não foi possível confirmar o registro interno.")
    identifier(result["id"])
    return result

def clinical_reprint(actor, repo, key, city, offset=0, doc=None):
    require_manager(actor, repo)
    if key not in REPRINT_TYPES or type(offset) is not int or not 0 <= offset <= 100000:
        raise ValueError("Consulta de segunda via inválida.")
    city = patient_id(city)
    data = repo._request("rpc/hp_documento_segunda_via", payload={
        "p_responsavel": actor["discord_id"], "p_tipo": key,
        "p_id_paciente": city, "p_offset": offset,
        "p_documento": identifier(doc) if doc is not None else None})
    if doc is None:
        if not isinstance(data, dict) or not isinstance(data.get("documents"), list) or type(data.get("more")) is not bool:
            raise RepositoryError("Consulta de documentos indisponível.")
    elif data is not None and (not isinstance(data, dict) or data.get("id") != doc or
                               data.get("tipo_documento") != key or data.get("id_paciente") != city):
        raise RepositoryError("Documento original divergente.")
    return data

def reprint_action(payload, actor, repo=None):
    action = payload.get("action")
    if action not in ("certificate_reprint_lookup", "certificate_reprint_generate") or set(payload) != {"action","curso","id_cidade"}:
        raise ValueError("Operação de segunda via inválida.")
    code = payload["curso"]
    if code not in COURSES and code not in SPECIALIZATIONS:
        raise ValueError("Curso inválido.")
    city = city_id(payload["id_cidade"])
    repo = repo or SupabaseRepository()
    require_manager(actor, repo)
    data = repo._request("rpc/hp_rh_certificado_segunda_via", payload={
        "p_responsavel": actor["discord_id"], "p_curso": code, "p_id_cidade": city})
    if data is None:
        if action.endswith("lookup"): return {"encontrado": False}
        raise ValueError("Não existe certificado emitido pelo fluxo normal para este aluno.")
    if (not isinstance(data, dict) or data.get("curso_codigo") != code
        or any(not isinstance(data.get(k),str) or not data[k].strip() for k in
            ("solicitacao_id","aluno_nome","aluno_id_cidade","instrutor_nome","fonte","data_conclusao"))):
        raise RepositoryError("Certificado original inconsistente.")
    identifier(data["solicitacao_id"])
    if action.endswith("lookup"):
        return {"encontrado": True, "nome": data["aluno_nome"], "data_conclusao": data["data_conclusao"]}
    fields = {"nome":data["aluno_nome"],"id":data["aluno_id_cidade"],
              "medico_nome":data["instrutor_nome"],"medico_fonte":data["fonte"]}
    if code in COURSES:
        key = document_key(code)
        # Rendering only: this scoped role is derived from the immutable original,
        # never an authorization to teach or to create a new certificate.
        original_role = "aero" if code == "aeromedico" else "soc"
        if data["fonte"] not in course_fonts(key, [original_role]):
            raise RepositoryError("Fonte original incompatível com o curso.")
        pdf = render_certificate(key, {**fields,"resultado":"APROVADO"}, {"signature_roles":[original_role]})
    else:
        if data["fonte"] not in SPECIALIZATION_FONTS:
            raise RepositoryError("Fonte original incompatível com a especialização.")
        title,key,_ = SPECIALIZATIONS[code]
        pdf = render_specialization_certificate(key,fields,title)
    if not isinstance(pdf,bytes) or not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:
        raise RepositoryError("Não foi possível reconstruir o certificado.")
    # Reuse the existing official second-copy stamp, in the free space
    # below the body and above the signatures. The original PDF artwork,
    # data, signatures and certificate record remain unchanged.
    import fitz
    from PIL import Image
    from io import BytesIO
    from pathlib import Path
    stamp_path=Path(__file__).resolve().parent/"assets"/"pdf"/"stamps"/"second.png"
    with Image.open(stamp_path) as stamp:
        stamp=stamp.convert("RGBA")
        stamp.thumbnail((800,800),Image.Resampling.LANCZOS)
        buf=BytesIO();stamp.save(buf,format="PNG")
        stamp_bytes=buf.getvalue()
    with fitz.open(stream=pdf,filetype="pdf") as doc:
        page=doc[0]
        width=90 if code in COURSES else 72
        center_y=284 if code in COURSES else 233
        height=width*682/2048
        rect=fitz.Rect(page.rect.width/2-width/2,center_y-height/2,
                       page.rect.width/2+width/2,center_y+height/2)
        page.insert_image(rect,stream=stamp_bytes,overlay=True)
        metadata=doc.metadata
        metadata["title"] += " — 2ª VIA"
        doc.set_metadata(metadata)
        result=doc.tobytes(garbage=4,deflate=True)
        if len(result)>MAX_PDF_BYTES:raise RepositoryError("Segunda via excede o limite de tamanho.")
        return result

def records_action(payload, actor, repo=None):
    action = payload.get("action")
    schemas = {"prontuario_list":{"action","id_paciente","offset"},
               "prontuario_complemento":{"action","id","laudo","observacoes"}}
    if action not in schemas or set(payload) != schemas[action]:
        raise ValueError("Operação de prontuário inválida.")
    repo = repo or SupabaseRepository()
    identity = identity_for(actor, repo)
    if not record_scope(identity, action == "prontuario_complemento"):
        raise PermissionError("Prontuários restritos à especialidade e à Direção.")
    if action == "prontuario_complemento":
        note = note_fields({"laudo":payload["laudo"],"observacoes":payload["observacoes"]})
        data=repo._request("rpc/hp_prontuario_complementar", payload={
            "p_responsavel":actor["discord_id"],"p_id":identifier(payload["id"]),
            "p_laudo":note["laudo"],"p_observacoes":note["observacoes"]})
        if not isinstance(data,dict) or not data.get("id"):
            raise RepositoryError("Complemento não confirmado.")
        return {"ok":True}
    offset=payload["offset"]
    if type(offset) is not int or not 0<=offset<=100000:
        raise ValueError("Página inválida.")
    data=repo._request("rpc/hp_prontuario_consultar",payload={
        "p_responsavel":actor["discord_id"],"p_id_paciente":patient_id(payload["id_paciente"]),"p_offset":offset})
    if not isinstance(data,dict) or not isinstance(data.get("rows"),list) or type(data.get("mais")) is not bool:
        raise RepositoryError("Prontuário indisponível.")
    scope=record_scope(identity); write=record_scope(identity,True)
    fields=("id","tipo_documento","id_paciente","nome_paciente","profissional_nome","laudo","observacoes","registrado_em","complemento_de")
    rows=[]
    for row in data["rows"]:
        if (not isinstance(row,dict) or row.get("tipo_documento") not in scope
            or row.get("id_paciente") != patient_id(payload["id_paciente"])):
            raise RepositoryError("Registro de prontuário divergente.")
        identifier(row["id"])
        rows.append({**{k:row.get(k) for k in fields},"pode_complementar":row["tipo_documento"] in write})
    return {"rows":rows,"mais":data["mais"]}
