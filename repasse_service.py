"""Server-only finance flows for HP-OASIS roleplay."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID
import re
from supabase_repository import SupabaseRepository, RepositoryError

SOURCE=Path(__file__).with_name("script.js")
DIRECTION={"director":("Maske Legion","Diretor"),"directress":("Yasmin Legion","Diretora")}

def identity(actor):
    uid=str(actor.get("discord_id",""))
    if not re.fullmatch(r"[0-9]{1,25}",uid) or actor.get("access") not in ("admin","pharmacy"):
        raise PermissionError("Acesso não autorizado.")
    name=" ".join(str(actor.get("name","")).split())
    # Trim a rank tag only; a nickname without a tag retains its first name.
    name=re.sub(r"^\[[^\]]+\]\s+","",name,count=1).strip()
    if not name or len(name)>120:raise ValueError("Apelido do Discord inválido.")
    return {"p_func":uid,"p_nome":name,"p_cargo":"AdministrativoHP" if actor["access"]=="admin" else "FarmáciaHP"}

def direction(actor):
    return [role for role in DIRECTION if actor.get("access")=="admin" and role in actor.get("signature_roles",[])]

def uuid(value):
    try:return str(UUID(str(value)))
    except (ValueError,TypeError,AttributeError):raise ValueError("Operação inválida.") from None

def amount(value):
    try:
        n=Decimal(str(value))
        if not n.is_finite() or n<=0 or n>Decimal("999999999999.99") or n!=n.quantize(Decimal(".01")):raise ValueError
        return n
    except (InvalidOperation,ValueError,TypeError):raise ValueError("Valor inválido.") from None

def catalog(access,source=None):
    src=(source if source is not None else SOURCE.read_text(encoding="utf-8")).split("const quantities",1)[0]
    if access=="pharmacy":
        for tag in ("HP_ADMIN_ITEMS","HP_ADMIN"):
            src=re.sub(r"/\* "+tag+r"_BEGIN \*/.*?/\* "+tag+r"_END \*/","",src,flags=re.S)
    # Only the literal price pairs in the existing catalog declaration.
    rows=re.findall(r'\["([^"\n]+)",\s*(\d+)(?:,\s*"([^"\n]+)")?\]',src)
    if not rows or len(rows)!=len({r[0] for r in rows}):raise RepositoryError("Catálogo de vendas indisponível.")
    return {name:(int(price),tag) for name,price,tag in rows}

def sale_items(items,actor):
    if not isinstance(items,list) or not 1<=len(items)<=100:raise ValueError("Selecione os itens da venda.")
    allowed=catalog(actor["access"]); seen=set(); clean=[]
    for row in items:
        if not isinstance(row,dict) or set(row)!={"name","quantity"}:raise ValueError("Item inválido.")
        name=row["name"]; q=row["quantity"]
        if not isinstance(name,str) or name not in allowed or name in seen:raise ValueError("Item indisponível ou duplicado.")
        if type(q) is not int or not 1<=q<=100000:raise ValueError("Quantidade inválida.")
        price,tag=allowed[name]
        # Preserve the current catalog; the explicit prohibition applies to sale registration.
        if tag=="NÃO VENDER":raise ValueError("Este item está marcado como NÃO VENDER.")
        seen.add(name); clean.append({"nome":name,"quantidade":q,"preco_unitario":price,"subtotal":price*q})
    clean.sort(key=lambda r:r["nome"])
    return clean,amount(sum(r["subtotal"] for r in clean))

def rpc(repo,name,payload=None):
    result=repo._request("rpc/hp_repasse_"+name,payload=payload or {})
    if name in ("venda","deposito","decidir") and isinstance(result,list):
        if len(result)!=1:raise RepositoryError("Não foi possível confirmar a operação.")
        result=result[0]
    return result
def fields(payload,allowed):
    if set(payload)-set(allowed.split()):raise ValueError("Dados não autorizados.")
def page(payload):
    n=payload.get("offset",0)
    if type(n) is not int or not 0<=n<=10000000:raise ValueError("Página inválida.")
    return n

def finance_action(payload,actor,repo=None):
    who=identity(actor); roles=direction(actor); repo=repo or SupabaseRepository()
    action=payload.get("action")
    if action=="summary":
        fields(payload,"action")
        return {"nome":who["p_nome"],"cargo":who["p_cargo"],"direcao":roles,"resumo":rpc(repo,"resumo",{"p_func":who["p_func"]})}
    if action=="sale":
        fields(payload,"action items operation")
        items,total=sale_items(payload.get("items"),actor)
        return {"venda":rpc(repo,"venda",{**who,"p_itens":items,"p_valor":str(total),"p_chave":uuid(payload.get("operation"))})}
    if action=="deposit":
        fields(payload,"action amount operation declared")
        if payload.get("declared") is not True:raise ValueError("Confirme que realizou o depósito.")
        return {"deposito":rpc(repo,"deposito",{**who,"p_esperado":str(amount(payload.get("amount"))),"p_chave":uuid(payload.get("operation"))})}
    if action in ("sales","deposits","direction"):
        fields(payload,"action offset status" if action=="direction" else "action offset")
        if action=="direction" and not roles:raise PermissionError("Operação exclusiva da direção.")
        table="vendas_repasse" if action=="sales" else "depositos_repasse"
        order="registrado_em" if action=="sales" else "solicitado_em"
        params={"select":"*","order":order+".desc,id.desc","limit":51,"offset":page(payload)}
        if action!="direction":params["funcionario_discord_id"]="eq."+who["p_func"]
        else:
            status=payload.get("status","pendente")
            if status not in ("pendente","confirmado","recusado","todos"):raise ValueError("Filtro inválido.")
            if status!="todos":params["status"]="eq."+status
        rows=repo._request(table,params)
        result={"rows":rows[:50],"more":len(rows)>50}
        if action=="direction":result["totals"]=rpc(repo,"pendentes")
        return result
    if action in ("receipt","discord"):
        fields(payload,"action id confirmed" if action=="receipt" else "action id")
        query={"id":"eq."+uuid(payload.get("id")),"select":"*","limit":1}
        if not roles:query["funcionario_discord_id"]="eq."+who["p_func"]
        rows=repo._request("depositos_repasse",query)
        if not rows:raise PermissionError("Comprovante não encontrado.")
        if action=="discord":
            from repasse_discord import deliver
            return deliver(repo,rows[0])
        from repasse_pdf import render_receipt
        confirmed=payload.get("confirmed",False)
        if type(confirmed) is not bool:raise ValueError("Comprovante inválido.")
        return render_receipt(rows[0],confirmed)
    if action=="decide":
        fields(payload,"action id role status reason")
        role=payload.get("role")
        if role not in roles:raise PermissionError("Operação exclusiva da direção.")
        status=payload.get("status"); reason=payload.get("reason","")
        if status not in ("confirmado","recusado") or not isinstance(reason,str) or len(reason)>250 or (status=="recusado" and not reason.strip()):raise ValueError("Informe uma decisão e um motivo válidos.")
        name,cargo=DIRECTION[role]
        return {"deposito":rpc(repo,"decidir",{"p_id":uuid(payload.get("id")),"p_direcao":who["p_func"],"p_nome":name,"p_cargo":cargo,"p_status":status,"p_motivo":reason.strip() if status=="recusado" else ""})}
    raise ValueError("Operação financeira inválida.")
