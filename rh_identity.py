"""Server-side identity for the fictional hospital's RH module."""
import json
import os
import re
from urllib.request import urlopen
from supabase_repository import SupabaseRepository, RepositoryError
from rh_specializations import prepared_courses, student_courses, FOUNDING_DIRECTION

ROLE_NAMES = {
    "diretor": "Diretor", "diretora": "Diretora",
    "medico_administrativo": "Médico Administrativo",
    "coordenador_medico": "Coordenador Médico",
    "medico_especialista": "Médico Especialista",
    "psicologo": "Psicólogo", "obstetra": "Obstetra", "pediatra": "Pediatra",
    "cirurgiao": "Cirurgião", "anestesista": "Anestesista",
    "medico_residente": "Médico Residente",
    "instrutor_aeromedico": "Instrutor Aeromédico", "instrutor_socorrista": "Instrutor Socorrista",
    "socorrista": "Socorrista", "gam": "GAM", "aeromedico": "Aeromédico(a)", "enfermeiro": "Enfermeiro(a)",
    "auxiliar_enfermagem": "Auxiliar de Enfermagem", "jovem_aprendiz": "Jovem Aprendiz",
}
MANAGERS = {"diretor", "diretora", "medico_administrativo"}

DIRECTION_IDENTITIES = (
    ("DISCORD_DIRECTOR_ROLE_ID", "RH_DIRETOR_IDENTIDADE"),
    ("DISCORD_DIRECTRESS_ROLE_ID", "RH_DIRETORA_IDENTIDADE"),
)


def direction_identity(uid, roles):
    """A private account binding never grants a role or access by itself."""
    matches = []
    for role_env, identity_env in DIRECTION_IDENTITIES:
        role_id = os.environ.get(role_env, "").strip()
        if not re.fullmatch(r"[0-9]{17,20}", role_id) or role_id not in roles:
            continue
        try:
            config = json.loads(os.environ.get(identity_env, ""))
        except (ValueError, TypeError):
            continue
        if not isinstance(config, dict) or config.get("discord_id") != uid:
            continue
        city_id = config.get("id_cidade")
        name = config.get("nome")
        if (not isinstance(city_id, str) or not re.fullmatch(r"[0-9]{1,30}", city_id)
                or not isinstance(name, str) or not 0 < len(name.strip()) <= 100
                or any(ord(c) < 32 for c in name)):
            raise ValueError("A identificação funcional da direção precisa ser revisada.")
        matches.append((name.strip(), city_id))
    if len(matches) > 1:
        raise ValueError("A identificação funcional da direção está duplicada.")
    return matches[0] if matches else None


def member_fields(actor):
    """Use only server-verified membership and private direction configuration."""
    uid = str(actor.get("discord_id", ""))
    nick = actor.get("_rh_nickname")
    roles = actor.get("_rh_roles")
    if not re.fullmatch(r"[0-9]{17,20}", uid) or not isinstance(roles, list):
        raise PermissionError("Não foi possível confirmar sua identidade funcional no Discord.")
    if any(not isinstance(r, str) or not re.fullmatch(r"[0-9]{17,20}", r) for r in roles):
        raise PermissionError("Não foi possível confirmar seus cargos no Discord.")

    registered = direction_identity(uid, roles)
    if registered is not None:
        name, city_id = registered
        # Keep the real Discord nickname separately from the registered RP identity.
        # A member without a server nickname uses the verified Discord display name.
        if not isinstance(nick, str) or not nick.strip() or len(nick) > 120:
            nick = actor.get("name")
        if not isinstance(nick, str) or not nick.strip() or len(nick) > 120:
            raise ValueError("Não foi possível confirmar o apelido da direção no Discord.")
    else:
        if not isinstance(nick, str) or len(nick) > 120 or "|" not in nick:
            raise ValueError("Seu apelido no Discord precisa terminar com | e o ID da cidade.")
        name, city_id = (v.strip() for v in nick.rsplit("|", 1))
        # Do not drop the first word of a name that has no rank tag.
        name = re.sub(r"^\[[^\]]+\]\s*", "", name, count=1).strip()
        if not name or len(name) > 100 or not re.fullmatch(r"[0-9]{1,30}", city_id):
            raise ValueError("Confira o nome e o ID da cidade no seu apelido do Discord.")

    return {"p_discord_id": uid, "p_id_cidade": city_id, "p_nome": name,
            "p_apelido": nick, "p_cargos_discord": list(dict.fromkeys(roles))}

def synchronize(actor, repo=None):
    fields = member_fields(actor)
    repo = repo or SupabaseRepository()
    try:
        if os.environ.get("VERCEL_ENV")=="preview" or os.environ.get("HP_HOMOLOGACAO")=="1":
            if actor.get("rh_direction") is not True:raise PermissionError("Homologação exclusiva da Direção.")
            row=repo._request("rh_funcionarios",{"discord_id":"eq."+fields["p_discord_id"],"select":"*","limit":1})
        else:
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
    courses = (["aeromedico"] if "aero" in signatures else []) + (["socorrista","gam"] if "soc" in signatures else [])
    direction = active and role in {"diretor","diretora"} and (actor.get("rh_direction") is True or bool(signatures & {"director","directress"}))
    from rh_document_controls import manager, record_scope
    from rh_clinical_protocols import protocol_scope
    import rh_surgery_draft as surgery
    doc_identity = {"cargo": ROLE_NAMES[role], "situacao": row["situacao"]}
    return {"nome": row["nome"], "id_cidade": row["id_cidade"], "cargo": ROLE_NAMES[role],
            "situacao": row["situacao"], "data_admissao": row.get("data_admissao"),
            "permissoes": {"ausencias": active,
                           "segunda_via_certificados": manager(doc_identity),
                           "segunda_via_documentos": manager(doc_identity),
                           "prontuarios_consulta": sorted(record_scope(doc_identity)),
                           "prontuarios_registro": sorted(record_scope(doc_identity, True)),
                           "protocolos_atendimento": sorted(protocol_scope(doc_identity)), "ficha": True,
                           "autorizacao_cirurgica": surgery.ENABLED and surgery.authorization_scope(doc_identity),
                           "historico_cirurgico": surgery.ENABLED and surgery.history_scope(doc_identity),
                           "solicitar_cursos": active and professional,
                           "gestao_rh": active and role in MANAGERS,
                           "acompanhar_cursos": direction,
                           "gerenciar_provas": direction,
                           "reconhecer_habilitacoes": bool(direction and actor.get("discord_id")==FOUNDING_DIRECTION.get(role)),
                           "especializacoes_gestao": prepared_courses(role, direction) if active else [],
                           "especializacoes_aluno": student_courses(role) if active else [],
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


def check_functional_access(actor,repo=None,*,sync_exonerated=False):
    from discord_auth import AuthError
    uid=actor.get("discord_id")
    if not isinstance(uid,str) or not re.fullmatch(r"[0-9]{17,20}",uid):
        raise AuthError("Identidade funcional invalida.",403)
    try:
        rows=(repo or SupabaseRepository())._request("rh_funcionarios",{
            "discord_id":"eq."+uid,"select":"discord_id,situacao","limit":2})
    except RepositoryError:
        raise AuthError("Autenticacao temporariamente indisponivel.",503) from None
    if not isinstance(rows,list) or len(rows)>1 or any(not isinstance(r,dict) or r.get("discord_id")!=uid for r in rows):
        raise AuthError("Cadastro funcional indisponivel.",503)
    if rows and rows[0].get("situacao") not in ("ativo","ausente","suspenso","exonerado"):
        raise AuthError("Cadastro funcional indisponivel.",503)
    if rows and rows[0].get("situacao")=="exonerado":
        # OAuth callback only: update identity and current Discord role so RH
        # can process a readmission. The RPC preserves functional status;
        # the blocked attempt never receives a session, even if sync succeeds.
        if sync_exonerated:
            synchronize_login(actor)
        raise AuthError("Acesso restrito aos cargos autorizados do Hospital do Sul.",403)
    return actor
