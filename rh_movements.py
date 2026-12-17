"""RH functional movements. Discord membership changes remain a manual RH task."""
from datetime import date,datetime
from zoneinfo import ZoneInfo
from uuid import UUID
import re,time
from discord_auth import seal,unseal
from discord_documents import _plain_text
from rh_identity import synchronize,public_identity,ROLE_NAMES
from supabase_repository import SupabaseRepository,RepositoryError
from rh_movement_delivery import deliver

TZ=ZoneInfo("America/Sao_Paulo")
TYPES={"admissao":("👤 ADMISSÃO",0x36A269),"promocao":("⬆️ PROMOÇÃO",0x36A269),
    "rebaixamento":("⬇️ REBAIXAMENTO",0xE58A3B),"advertencia":("⚠️ ADVERTÊNCIA",0xEAB54B),
    "exoneracao":("❌ EXONERAÇÃO",0xD14B4B)}
DIRECTION={"diretor","diretora"}
DESTINATIONS=[{"codigo":k,"nome":v} for k,v in ROLE_NAMES.items() if k not in DIRECTION and k!="jovem_aprendiz"]
SELECT="id,funcionario_discord_id,funcionario_nome,funcionario_id_cidade,funcionario_cargo,tipo,cargo_anterior,cargo_destino,data_admissao,observacao,responsavel_nome,responsavel_cargo,situacao_discord,conferido_em,discord_mensagem_id,discord_publicado_em,discord_entrega_incerta,registrado_em"
PERSON="discord_id,id_cidade,nome,cargo_codigo,situacao,data_admissao"
PAGE=20

def uuid(value):
    try:return str(UUID(str(value)))
    except (ValueError,TypeError,AttributeError):raise ValueError("Identificador inválido.") from None

def target(repo,params):
    rows=repo._request("rh_funcionarios",{**params,"select":PERSON,"limit":2})
    if not isinstance(rows,list) or len(rows)!=1:raise ValueError("Funcionário não localizado. Verifique o ID da cidade.")
    row=rows[0]
    if any(str(row.get(k))!=str(v)[3:] for k,v in params.items() if k in ("id_cidade","discord_id")):
        raise RepositoryError("Cadastro funcional inconsistente.")
    if row.get("cargo_codigo") not in ROLE_NAMES or not re.fullmatch(r"[0-9]{17,20}",str(row.get("discord_id",""))):
        raise RepositoryError("Cadastro funcional inconsistente.")
    return row

def allowed_target(person,actor,role):
    if person["discord_id"]==actor["discord_id"]:raise PermissionError("Não é permitido movimentar a própria ficha.")
    if person["cargo_codigo"] in DIRECTION and role not in DIRECTION:raise PermissionError("Procedimento restrito à direção.")

def movement_public(r,actor,role):
    return {k:r.get(k) for k in ("id","funcionario_nome","funcionario_id_cidade","funcionario_cargo","tipo","data_admissao","observacao","responsavel_nome","responsavel_cargo","situacao_discord","conferido_em","registrado_em")} | {
        "cargo_anterior":ROLE_NAMES.get(r.get("cargo_anterior"),r.get("cargo_anterior")),
        "cargo_destino":ROLE_NAMES.get(r.get("cargo_destino"),r.get("cargo_destino")),
        "discord_publicado":bool(r.get("discord_publicado_em")),
        "discord_entrega_incerta":bool(r.get("discord_entrega_incerta")),
        "pode_conferir":r.get("situacao_discord")=="pendente" and r.get("funcionario_discord_id")!=actor["discord_id"] and (r.get("cargo_anterior") not in DIRECTION or role in DIRECTION)
    }

def movement_embed(r):
    title,color=TYPES[r["tipo"]]
    fields=[]
    def field(label,value,inline=False):
        if value is not None and str(value).strip():fields.append({"name":label,"value":_plain_text(value),"inline":inline})
    field("👤 Funcionário",r["funcionario_nome"],True);field("🪪 ID",r["funcionario_id_cidade"],True)
    field("🏥 Cargo",r["funcionario_cargo"])
    if r.get("cargo_destino"):field("Cargo de destino",ROLE_NAMES.get(r["cargo_destino"],r["cargo_destino"]))
    if r.get("data_admissao"):field("📅 Data de admissão",date.fromisoformat(r["data_admissao"]).strftime("%d/%m/%Y"))
    field("📝 Observação",r.get("observacao"))
    field("👤 Responsável",r["responsavel_nome"]+" · "+r["responsavel_cargo"])
    field("Situação no Discord",{"pendente":"PENDENTE DE CONFERÊNCIA MANUAL","conferido":"CONFERIDO","nao_aplicavel":"NÃO SE APLICA"}[r["situacao_discord"]])
    return {"embeds":[{"title":title,"color":color,"fields":fields,"footer":{"text":"Hospital do Sul • SIS-HUSUL"}}],"allowed_mentions":{"parse":[]}}

def movement_action(config,payload,actor,repo=None):
    fields={"movement_context":{"action","id_cidade","offset"},"movement_register":{"action","ticket","tipo","cargo_destino","data_admissao","observacao","chave"},
        "movement_confirm":{"action","id"},"movement_publish":{"action","id"}}
    action=payload.get("action")
    if not isinstance(action,str) or action not in fields or set(payload)-fields[action]:raise ValueError("Operação de RH inválida.")
    repo=repo or SupabaseRepository()
    manager=synchronize(actor,repo);identity=public_identity(manager,actor);role=manager["cargo_codigo"]
    if not identity["permissoes"]["gestao_rh"]:raise PermissionError("Operação exclusiva do RH e da direção.")
    uid=actor["discord_id"]
    if action=="movement_context":
        city=payload.get("id_cidade");offset=payload.get("offset",0)
        if not isinstance(city,str) or not re.fullmatch(r"[0-9]{1,30}",city):raise ValueError("Informe o ID da cidade.")
        if type(offset) is not int or not 0<=offset<=1000000:raise ValueError("Página inválida.")
        person=target(repo,{"id_cidade":"eq."+city});allowed_target(person,actor,role)
        rows=repo._request("rh_movimentacoes",{"funcionario_discord_id":"eq."+person["discord_id"],"select":SELECT,
            "order":"registrado_em.desc,id.desc","offset":offset,"limit":PAGE+1})
        if not isinstance(rows,list) or any(r.get("funcionario_discord_id")!=person["discord_id"] for r in rows):raise RepositoryError("Histórico de movimentações inconsistente.")
        state=person["situacao"];code=person["cargo_codigo"]
        types=[]
        if state!="suspenso" and (not person.get("data_admissao") and state!="exonerado" or state=="exonerado" and code in ("auxiliar_enfermagem","jovem_aprendiz")):types.append("admissao")
        if state in ("ativo","ausente") and code not in DIRECTION|{"jovem_aprendiz"}:types.extend(("promocao","rebaixamento"))
        if state!="exonerado":types.extend(("advertencia","exoneracao"))
        ticket=seal(config,{"purpose":"rh_movement_target","expires":min(actor["expires"],int(time.time())+600),
            "solicitante":uid,"target":person["discord_id"],"id_cidade":city,"cargo_codigo":code,"situacao":state,"data_admissao":person.get("data_admissao")})
        return {"funcionario":{"nome":person["nome"],"id_cidade":city,"cargo":ROLE_NAMES[code],"cargo_codigo":code,"situacao":state},
            "tipos":types,"destinos":[c for c in DESTINATIONS if c["codigo"]!=code],"ticket":ticket,"hoje":datetime.now(TZ).date().isoformat(),
            "rows":[movement_public(r,actor,role) for r in rows[:PAGE]],"next_offset":offset+PAGE if len(rows)>PAGE else None}
    if action=="movement_register":
        ticket=payload.get("ticket")
        if not isinstance(ticket,str) or len(ticket)>4096:raise ValueError("Seleção do funcionário inválida.")
        claim=unseal(config,ticket,"rh_movement_target")
        if claim.get("solicitante")!=uid:raise PermissionError("Seleção não autorizada.")
        person=target(repo,{"discord_id":"eq."+claim["target"]});allowed_target(person,actor,role)
        if any(person.get(k)!=claim.get(k) for k in ("id_cidade","cargo_codigo","situacao","data_admissao")):
            raise ValueError("O cadastro foi atualizado. Abra novamente a ficha funcional.")
        kind=payload.get("tipo");dest=payload.get("cargo_destino");admission=payload.get("data_admissao")
        note=payload.get("observacao")
        if not isinstance(kind,str) or kind not in TYPES:raise ValueError("Movimentação inválida.")
        if note is not None and not isinstance(note,str):raise ValueError("Observação inválida.")
        note=(note or "").strip()
        if len(note)>500 or (kind!="admissao" and not note):raise ValueError("Informe uma observação de até 500 caracteres.")
        if kind in ("promocao","rebaixamento"):
            if not isinstance(dest,str) or dest not in {c["codigo"] for c in DESTINATIONS} or dest==person["cargo_codigo"]:raise ValueError("Cargo de destino inválido.")
        elif dest is not None:raise ValueError("Cargo de destino não permitido.")
        if kind=="admissao":
            if not isinstance(admission,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",admission) or date.fromisoformat(admission)>datetime.now(TZ).date():
                raise ValueError("Data de admissão inválida.")
        elif admission is not None:raise ValueError("Data de admissão não permitida.")
        row=repo._request("rpc/hp_rh_registrar_movimentacao",payload={
            "p_responsavel":uid,"p_funcionario":person["discord_id"],"p_id_cidade":person["id_cidade"],
            "p_tipo":kind,"p_cargo_destino":dest,"p_data_admissao":admission,"p_observacao":note or None,"p_chave":uuid(payload.get("chave"))})
        expected=person["discord_id"]
    else:
        mid=uuid(payload.get("id"))
        rows=repo._request("rh_movimentacoes",{"id":"eq."+mid,"select":SELECT,"limit":1})
        if not isinstance(rows,list) or len(rows)!=1:raise ValueError("Movimentação não localizada.")
        old=rows[0]
        if old["funcionario_discord_id"]==uid or (old["cargo_anterior"] in DIRECTION and role not in DIRECTION):raise PermissionError("Conferência não autorizada.")
        row=old if action=="movement_publish" else repo._request("rpc/hp_rh_conferir_movimentacao",payload={"p_movimentacao_id":mid,"p_responsavel":uid})
        expected=old["funcionario_discord_id"]
    if isinstance(row,list):row=row[0] if len(row)==1 else None
    if not isinstance(row,dict) or row.get("funcionario_discord_id")!=expected:raise RepositoryError("Não foi possível confirmar a movimentação.")
    message="Movimentação registrada."
    if row.get("situacao_discord")=="pendente":message+=" Realize a alteração no Discord e confirme manualmente."
    elif action=="movement_confirm":message="Conferência manual registrada."
    elif action=="movement_publish":message=""
    row,delivery=deliver(repo,row,movement_embed)
    return {"ok":True,"row":movement_public(row,actor,role),"message":(message+" "+delivery).strip()}
