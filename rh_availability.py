"""Temporary service availability. Never extends existing role permissions."""
from supabase_repository import SupabaseRepository, RepositoryError

BLOCKED = "Serviço temporariamente bloqueado pela Direção."
PROTOCOL_ITEMS = {
    "psicologia": ("consulta_psicologo",),
    "adoption": ("consulta_psicologo", "laudo_adocao"),
    "weapons": ("consulta_psicologo", "laudo_porte_armas"),
    "apprentice": ("consulta_psicologo", "laudo_jovem_aprendiz"),
    "pre_cirurgica": ("consulta_psicologo", "laudo_pre_cirurgica"),
    "obstetricia": ("consulta_obstetra",),
    "prenatal": ("consulta_obstetra", "pre_natal"),
    "pediatria": ("consulta_pediatra",),
}
DOCUMENT_ITEMS = {
    **PROTOCOL_ITEMS, "blood": ("exame_sangue",), "urine": ("exame_urina",),
    "amniocentesis": ("amniocentese",), "toxoplasmosis": ("toxoplasmose",),
    "dna": ("teste_dna",), "pregnancyTest": ("consulta_obstetra", "teste_beta_hcg"),
    "ultra3": PROTOCOL_ITEMS["prenatal"], "ultra6": PROTOCOL_ITEMS["prenatal"],
    "gestante": PROTOCOL_ITEMS["prenatal"],
    "vaccination": ("consulta_pediatra", "carteira_vacinacao"),
}
SECOND_ITEMS = {"adoption": "segunda_via_adocao", "apprentice": "segunda_via_jovem_aprendiz",
                "birth": "segunda_via_nascimento", "vaccination": "segunda_via_vacinacao"}

def require(repo, keys):
    if keys and repo._request("rpc/hp_disponibilidade_exigir_v1", payload={"p_chaves": list(keys)}) is not True:
        raise RepositoryError("Disponibilidade não confirmada.")

def document_keys(key, second=False, values=None):
    if second:
        if key not in SECOND_ITEMS:raise ValueError("Documento sem segunda via disponível.")
        return ["item:" + SECOND_ITEMS[key]]
    if key == "birth":
        types = {"Parto Normal":"parto_normal","Parto Cesárea":"parto_cesarea","Parto Fora do Hospital":"parto_fora"}
        code = types.get(values.get("tipo_parto")) if isinstance(values,dict) else None
        return ["item:"+code] if code else ["grupo:Obstetrícia"]
    return ["item:"+c for c in DOCUMENT_ITEMS.get(key, ())]

def require_document(repo, key, second=False, values=None):
    require(repo,document_keys(key,second,values))

def action(payload, actor, repo=None):
    repo = repo or SupabaseRepository()
    uid = actor["discord_id"]
    operation = payload.get("action")
    if operation == "availability_list" and set(payload) == {"action"}:
        result = repo._request("rpc/hp_disponibilidade_consultar_v1", payload={"p_func": uid})
    elif operation == "availability_set" and set(payload) == {"action","key","blocked"}:
        from repasse_service import direction
        if not direction(actor):
            raise PermissionError("Operação exclusiva da Direção.")
        key, blocked = payload["key"], payload["blocked"]
        if not isinstance(key,str) or not 1 <= len(key) <= 180 or type(blocked) is not bool:
            raise ValueError("Serviço inválido.")
        result = repo._request("rpc/hp_disponibilidade_alterar_v1", payload={"p_func":uid,"p_chave":key,"p_bloquear":blocked})
    else:
        raise ValueError("Operação inválida.")
    if not isinstance(result,dict) or not isinstance(result.get("bloqueados"),list) or not isinstance(result.get("alvos"),list):
        raise RepositoryError("Disponibilidade não confirmada.")
    return result
