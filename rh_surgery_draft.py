"""Preparation only for the fictional OASIS RP surgery services.
No active catalog, charge, issuance, webhook or protocol entrypoint is registered.
"""
from types import MappingProxyType
from pathlib import Path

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
# Fields common to current RP documents, layout and issuance still unresolved.
PATIENT_FIELDS = ("nome", "id", "procedimento")
REQUIRED_PROTOCOLS = MappingProxyType({code: PROTOCOL_CODE for code in SERVICES})
TEMPLATE = None
FIELD_POSITIONS = None
WEBHOOK = None

def require_release():
    raise PermissionError("Serviços cirúrgicos em preparação. Liberação, timbrado e valores pendentes de aprovação.")
