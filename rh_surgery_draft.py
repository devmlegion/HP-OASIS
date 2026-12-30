"""Preparation only for the fictional OASIS RP surgery services.
PDF layout prepared locally. No active catalog, charge, issuance, webhook or protocol entrypoint is registered.
"""
from types import MappingProxyType
from pathlib import Path
import re

ENABLED = False
PROTOCOL_CODE = "pre_cirurgica"
PROTOCOL_TITLE = "Laudo Psicológico – Avaliação Pré-Cirúrgica"
PLACEHOLDER_PRICES = MappingProxyType({
    PROTOCOL_CODE: 20000, "mudanca_genero": 100000,
    "crescimento": 100000, "plastica_facial": 100000,
})
SERVICES = MappingProxyType({
    "mudanca_genero": "Mudança de Gênero",
    "crescimento": "Crescimento",
    "plastica_facial": "Plástica Facial",
})
QUESTIONS = (
    "Qual procedimento deseja realizar?",
    "Qual a motivação para essa mudança?",
    "Há quanto tempo deseja realizar o procedimento?",
    "Essa decisão foi tomada voluntariamente?",
    "Quais são suas expectativas após o procedimento?",
    "Existe alguma preocupação quanto ao resultado?",
    "Está ciente da necessidade de acompanhamento após o procedimento?",
    "Confirma sua decisão de prosseguir?",
)
# Approved template follows the existing psychology documents.
PATIENT_FIELDS = ("nome", "id", "nascimento", "sexo", "idade", "telefone", "procedimento", "parecer")
REQUIRED_PROTOCOLS = MappingProxyType({code: PROTOCOL_CODE for code in SERVICES})
TEMPLATE = Path(__file__).resolve().parent / "assets" / "pdf" / "templates" / "pre_cirurgica.pdf"
FIELD_POSITIONS = Path(__file__).resolve().parent / "assets" / "pdf" / "fields.json"
WEBHOOK = None

def require_release():
    if ENABLED:
        return
    raise PermissionError("Serviços cirúrgicos em preparação. Aguardando integração e validação do catálogo e das permissões.")

PROCEDURE_NAMES = tuple(SERVICES.values())

def validate_document(values):
    """A single procedure and a recorded decision are required, never inferred."""
    if not isinstance(values, dict) or values.get("procedimento") not in PROCEDURE_NAMES:
        raise ValueError("Selecione um procedimento cirúrgico válido.")
    if values.get("parecer") not in ("APTO","INAPTO"):
        raise ValueError("Selecione o parecer do laudo.")
    for field in PATIENT_FIELDS:
        value=values.get(field)
        if not isinstance(value,str) or not value.strip() or len(value.strip())>150:
            raise ValueError("Preencha os dados do paciente corretamente.")
    if not values["id"].strip().isdigit() or not values["id"].strip().lstrip("0") or len(values["id"].strip())>30:
        raise ValueError("Informe um ID válido.")

def filter_catalog_source(source):
    """Do not expose draft items to the browser or financial price parser."""
    if ENABLED:
        return source
    filtered, count = re.subn(r"/\* HP_SURGERY_BEGIN \*/.*?/\* HP_SURGERY_END \*/", "", source, flags=re.S)
    if count != 2 or "HP_SURGERY_BEGIN" in filtered or "HP_SURGERY_END" in filtered:
        raise ValueError("Estrutura dos serviços cirúrgicos inválida.")
    return filtered

def catalog_limit():
    return 34 + (4 if ENABLED else 0)


def authorization_scope(identity):
    """The surgeon receives authorization only, not access to psychology notes."""
    return (identity.get("situacao") in ("ativo", "ausente")
            and identity.get("cargo") in ("Cirurgião", "Diretor", "Diretora"))

def authorization_lookup(payload, actor, repo=None):
    require_release()
    from rh_document_controls import identity_for, city_id
    from supabase_repository import SupabaseRepository, RepositoryError
    if set(payload) != {"action", "id_paciente", "procedimento"} or payload["action"] != "surgery_authorization":
        raise ValueError("Consulta de autorização inválida.")
    patient = city_id(payload["id_paciente"]).lstrip("0")
    procedure = payload["procedimento"]
    if not patient or not isinstance(procedure, str) or procedure not in SERVICES:
        raise ValueError("Informe o ID e o procedimento corretamente.")
    repo = repo or SupabaseRepository()
    if not authorization_scope(identity_for(actor, repo)):
        raise PermissionError("Consulta de autorização exclusiva da Cirurgia e Direção.")
    row = repo._request("rpc/hp_cirurgia_autorizacao_v1", payload={
        "p_func": actor["discord_id"], "p_paciente": patient, "p_procedimento": procedure})
    if not isinstance(row, dict) or row.get("situacao") not in ("sem_laudo", "apto", "inapto", "utilizado"):
        raise RepositoryError("Não foi possível confirmar a autorização cirúrgica.")
    if type(row.get("autorizado")) is not bool or row["autorizado"] != (row["situacao"] == "apto"):
        raise RepositoryError("Autorização cirúrgica divergente.")
    if row.get("procedimento") != procedure or row.get("id_paciente") != patient:
        raise RepositoryError("Autorização cirúrgica divergente.")
    return {**{k: row.get(k) for k in ("id_paciente", "procedimento", "situacao", "autorizado", "nome_paciente", "emitido_em")}, "historico": sanitize_history(row.get("historico"))}

def sanitize_history(rows):
    from supabase_repository import RepositoryError
    if not isinstance(rows,list):
        raise RepositoryError("Histórico cirúrgico indisponível.")
    result=[]
    for row in rows:
        if not isinstance(row,dict) or row.get("procedimento") not in SERVICES or not isinstance(row.get("realizado_em"),str) or not isinstance(row.get("profissional_nome"),str):
            raise RepositoryError("Histórico cirúrgico divergente.")
        result.append({k:row[k] for k in ("procedimento","realizado_em","profissional_nome")})
    return result

def patient_history(repo,uid,patient):
    require_release()
    from rh_document_controls import city_id
    from supabase_repository import RepositoryError
    patient=city_id(patient).lstrip("0")
    if not patient:raise ValueError("Informe um ID válido.")
    row=repo._request("rpc/hp_cirurgia_historico_v1",payload={"p_func":uid,"p_paciente":patient})
    if not isinstance(row,dict) or row.get("id_paciente")!=patient or (row.get("nome_paciente") is not None and not isinstance(row["nome_paciente"],str)):
        raise RepositoryError("Cadastro cirúrgico divergente.")
    return {"id_paciente":patient,"nome_paciente":row.get("nome_paciente"),"historico":sanitize_history(row.get("historico"))}


def history_scope(identity):
    return authorization_scope(identity) or (
        identity.get("situacao") in ("ativo", "ausente") and identity.get("cargo") == "Psicólogo")

def record_history(repo, identity, uid, patient):
    """Restricted summary for the existing records panel, never raw psychology notes."""
    require_release()
    from rh_document_controls import city_id
    from supabase_repository import RepositoryError
    if not history_scope(identity):
        raise PermissionError("Histórico exclusivo da Cirurgia, Psicologia e Direção.")
    patient = city_id(patient).lstrip("0")
    if not patient:
        raise ValueError("Informe um ID válido.")
    row = repo._request("rpc/hp_cirurgia_prontuario_v1", payload={"p_func":uid,"p_paciente":patient})
    if not isinstance(row,dict) or row.get("id_paciente") != patient or (row.get("nome_paciente") is not None and not isinstance(row["nome_paciente"],str)):
        raise RepositoryError("Cadastro cirúrgico divergente.")
    statuses = row.get("autorizacoes")
    if not isinstance(statuses,list) or len(statuses)!=len(SERVICES):
        raise RepositoryError("Autorizações cirúrgicas indisponíveis.")
    validated = {}
    for item in statuses:
        if not isinstance(item,dict) or not isinstance(item.get("procedimento"),str) or item["procedimento"] not in SERVICES or item["procedimento"] in validated or item.get("situacao") not in ("apto","inapto","sem_laudo","utilizado"):
            raise RepositoryError("Autorização cirúrgica divergente.")
        issued=item.get("emitido_em")
        if (item["situacao"]=="sem_laudo" and issued is not None) or (item["situacao"]!="sem_laudo" and not isinstance(issued,str)):
            raise RepositoryError("Emissão de laudo divergente.")
        validated[item["procedimento"]]={k:item.get(k) for k in ("procedimento","situacao","emitido_em")}
    return {"id_paciente":patient,"nome_paciente":row.get("nome_paciente"),
        "historico":sanitize_history(row.get("historico")),
        "autorizacoes":[validated[code] for code in SERVICES]}
