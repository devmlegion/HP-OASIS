"""RH functional movements. Discord membership changes remain a manual RH task."""
from datetime import date,datetime
from zoneinfo import ZoneInfo
from uuid import UUID
import re,time
from discord_auth import seal,unseal
from discord_documents import _plain_text,DeliveryError
from rh_identity import synchronize,public_identity,ROLE_NAMES
from supabase_repository import SupabaseRepository,RepositoryError
from rh_movement_delivery import deliver

TZ=ZoneInfo("America/Sao_Paulo")
TYPES={"admissao":("👤 Admissão",0x36A269),"promocao":("⬆️ Promoção",0x36A269),
    "alteracao_funcao":("🔄 Alteração de função",0x3983C9),"rebaixamento":("⬇️ Rebaixamento",0xE58A3B),"advertencia":("⚠️ Advertência",0xEAB54B),
    "exoneracao":("❌ Exoneração",0xD14B4B)}
DIRECTION={"diretor","diretora"}
CARGO_MOVES=("promocao","alteracao_funcao","rebaixamento")
EFFECTIVE="rh_movimentacoes_efetivas"
SELECT="id,funcionario_discord_id,funcionario_nome,funcionario_id_cidade,funcionario_cargo,tipo,cargo_anterior,cargo_destino,data_admissao,observacao,responsavel_nome,responsavel_cargo,situacao_discord,conferido_em,discord_mensagem_id,discord_publicado_em,discord_entrega_incerta,registrado_em,retificada,conferido_por_discord_id"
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

def movement_destinations(repo,person):
    result={k:[] for k in CARGO_MOVES}
    code=person["cargo_codigo"]
    if person["situacao"] not in ("ativo","ausente") or code in DIRECTION|{"jovem_aprendiz"}:return result
    rows=repo._request("rh_cargos",{"select":"codigo,nome,nivel_progressao,tipo,discord_role_id,cargo_principal","order":"prioridade.asc"})
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):raise RepositoryError("Hierarquia funcional indisponível.")
    current=[r for r in rows if r.get("codigo")==code]
    if len(current)!=1 or type(current[0].get("nivel_progressao")) is not int:raise RepositoryError("Nível funcional não configurado.")
    level=current[0]["nivel_progressao"]
    mains={r["nivel_progressao"]:r for r in rows if r.get("cargo_principal") is True and type(r.get("nivel_progressao")) is int and r.get("codigo") in ROLE_NAMES}
    for r in rows:
        dest=r.get("codigo");n=r.get("nivel_progressao")
        if dest not in ROLE_NAMES or dest in DIRECTION|{"jovem_aprendiz",code} or r.get("tipo")!="carreira" or not re.fullmatch(r"[0-9]{17,20}",str(r.get("discord_role_id") or "")) or type(n) is not int:continue
        entry={"codigo":dest,"nome":ROLE_NAMES[dest]}
        if n==level+1 and r.get("cargo_principal") is True:
            main=mains.get(n)
            if not main:raise RepositoryError("Cargo principal do próximo nível não configurado.")
            result["promocao"].append({**entry,"nivel":n,"principal_codigo":main["codigo"],"principal_nome":ROLE_NAMES[main["codigo"]]})
        elif n==level:result["alteracao_funcao"].append(entry)
        elif n<level and r.get("cargo_principal") is True:result["rebaixamento"].append(entry)
    return result

def pending_movement(repo,person):
    rows=repo._request(EFFECTIVE,{"funcionario_discord_id":"eq."+person["discord_id"],"tipo":"in.(promocao,alteracao_funcao,rebaixamento)","situacao_discord":"eq.pendente","select":"id","limit":1})
    if not isinstance(rows,list):raise RepositoryError("Movimentações pendentes indisponíveis.")
    return bool(rows)

def movement_public(r,actor,role,repo=None):
    state=None;courses_pending=None
    if repo is not None and r.get("tipo")=="exoneracao" and not r.get("retificada"):
        try:courses_pending=len(exoneration_courses_pending(repo,r))
        except (RepositoryError,ValueError):courses_pending=None
    if repo is not None and r.get("tipo")=="exoneracao" and r.get("situacao_discord")=="conferido" and not r.get("retificada"):
        from rh_cmo import removal_status
        state=removal_status(repo,r["id"])
    return {k:r.get(k) for k in ("id","funcionario_nome","funcionario_id_cidade","funcionario_cargo","tipo","data_admissao","observacao","responsavel_nome","responsavel_cargo","situacao_discord","conferido_em","registrado_em")} | {
        "cargo_anterior":ROLE_NAMES.get(r.get("cargo_anterior"),r.get("cargo_anterior")),
        "cargo_destino":ROLE_NAMES.get(r.get("cargo_destino"),r.get("cargo_destino")),
        "discord_publicado":bool(r.get("discord_publicado_em")),
        "discord_entrega_incerta":bool(r.get("discord_entrega_incerta")),
        "retificada":r.get("retificada") is True,"cmo_remocao":state,"cursos_discord_pendentes":courses_pending,
        "pode_publicar":r.get("tipo")!="alteracao_funcao" and not r.get("retificada") and not r.get("discord_publicado_em") and not r.get("discord_entrega_incerta"),
        "pode_conferir":not r.get("retificada") and r.get("situacao_discord")=="pendente" and r.get("funcionario_discord_id")!=actor["discord_id"] and (r.get("cargo_anterior") not in DIRECTION or role in DIRECTION)
    }

def movement_embed(r,conference=None):
    title,color=TYPES[r["tipo"]]
    fields=[]
    def field(label,value,inline=False):
        if value is not None and str(value).strip():fields.append({"name":label,"value":_plain_text(value),"inline":inline})
    field("Funcionário",r["funcionario_nome"]);field("ID",r["funcionario_id_cidade"])
    field("Cargo",r["funcionario_cargo"])
    if r.get("cargo_destino"):field("Cargo de destino",ROLE_NAMES.get(r["cargo_destino"],r["cargo_destino"]))
    if r["tipo"]=="alteracao_funcao":field("Nível hierárquico","Mantido — alteração de função")
    if r.get("data_admissao"):field("Data de admissão",date.fromisoformat(r["data_admissao"]).strftime("%d/%m/%Y"))
    field("Observação",r.get("observacao"))
    field("Responsável pelo registro",r["responsavel_nome"]+" · "+r["responsavel_cargo"])
    field("Situação no Discord",{"pendente":"PENDENTE DE CONFERÊNCIA MANUAL","conferido":"CONFERIDO","nao_aplicavel":"NÃO SE APLICA"}[r["situacao_discord"]])
    if r.get("registrado_em"):field("Data e hora do registro",movement_date(r["registrado_em"]))
    if r["situacao_discord"]=="conferido":
        if conference:
            field("Conferido por",conference["responsavel_nome"]+" · "+conference["responsavel_cargo"])
        else:
            field("Conferido por","Não identificado no histórico")
        if r.get("conferido_em"):field("Data e hora da conferência",movement_date(r["conferido_em"]))
    return {"embeds":[{"title":title,"color":color,"fields":fields,"footer":{"text":"Hospital do Sul • SIS-HPSUL"}}],"allowed_mentions":{"parse":[]}}


def movement_date(value):
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.tzinfo is None:raise ValueError("Data de movimentação sem fuso horário.")
    return d.astimezone(TZ).strftime("%d/%m/%Y às %H:%M")

def movement_conference(repo,row):
    # Reuse the audit record committed with the manual Discord confirmation.
    if row.get("situacao_discord")!="conferido":return None
    try:
        events=repo._request("rh_historico_funcional",{
            "funcionario_discord_id":"eq."+row["funcionario_discord_id"],
            "dados_novos->>id":"eq."+row["id"],
            "tipo_movimentacao":"eq.alteracao_discord_conferida",
            "select":"responsavel_nome,responsavel_cargo,responsavel_discord_id,dados_novos",
            "order":"registrado_em.desc,id.desc","limit":1})
        if not isinstance(events,list) or len(events)>1:raise ValueError("invalid history")
        if not events:return None
        event=events[0];data=event["dados_novos"]
        if (data["id"]!=row["id"] or data["funcionario_discord_id"]!=row["funcionario_discord_id"]
                or data["situacao_discord"]!="conferido" or not row.get("conferido_por_discord_id")
                or row["conferido_por_discord_id"]!=event["responsavel_discord_id"]
                or datetime.fromisoformat(data["conferido_em"].replace("Z","+00:00"))!=datetime.fromisoformat(row["conferido_em"].replace("Z","+00:00"))
                or not event["responsavel_nome"] or not event["responsavel_cargo"]):
            raise ValueError("history does not match")
        return event
    except (RepositoryError,ValueError,KeyError,TypeError,AttributeError):
        raise DeliveryError("Não foi possível confirmar o responsável pela conferência.") from None

def exoneration_courses_pending(repo,row):
    """Scope retries to the exact dismissal event, not a past or future employment."""
    from rh_courses import SELECT as COURSE_SELECT
    uid=row["funcionario_discord_id"]
    events=repo._request("rh_historico_funcional",{
        "funcionario_discord_id":"eq."+uid,"tipo_movimentacao":"eq.curso_cancelado",
        "dados_novos->>cancelamento_exoneracao_id":"eq."+row["id"],
        "select":"dados_novos","limit":101})
    if not isinstance(events,list) or len(events)>100:
        raise RepositoryError("Histórico de cancelamentos não confirmado.")
    ids=[]
    for event in events:
        data=event.get("dados_novos") or {}
        if data.get("cancelamento_exoneracao_id")!=row["id"] or data.get("funcionario_discord_id")!=uid:
            raise RepositoryError("Cancelamento de exoneração divergente.")
        ids.append(uuid(data.get("id")))
    if not ids:return []
    from rh_course_grouped import ENABLED as grouped_enabled
    filters={} if grouped_enabled else {"discord_publicado_em":"is.null","discord_mensagem_id":"not.is.null"}
    rows=repo._request("rh_solicitacoes_cursos",{"funcionario_discord_id":"eq."+uid,
        "id":"in.("+",".join(ids)+")","situacao":"eq.cancelado",**filters,
        "select":COURSE_SELECT,"order":"registrado_em.asc,id.asc","limit":100})
    if not isinstance(rows,list) or any(r.get("funcionario_discord_id")!=uid or
        r.get("id") not in ids or r.get("situacao")!="cancelado" or r.get("certificado_emitido_em") or
        (not grouped_enabled and not r.get("discord_mensagem_id")) for r in rows):
        raise RepositoryError("Cursos cancelados não confirmados.")
    if grouped_enabled:
        from rh_course_grouped_flow import overlay_rows
        rows=overlay_rows(repo,rows)
        rows=[r for r in rows if r.get("discord_mensagem_id") and not r.get("discord_publicado_em")]
    return rows


def publish_exoneration_courses(repo,row,actor):
    """Refresh original announcements only; do not send a duplicate or a certificate."""
    from rh_courses import notify_exoneration_cancelled
    rows=exoneration_courses_pending(repo,row)
    if not rows:return ""
    remaining=len(rows); deadline=time.monotonic()+10
    for course in rows:
        if time.monotonic()>=deadline:break
        if course.get("discord_entrega_incerta"):continue
        try:
            final,_=notify_exoneration_cancelled(repo,course,actor)
            if final.get("discord_publicado_em"):remaining-=1
        except (RepositoryError,DeliveryError,ValueError):continue
    return (f"{remaining} comunicado(s) de curso aguardam confirmação no Discord. "
        "Use Atualizar cursos no Discord na movimentação." if remaining else
        "Comunicados dos cursos cancelados atualizados no Discord.")

def movement_action(config,payload,actor,repo=None):
    fields={"movement_context":{"action","id_cidade","offset"},"movement_register":{"action","ticket","tipo","cargo_destino","data_admissao","observacao","chave"},
        "movement_confirm":{"action","id"},"movement_publish":{"action","id"},"movement_cmo_remove":{"action","id"}}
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
        rows=repo._request(EFFECTIVE,{"funcionario_discord_id":"eq."+person["discord_id"],"select":SELECT,
            "order":"registrado_em.desc,id.desc","offset":offset,"limit":PAGE+1})
        if not isinstance(rows,list) or any(r.get("funcionario_discord_id")!=person["discord_id"] for r in rows):raise RepositoryError("Histórico de movimentações inconsistente.")
        state=person["situacao"];code=person["cargo_codigo"]
        types=[]
        if state!="suspenso" and (not person.get("data_admissao") and state!="exonerado" or state=="exonerado" and code in ("auxiliar_enfermagem","jovem_aprendiz")):types.append("admissao")
        destinations=movement_destinations(repo,person)
        pending=any(destinations.values()) and pending_movement(repo,person)
        if not pending:types.extend(k for k,options in destinations.items() if options)
        if state!="exonerado":types.extend(("advertencia","exoneracao"))
        ticket=seal(config,{"purpose":"rh_movement_target","expires":min(actor["expires"],int(time.time())+600),
            "solicitante":uid,"target":person["discord_id"],"id_cidade":city,"cargo_codigo":code,"situacao":state,"data_admissao":person.get("data_admissao")})
        return {"funcionario":{"nome":person["nome"],"id_cidade":city,"cargo":ROLE_NAMES[code],"cargo_codigo":code,"situacao":state},
            "tipos":types,"destinos":destinations,"alteracao_pendente":bool(pending),"ticket":ticket,"hoje":datetime.now(TZ).date().isoformat(),
            "rows":[movement_public(r,actor,role,repo) for r in rows[:PAGE]],"next_offset":offset+PAGE if len(rows)>PAGE else None}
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
        if kind in CARGO_MOVES:
            if not isinstance(dest,str) or dest not in {c["codigo"] for c in movement_destinations(repo,person)[kind]}:raise ValueError("Cargo de destino inválido para esta movimentação.")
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
        rows=repo._request(EFFECTIVE,{"id":"eq."+mid,"select":SELECT,"limit":1})
        if not isinstance(rows,list) or len(rows)!=1:raise ValueError("Movimentação não localizada.")
        old=rows[0]
        if old.get("retificada"):raise ValueError("Movimentação retificada em auditoria; o comunicado original foi preservado.")
        if old["funcionario_discord_id"]==uid or (old["cargo_anterior"] in DIRECTION and role not in DIRECTION):raise PermissionError("Conferência não autorizada.")
        row=old if action in ("movement_publish","movement_cmo_remove") else repo._request("rpc/hp_rh_conferir_movimentacao",payload={"p_movimentacao_id":mid,"p_responsavel":uid})
        expected=old["funcionario_discord_id"]
    if isinstance(row,list):row=row[0] if len(row)==1 else None
    if not isinstance(row,dict) or row.get("funcionario_discord_id")!=expected:raise RepositoryError("Não foi possível confirmar a movimentação.")
    if action=="movement_register":
        effective=repo._request(EFFECTIVE,{"id":"eq."+row["id"],"select":SELECT,"limit":1})
        if not isinstance(effective,list) or len(effective)!=1 or effective[0].get("funcionario_discord_id")!=expected:
            raise ValueError("Movimentação invalidada ou não localizada na auditoria.")
        if effective[0].get("retificada"):
            raise ValueError("Movimentação retificada em auditoria; o comunicado original foi preservado.")
    if action=="movement_cmo_remove":
        if row.get("tipo")!="exoneracao" or row.get("situacao_discord")!="conferido":raise PermissionError("Exoneração não conferida.")
        from rh_cmo import remove_exonerated_card,removal_status
        message=remove_exonerated_card(repo,row)
        return {"ok":True,"message":message,"cmo_remocao":removal_status(repo,row["id"])}
    message="Movimentação registrada."
    if row.get("situacao_discord")=="pendente":message+=" Realize a alteração no Discord e confirme manualmente."
    elif action=="movement_confirm":message="Conferência manual registrada."
    elif action=="movement_publish":message=""
    cmo_message=""
    if row.get("tipo")=="exoneracao" and row.get("situacao_discord")=="conferido" and action in ("movement_confirm","movement_register"):
        from rh_cmo import remove_exonerated_card
        try:cmo_message=remove_exonerated_card(repo,row)
        except RepositoryError:cmo_message="Remoção da identificação pendente. Tente novamente na movimentação."
    course_message=""
    if row.get("tipo")=="exoneracao" and action in ("movement_confirm","movement_register","movement_publish"):
        try:course_message=publish_exoneration_courses(repo,row,actor)
        except (RepositoryError,DeliveryError,ValueError):
            course_message="Cursos cancelados; atualização dos comunicados não confirmada. Tente novamente na movimentação."
    if row.get("tipo")=="alteracao_funcao":
        delivery="Alteração de função registrada no histórico, sem comunicado de promoção."
    else:
        row,delivery=deliver(repo,row,lambda r:movement_embed(r,movement_conference(repo,r)))
    delivery=(delivery+" "+cmo_message+" "+course_message).strip()
    return {"ok":True,"row":movement_public(row,actor,role,repo),"message":(message+" "+delivery).strip()}
