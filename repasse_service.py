"""Server-only finance flows for HP-OASIS roleplay."""
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from uuid import UUID
import re
import rh_surgery_draft as surgery
from supabase_repository import SupabaseRepository, RepositoryError
from catalog_service import snapshot, admin_action, price as catalog_price, json_number, version as catalog_version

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
    src=surgery.filter_catalog_source(src)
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
        if name in surgery.PROCEDURE_NAMES or name==surgery.PROTOCOL_TITLE:
            raise ValueError("Cobrança de serviços cirúrgicos ainda indisponível.")
        if type(q) is not int or not 1<=q<=100000:raise ValueError("Quantidade inválida.")
        price,tag=allowed[name]
        # Preserve the current catalog; the explicit prohibition applies to sale registration.
        if tag=="NÃO VENDER":raise ValueError("Este item está marcado como NÃO VENDER.")
        seen.add(name); clean.append({"nome":name,"quantidade":q,"preco_unitario":price,"subtotal":price*q})
    clean.sort(key=lambda r:r["nome"])
    return clean,amount(sum(r["subtotal"] for r in clean))

def configured_sale_items(items,actor,*,surgical=False):
    if not isinstance(items,list) or not 1<=len(items)<=100:
        raise ValueError("Selecione os itens da venda.")
    allowed=catalog(actor["access"]);seen=set();clean=[];total=Decimal(0)
    for row in items:
        if not isinstance(row,dict) or set(row)!={"name","quantity","price"}:
            raise ValueError("Item inválido.")
        name,q=row["name"],row["quantity"]
        if not isinstance(name,str) or name not in allowed or name in seen:
            raise ValueError("Item indisponível ou duplicado.")
        if name in surgery.PROCEDURE_NAMES:
            if not surgery.ENABLED or not surgical:raise ValueError("Confirme a autorização cirúrgica antes de registrar.")
            if q!=1:raise ValueError("Registre um procedimento cirúrgico por vez.")
        if name==surgery.PROTOCOL_TITLE and not surgery.ENABLED:raise ValueError("Serviço ainda indisponível.")
        if type(q) is not int or not 1<=q<=100000:
            raise ValueError("Quantidade inválida.")
        if allowed[name][1]=="NÃO VENDER":
            raise ValueError("Este item está marcado como NÃO VENDER.")
        price=catalog_price(row["price"]);subtotal=amount(price*q)
        seen.add(name);total+=subtotal
        clean.append({"nome":name,"quantidade":q,"preco_unitario":json_number(price),"subtotal":json_number(subtotal)})
    clean.sort(key=lambda r:r["nome"])
    return clean,amount(total)


def rpc(repo,name,payload=None):
    result=repo._request("rpc/hp_repasse_"+name,payload=payload or {})
    if name in ("venda","venda_configurada","venda_cirurgia_v1","venda_segundas_vias_v1","deposito","decidir","reapresentar") and isinstance(result,list):
        if len(result)!=1:raise RepositoryError("Não foi possível confirmar a operação.")
        result=result[0]
    return result
def fields(payload,allowed):
    if set(payload)-set(allowed.split()):raise ValueError("Dados não autorizados.")
def page(payload):
    n=payload.get("offset",0)
    if type(n) is not int or not 0<=n<=10000000:raise ValueError("Página inválida.")
    return n

def calendar_date(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):
        raise ValueError("Data inválida.")
    try:return date.fromisoformat(value)
    except ValueError:raise ValueError("Data inválida.") from None

def calendar_month(value, current):
    d=calendar_date(value)
    if d.day!=1 or d>current:raise ValueError("Mês inválido.")
    return d.isoformat()

def attach_origin(repo,row):
    if not row.get("deposito_origem_id"):return row
    rows=repo._request("depositos_repasse",{"id":"eq."+uuid(row["deposito_origem_id"]),"funcionario_discord_id":"eq."+row["funcionario_discord_id"],"select":"numero_comprovante","limit":1})
    if not rows:raise RepositoryError("Comprovante de origem não encontrado.")
    return {**row,"numero_comprovante_origem":rows[0]["numero_comprovante"]}

def finance_action(payload,actor,repo=None):
    who=identity(actor); roles=direction(actor); repo=repo or SupabaseRepository()
    action=payload.get("action")
    if action=="second_copy_pending":
        fields(payload,"action")
        if actor.get("access")!="admin":raise PermissionError("Consulta de segundas vias não autorizada.")
        rows=repo._request("rpc/hp_segunda_via_financeiro_pendentes_v1",payload={"p_func":who["p_func"]})
        if not isinstance(rows,list):raise RepositoryError("Pendências indisponíveis.")
        return {"rows":rows}
    if action=="catalog":
        fields(payload,"action")
        return snapshot(repo,actor)
    if action in ("admin_update","admin_history"):
        return admin_action(payload,actor,repo)
    today=datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    current=today.replace(day=1)
    if action=="summary":
        fields(payload,"action")
        return {"nome":who["p_nome"],"cargo":who["p_cargo"],"direcao":roles,"hoje":today.isoformat(),"mes_atual":current.isoformat(),"resumo":rpc(repo,"resumo_atual",{"p_func":who["p_func"]})}
    if action=="months":
        fields(payload,"action")
        return {"months":rpc(repo,"meses",{"p_func":who["p_func"]})}
    if action=="month":
        fields(payload,"action month")
        month=calendar_month(payload.get("month"),current)
        if month==current.isoformat():raise ValueError("O mês vigente ainda não foi encerrado.")
        result=rpc(repo,"mes",{"p_func":who["p_func"],"p_mes":month})
        if not result:raise ValueError("Fechamento não encontrado.")
        return {"month":result}
    if action=="days":
        fields(payload,"action start end")
        start,end=calendar_date(payload.get("start")),calendar_date(payload.get("end"))
        if not current<=start<=end<=today:raise ValueError("Selecione um período do mês vigente.")
        return rpc(repo,"dias",{"p_func":who["p_func"],"p_inicio":start.isoformat(),"p_fim":end.isoformat()})
    if action=="day":
        fields(payload,"action day offset")
        day=calendar_date(payload.get("day"))
        if not current<=day<=today:raise ValueError("Selecione uma data do mês vigente.")
        return rpc(repo,"vendas_dia",{"p_func":who["p_func"],"p_dia":day.isoformat(),"p_offset":page(payload)})
    if action=="ranking":
        fields(payload,"action month")
        if not roles:raise PermissionError("Operação exclusiva da direção.")
        return rpc(repo,"ranking",{"p_mes":calendar_month(payload.get("month"),current)})
    if action=="sale":
        if "version" in payload:
            fields(payload,"action items operation version cirurgia second_copy_ids")
            refs=payload.get("second_copy_ids",[])
            if not isinstance(refs,list) or len(refs)>1000:raise ValueError("Vínculos de segunda via inválidos.")
            refs=[uuid(x) for x in refs]
            if len(set(refs))!=len(refs):raise ValueError("Segunda via repetida.")
            ver=catalog_version(payload.get("version"))
            surgery_data=payload.get("cirurgia")
            items,total=configured_sale_items(payload.get("items"),actor,surgical=surgery_data is not None)
            names={i["nome"]:i for i in items}
            selected=[code for code,name in surgery.SERVICES.items() if name in names]
            args={**who,"p_itens":items,"p_valor":str(total),"p_chave":uuid(payload.get("operation")),"p_versao":ver}
            if selected:
                surgery.require_release()
                from rh_document_controls import city_id
                if len(selected)!=1 or not isinstance(surgery_data,dict) or set(surgery_data)!={"id_paciente","procedimento","realizado"} or surgery_data.get("realizado") is not True or surgery_data.get("procedimento")!=selected[0] or surgery.PROTOCOL_TITLE in names:
                    raise ValueError("Confirme a realização de um único procedimento cirúrgico autorizado.")
                patient=city_id(surgery_data["id_paciente"]).lstrip("0")
                if not patient:raise ValueError("Informe um ID válido.")
                return {"venda":rpc(repo,"venda_segundas_vias_v1" if refs else "venda_cirurgia_v1",{**args,"p_paciente":patient,"p_procedimento":selected[0],**({"p_documentos":refs} if refs else {})})}
            if surgery_data is not None:raise ValueError("Dados cirúrgicos sem procedimento selecionado.")
            if surgery.PROTOCOL_TITLE in names and (names[surgery.PROTOCOL_TITLE]["quantidade"]!=1 or names.get("Consulta ( Psicólogo )",{}).get("quantidade")!=1):
                raise ValueError("Selecione uma consulta psicológica para o laudo pré-cirúrgico.")
            return {"venda":rpc(repo,"venda_segundas_vias_v1" if refs else "venda_configurada",{**args,**({"p_documentos":refs} if refs else {})})}
        # Previous app clients can register only while the SQL compatibility guard allows it.
        fields(payload,"action items operation")
        items,total=sale_items(payload.get("items"),actor)
        return {"venda":rpc(repo,"venda",{**who,"p_itens":items,"p_valor":str(total),"p_chave":uuid(payload.get("operation"))})}
    if action=="deposit":
        fields(payload,"action amount operation declared")
        if payload.get("declared") is not True:raise ValueError("Confirme que realizou o depósito.")
        return {"deposito":rpc(repo,"deposito",{**who,"p_esperado":str(amount(payload.get("amount"))),"p_chave":uuid(payload.get("operation"))})}
    if action=="represent":
        fields(payload,"action id operation declared")
        if payload.get("declared") is not True:raise ValueError("Confirme que o depósito original já foi realizado no banco.")
        original=uuid(payload.get("id")); operation=uuid(payload.get("operation"))
        try:
            result=rpc(repo,"reapresentar",{**who,"p_origem":original,"p_chave":operation})
        except RepositoryError:
            raise RepositoryError("Não foi possível reapresentar. O saldo original pode já estar vinculado a outro depósito. Confira o histórico ou tente novamente.") from None
        return {"deposito":result}
    if action in ("deposits","direction"):
        fields(payload,"action offset status" if action=="direction" else "action offset")
        if action=="direction" and not roles:raise PermissionError("Operação exclusiva da direção.")
        table="depositos_repasse"
        order="solicitado_em"
        params={"select":"*","order":order+".desc,id.desc","limit":51,"offset":page(payload)}
        if action!="direction":params["funcionario_discord_id"]="eq."+who["p_func"]
        else:
            status=payload.get("status","pendente")
            if status not in ("pendente","confirmado","recusado","devolvido","todos"):raise ValueError("Filtro inválido.")
            if status!="todos":params["status"]="eq."+status
        rows=repo._request(table,params)
        result={"rows":rows[:50],"more":len(rows)>50}
        visible=result["rows"]
        returned=[uuid(r["id"]) for r in visible if r.get("status")=="devolvido"]
        if returned and action=="deposits":
            children=repo._request("depositos_repasse",{"deposito_origem_id":"in.("+",".join(returned)+")","funcionario_discord_id":"eq."+who["p_func"],"select":"deposito_origem_id"})
            represented={r["deposito_origem_id"] for r in children}
            for r in visible:
                if r.get("status")=="devolvido":r["reapresentado"]=r["id"] in represented
        origins=sorted({uuid(r["deposito_origem_id"]) for r in visible if r.get("deposito_origem_id")})
        if origins:
            refs=repo._request("depositos_repasse",{"id":"in.("+",".join(origins)+")","select":"id,funcionario_discord_id,numero_comprovante"})
            lookup={(r["id"],r["funcionario_discord_id"]):r["numero_comprovante"] for r in refs}
            for r in visible:
                if r.get("deposito_origem_id"):
                    r["numero_comprovante_origem"]=lookup.get((r["deposito_origem_id"],r["funcionario_discord_id"]))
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
        return render_receipt(attach_origin(repo,rows[0]),confirmed)
    if action=="decide":
        fields(payload,"action id role status reason")
        role=payload.get("role")
        if role not in roles:raise PermissionError("Operação exclusiva da direção.")
        status=payload.get("status"); reason=payload.get("reason","")
        if status not in ("confirmado","recusado") or not isinstance(reason,str) or len(reason)>250 or (status=="recusado" and not reason.strip()):raise ValueError("Informe uma decisão e um motivo válidos.")
        name,cargo=DIRECTION[role]
        return {"deposito":rpc(repo,"decidir",{"p_id":uuid(payload.get("id")),"p_direcao":who["p_func"],"p_nome":name,"p_cargo":cargo,"p_status":status,"p_motivo":reason.strip() if status=="recusado" else ""})}
    raise ValueError("Operação financeira inválida.")
