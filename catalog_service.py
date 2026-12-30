"""Private catalog and financial settings; never accept a browser-supplied role."""
from decimal import Decimal, InvalidOperation
from supabase_repository import SupabaseRepository, RepositoryError
import re
from rh_surgery_draft import catalog_limit

MAX_PRICE = Decimal("9999999999.99")
MAX_VERSION = 9007199254740991


def price(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError("Preço inválido.")
    try:
        n = Decimal(str(value))
        if not n.is_finite() or not 0 < n <= MAX_PRICE or n != n.quantize(Decimal(".01")):
            raise ValueError("Informe um preço positivo com até duas casas decimais.")
    except (InvalidOperation, TypeError):
        raise ValueError("Preço inválido.") from None
    return n


def json_number(n):
    return int(n) if n == n.to_integral_value() else float(n)


def version(value):
    if type(value) is not int or not 1 <= value <= MAX_VERSION:
        raise ValueError("Versão do catálogo inválida. Atualize o painel.")
    return value


def single(value):
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    if not isinstance(value, dict):
        raise RepositoryError("Configuração do catálogo indisponível.")
    return value


def snapshot(repo, actor):
    from repasse_service import catalog, direction
    access = actor.get("access")
    if access not in ("admin", "pharmacy"):
        raise PermissionError("Catálogo não autorizado.")
    allowed = catalog(access)
    row = single(repo._request("rpc/hp_admin_catalogo_atual", payload={}))
    try:
        ver = version(row["versao"])
        rate = row["percentual_repasse"]
        active = row["administracao_ativa"]
        if type(rate) is not int or not 1 <= rate <= 99 or type(active) is not bool:
            raise ValueError()
        items = row["itens"]
        if not isinstance(items, list):
            raise ValueError()
        result, seen, codes = [], set(), set()
        for item in items:
            if not isinstance(item, dict):
                raise ValueError()
            name = item["nome"]
            if name not in allowed:
                continue
            code = item["codigo"]
            if name in seen or code in codes or not re.fullmatch(r"[a-z0-9_]{1,100}", code):
                raise ValueError()
            category, group = item["categoria"], item["grupo"]
            if not isinstance(category, str) or not category or (group is not None and not isinstance(group, str)):
                raise ValueError()
            seen.add(name); codes.add(code)
            result.append({"codigo":code,"nome":name,"categoria":category,"grupo":group,
                           "preco":format(price(item["preco"]),".2f"),"aviso":allowed[name][1] or ""})
        if seen != set(allowed):
            raise ValueError()
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise RepositoryError("Catálogo de preços inconsistente. Informe a direção.") from None
    return {"versao":ver,"percentual_repasse":rate,"administracao_ativa":active,
            "pode_administrar":bool(direction(actor)),"itens":result}


def admin_action(payload, actor, repo=None):
    from repasse_service import direction, DIRECTION
    roles = direction(actor)
    if not roles:
        raise PermissionError("Operação exclusiva da direção.")
    repo = repo or SupabaseRepository()
    action = payload.get("action")
    if action == "admin_history":
        if set(payload) - {"action","offset"}:
            raise ValueError("Consulta inválida.")
        offset = payload.get("offset",0)
        if type(offset) is not int or not 0 <= offset <= 1000000:
            raise ValueError("Página inválida.")
        rows=repo._request("historico_alteracoes_administrativas",{
            "select":"id,tipo,item_codigo,valor_anterior,valor_novo,responsavel_nome,responsavel_cargo,registrado_em",
            "order":"registrado_em.desc,id.desc","limit":51,"offset":offset})
        if not isinstance(rows,list):
            raise RepositoryError("Histórico administrativo indisponível.")
        return {"rows":rows[:50],"more":len(rows)>50}
    if action != "admin_update" or set(payload) - {"action","version","prices","percentage"}:
        raise ValueError("Operação administrativa inválida.")
    ver=version(payload.get("version"))
    prices=payload.get("prices",{})
    percentage=payload.get("percentage")
    if not isinstance(prices,dict) or len(prices)>catalog_limit():
        raise ValueError("Tabela de preços inválida.")
    converted={}
    for k,v in prices.items():
        if not re.fullmatch(r"[a-z0-9_]{1,100}",k):
            raise ValueError("Item inválido.")
        converted[k]=json_number(price(v))
    if percentage is not None and (type(percentage) is not int or not 1<=percentage<=99):
        raise ValueError("Informe um percentual inteiro entre 1% e 99%.")
    if not converted and percentage is None:
        raise ValueError("Nenhuma alteração informada.")
    uid=str(actor.get("discord_id",""))
    if not re.fullmatch(r"[0-9]{17,20}",uid):
        raise PermissionError("Identidade da direção indisponível.")
    name,role=DIRECTION[roles[0]]
    result=single(repo._request("rpc/hp_admin_alterar_financeiro",payload={
        "p_responsavel":uid,"p_nome":name,"p_cargo":role,"p_versao":ver,
        "p_precos":converted,"p_percentual":percentage}))
    if result.get("status")!="concluido" or type(result.get("alteracoes")) is not int:
        raise RepositoryError("Não foi possível confirmar a alteração.")
    return {"alteracoes":result["alteracoes"]}
