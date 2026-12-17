"""Server-side identity for the fictional hospital's RH module."""
import re
from urllib.request import urlopen
from supabase_repository import SupabaseRepository, RepositoryError

ROLE_NAMES = {
    "diretor": "Diretor", "diretora": "Diretora",
    "medico_administrativo": "Médico Administrativo",
    "coordenador_medico": "Coordenador Médico",
    "medico_especialista": "Médico Especialista",
    "psicologo": "Psicólogo", "obstetra": "Obstetra", "pediatra": "Pediatra",
    "medico_residente": "Médico Residente", "socorrista": "Socorrista",
    "aeromedico": "Aeromédico", "enfermeiro": "Enfermeiro(a)",
    "auxiliar_enfermagem": "Auxiliar de Enfermagem", "jovem_aprendiz": "Jovem Aprendiz",
}
MANAGERS = {"diretor", "diretora", "medico_administrativo"}

def member_fields(actor):
    """Accept only a freshly verified guild member, never a browser-provided identity."""
    uid = str(actor.get("discord_id", ""))
    nick = actor.get("_rh_nickname")
    roles = actor.get("_rh_roles")
    if not re.fullmatch(r"[0-9]{17,20}", uid) or not isinstance(roles, list):
        raise PermissionError("Não foi possível confirmar sua identidade funcional no Discord.")
    if not isinstance(nick, str) or len(nick) > 120 or "|" not in nick:
        raise ValueError("Seu apelido no Discord precisa terminar com | e o ID da cidade.")
    name, city_id = (v.strip() for v in nick.rsplit("|", 1))
    # Do not drop the first word of a name that has no rank tag.
    name = re.sub(r"^\[[^\]]+\]\s*", "", name, count=1).strip()
    if not name or len(name) > 100 or not re.fullmatch(r"[0-9]{1,30}", city_id):
        raise ValueError("Confira o nome e o ID da cidade no seu apelido do Discord.")
    if any(not isinstance(r, str) or not re.fullmatch(r"[0-9]{17,20}", r) for r in roles):
        raise PermissionError("Não foi possível confirmar seus cargos no Discord.")
    return {"p_discord_id": uid, "p_id_cidade": city_id, "p_nome": name,
            "p_apelido": nick, "p_cargos_discord": list(dict.fromkeys(roles))}

def synchronize(actor, repo=None):
    fields = member_fields(actor)
    repo = repo or SupabaseRepository()
    try:
        row = repo._request("rpc/hp_rh_sincronizar_funcionario", payload=fields)
    except RepositoryError:
        raise RepositoryError("Não foi possível sincronizar a ficha funcional. Confira seu ID e cargo com o RH ou tente novamente.") from None
    if isinstance(row, list):
        row = row[0] if len(row) == 1 else None
    if not isinstance(row, dict) or row.get("discord_id") != fields["p_discord_id"] or row.get("id_cidade") != fields["p_id_cidade"] or row.get("cargo_codigo") not in ROLE_NAMES:
        raise RepositoryError("O cadastro funcional não pôde ser confirmado.")
    return row

def public_identity(row, actor):
    role = row["cargo_codigo"]
    active = row.get("situacao") in ("ativo", "ausente")
    professional = role != "jovem_aprendiz"
    signatures = set(actor.get("signature_roles", ()))
    courses = (["aeromedico"] if "aero" in signatures else []) + (["socorrista"] if "soc" in signatures else [])
    return {"nome": row["nome"], "id_cidade": row["id_cidade"], "cargo": ROLE_NAMES[role],
            "situacao": row["situacao"], "data_admissao": row.get("data_admissao"),
            "permissoes": {"ausencias": active, "ficha": True,
                           "solicitar_cursos": active and professional,
                           "gestao_rh": active and role in MANAGERS,
                           "instrutor_cursos": courses if active and professional else []}}

def synchronize_login(actor):
    """Best effort; no extra Discord query, no personal data in logs, no login failure."""
    try:
        # Avoid long database waits on the OAuth callback.
        repo = SupabaseRepository(opener=lambda req, timeout: urlopen(req, timeout=min(timeout, 4)))
        synchronize(actor, repo)
    except (ValueError, PermissionError, RepositoryError):
        # A fresh RH request will show a clear error and can retry.
        return False
    except Exception:
        print("RH: sincronizacao inicial indisponivel", flush=True)
        return False
    return True
