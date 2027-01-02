"""Consultas estritamente limitadas à base oficial; sem IA externa."""
import re
import unicodedata

CATEGORIES = (
    "Navegação e funcionamento", "RH, hierarquia e progressão",
    "Cursos e especializações", "Certificados e segundas vias",
    "Atendimentos, consultas e documentos", "Vendas e repasses",
    "Permissões e regras institucionais",
)
FALLBACK = "Não encontrei uma resposta oficial cadastrada para essa pergunta. Consulte a Direção."
STOP = set("a o as os um uma de da do das dos em no na nos nas e ou para por com eu meu minha me qual quais como quando onde que quem quanto posso pode quero gostaria saber preciso sobre existe existem esta este isso isso".split())


def normalize(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in value if not unicodedata.combining(c))).split())


def tokens(value):
    return set(normalize(value).split()) - STOP


def find_answer(question, rows):
    q = normalize(question)
    words = tokens(question)
    if not words:
        return None
    # Exact question/alias first; no fuzzy guess on similar or ambiguous entries.
    candidates = []
    for row in rows:
        if row.get("ativo") is not True:
            continue
        phrases = [row["pergunta"], *row["palavras_chave"]]
        score = 0
        for phrase in phrases:
            p = normalize(phrase)
            pt = tokens(phrase)
            if q == p:
                score = max(score, 1000)
            elif len(words) >= 2 and words == pt:
                score = max(score, 100 + len(pt))
        if score:
            candidates.append((score, row))
    candidates.sort(key=lambda x: x[0], reverse=True)
    if not candidates or (len(candidates) > 1 and candidates[0][0] == candidates[1][0]):
        return None
    return candidates[0][1]


def field(value, limit, label):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValueError(label + " inválida.")
    return value.strip()


def action(payload, actor, repo=None):
    if actor.get("access") != "admin" or not set(actor.get("signature_roles", ())) & {"director", "directress"}:
        raise PermissionError("Assistente exclusivo de Diretor e Diretora nesta fase.")
    responsible = actor.get("discord_id")
    if not isinstance(responsible, str) or not re.fullmatch(r"[1-9][0-9]{16,19}", responsible):
        raise PermissionError("Identificação funcional inválida.")
    if repo is None:
        from supabase_repository import SupabaseRepository
        repo = SupabaseRepository()
    op = payload.get("action")
    if op in ("assistant_list", "assistant_ask"):
        question = field(payload.get("pergunta"), 300, "Pergunta") if op == "assistant_ask" else None
        data = repo._request("rpc/hp_assistente_listar_v1", payload={"p_responsavel": responsible})
        if not isinstance(data, list):
            raise ValueError("Base de conhecimento indisponível.")
        if op == "assistant_list":
            return {"ok": True, "artigos": data, "categorias": list(CATEGORIES)}
        row = find_answer(question, data)
        return {"ok": True, "encontrada": row is not None,
                "resposta": row["resposta"] if row else FALLBACK,
                "categoria": row["categoria"] if row else None,
                "pergunta_oficial": row["pergunta"] if row else None}
    if op == "assistant_save":
        ident, version = payload.get("id"), payload.get("versao")
        if ident is not None and (type(ident) is not int or ident < 1 or type(version) is not int or version < 1):
            raise ValueError("Registro inválido.")
        if ident is None and version is not None:
            raise ValueError("Registro inválido.")
        category = payload.get("categoria")
        if category not in CATEGORIES:
            raise ValueError("Categoria inválida.")
        aliases = payload.get("palavras_chave")
        if not isinstance(aliases, list) or len(aliases) > 12:
            raise ValueError("Palavras-chave inválidas.")
        aliases = [field(v, 120, "Palavra-chave") for v in aliases]
        active, scope = payload.get("ativo"), payload.get("acesso")
        if type(active) is not bool or scope not in ("direcao", "funcionarios"):
            raise ValueError("Controle de acesso inválido.")
        data = repo._request("rpc/hp_assistente_salvar_v1", payload={
            "p_responsavel": responsible, "p_id": ident, "p_versao": version,
            "p_categoria": category, "p_pergunta": field(payload.get("pergunta"), 300, "Pergunta"),
            "p_resposta": field(payload.get("resposta"), 3000, "Resposta"),
            "p_palavras_chave": aliases, "p_ativo": active, "p_acesso": scope,
        })
        if not isinstance(data, dict) or not data.get("id"):
            raise ValueError("Não foi possível confirmar o registro.")
        return {"ok": True, "artigo": data}
    raise ValueError("Operação do assistente inválida.")
