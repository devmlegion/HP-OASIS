"""Absence operations for roleplay staff; stored by the existing RH RPCs."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
from uuid import UUID
import re

from rh_identity import synchronize, public_identity
from supabase_repository import SupabaseRepository, RepositoryError
from discord_documents import _plain_text
from rh_absence_delivery import deliver

TZ = ZoneInfo("America/Sao_Paulo")
SELECT = "id,funcionario_discord_id,funcionario_nome,funcionario_id_cidade,funcionario_cargo,inicio,retorno_previsto,motivo,retorno_antecipado,cancelado_em,discord_mensagem_id,discord_publicado_em,discord_entrega_incerta,discord_envio_token,registrado_em,atualizado_em"
PAGE = 20

def today():
    return datetime.now(TZ).date()

def calendar(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Informe uma data válida.")
    return date.fromisoformat(value)

def identifier(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Registro de ausência inválido.") from None

def single(value, uid):
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    if not isinstance(value, dict) or value.get("funcionario_discord_id") != uid:
        raise RepositoryError("Não foi possível confirmar a ausência.")
    return value

def status(row, current=None):
    current = current or today()
    if row.get("cancelado_em"):
        return "Cancelada"
    end = calendar(row.get("retorno_antecipado") or row["retorno_previsto"])
    if current >= end:
        return "Encerrada"
    if current < calendar(row["inicio"]):
        return "Programada"
    return "Ausente"

def public_absence(row, current=None):
    state = status(row, current)
    return {k:row.get(k) for k in ("id","inicio","retorno_previsto","motivo",
                                     "retorno_antecipado","cancelado_em","registrado_em")} | {
        "situacao":state, "pode_cancelar":state == "Programada",
        "pode_retornar":state == "Ausente", "discord_publicado":bool(row.get("discord_publicado_em")),
        "discord_entrega_incerta":bool(row.get("discord_entrega_incerta")),
        "discord_em_envio":bool(row.get("discord_envio_token"))}

def brdate(value):
    return calendar(value).strftime("%d/%m/%Y")

def absence_embed(row, current=None):
    """Native Discord embed; no code blocks, mentions, or user-supplied markdown."""
    state = status(row, current)
    # A date-based closure remains distinct from an explicit early return.
    title, color, label = {
        "Programada":("📅 Comunicado de ausência",0xEAB54B,"AUSÊNCIA PROGRAMADA"),
        "Ausente":("📅 Comunicado de ausência",0xEAB54B,"AUSENTE"),
        "Encerrada":("✅ Retorno de ausência",0x36A269,"ENCERRADA"),
        "Cancelada":("❌ Ausência cancelada",0xD14B4B,"CANCELADA"),
    }[state]
    if state == "Encerrada" and row.get("retorno_antecipado"):
        title = "✅ Retorno antecipado de ausência"
    fields = [
        {"name":"Funcionário","value":_plain_text(row["funcionario_nome"]),"inline":False},
        {"name":"ID","value":_plain_text(row["funcionario_id_cidade"]),"inline":False},
        {"name":"Cargo","value":_plain_text(row["funcionario_cargo"]),"inline":False},
        {"name":"Início","value":brdate(row["inicio"]),"inline":False},
        {"name":"Retorno previsto","value":brdate(row["retorno_previsto"]),"inline":False},
        {"name":"Motivo","value":_plain_text(row["motivo"]),"inline":False},
    ]
    if row.get("retorno_antecipado"):
        fields.append({"name":"Retorno antecipado","value":brdate(row["retorno_antecipado"]),"inline":False})
    if state=="Cancelada" and row.get("cancelado_em"):
        cancelled=datetime.fromisoformat(row["cancelado_em"].replace("Z","+00:00"))
        if cancelled.tzinfo is None:
            raise ValueError("Data de cancelamento sem fuso horário.")
        fields.append({"name":"Data e hora do cancelamento","value":cancelled.astimezone(TZ).strftime("%d/%m/%Y às %H:%M"),"inline":False})
    fields.append({"name":"Situação","value":label,"inline":False})
    return {"embeds":[{"title":title,"color":color,"fields":fields,
                        "footer":{"text":"Hospital do Sul • SIS-HPSUL"}}],"allowed_mentions":{"parse":[]}}

def open_absence(repo,uid,current):
    # Use the same date-based predicate as the database RPC, independent
    # of the history's pagination. An early return overrides the forecast.
    day=current.isoformat()
    rows=repo._request("rh_ausencias",{
        "funcionario_discord_id":"eq."+uid,
        "cancelado_em":"is.null",
        "or":"(retorno_antecipado.gt."+day+",and(retorno_antecipado.is.null,retorno_previsto.gt."+day+"))",
        "select":SELECT+",chave_operacao",
        "order":"registrado_em.desc,id.desc","limit":1})
    if not isinstance(rows,list) or len(rows)>1:
        raise RepositoryError("Não foi possível confirmar a ausência aberta.")
    if not rows:return None
    row=rows[0]
    if (not isinstance(row,dict) or row.get("funcionario_discord_id")!=uid
            or status(row,current) not in ("Programada","Ausente")):
        raise RepositoryError("Não foi possível confirmar a ausência aberta.")
    return row

def absence_action(payload, actor, repo=None, current=None):
    # No employee name, target id, role or privileges can be provided by a browser.
    allowed = {
        "absence_list":{"action","offset"},
        "absence_register":{"action","inicio","retorno","motivo","chave"},
        "absence_update":{"action","id","acao"},
        "absence_publish":{"action","id"}
    }
    action = payload.get("action")
    if not isinstance(action,str) or action not in allowed or set(payload)-allowed[action]:
        raise ValueError("Operação de ausência inválida.")
    repo = repo or SupabaseRepository()
    identity = public_identity(synchronize(actor, repo), actor)
    if not identity["permissoes"]["ausencias"]:
        raise PermissionError("Seu cadastro funcional não permite operações de ausência.")
    uid = actor["discord_id"]
    current = current or today()
    if action == "absence_list":
        offset = payload.get("offset",0)
        if type(offset) is not int or not 0 <= offset <= 1000000:
            raise ValueError("Página inválida.")
        rows = repo._request("rh_ausencias",{
            "funcionario_discord_id":"eq."+uid,"select":SELECT,
            "order":"registrado_em.desc,id.desc","offset":offset,"limit":PAGE+1})
        if not isinstance(rows,list) or any(not isinstance(r,dict) or r.get("funcionario_discord_id")!=uid for r in rows):
            raise RepositoryError("Não foi possível confirmar o histórico de ausências.")
        opened=open_absence(repo,uid,current)
        return {"identity":identity,"hoje":current.isoformat(),
                "ausencia_aberta":public_absence(opened,current) if opened else None,
                "rows":[public_absence(r,current) for r in rows[:PAGE]],
                "next_offset":offset+PAGE if len(rows)>PAGE else None}
    if action == "absence_register":
        start, end = calendar(payload.get("inicio")),calendar(payload.get("retorno"))
        reason = payload.get("motivo")
        if start < current or end <= start:
            raise ValueError("O início não pode ser retroativo e o retorno deve ser posterior ao início.")
        if not isinstance(reason,str) or not 1<=len(reason.strip())<=500:
            raise ValueError("Informe o motivo da ausência (até 500 caracteres).")
        key=identifier(payload.get("chave"))
        try:
            row=single(repo._request("rpc/hp_rh_registrar_ausencia",payload={
                "p_discord_id":uid,"p_inicio":start.isoformat(),"p_retorno":end.isoformat(),
                "p_motivo":reason.strip(),"p_chave":key}),uid)
        except RepositoryError:
            # Let the RPC check idempotency first; only describe a distinct
            # open absence as a duplicate if the failed request is confirmed.
            try:opened=open_absence(repo,uid,current)
            except RepositoryError:opened=None
            if opened and opened.get("chave_operacao")!=key:
                raise ValueError("Você já possui uma ausência aberta. Encerre ou cancele a atual antes de registrar outra.") from None
            raise
    elif action == "absence_publish":
        rows=repo._request("rh_ausencias",{"id":"eq."+identifier(payload.get("id")),
            "funcionario_discord_id":"eq."+uid,"select":SELECT,"limit":1})
        row=single(rows,uid)
    else:
        decision = payload.get("acao")
        if decision not in ("cancelar","retornar"):
            raise ValueError("Selecione uma ação válida.")
        row=single(repo._request("rpc/hp_rh_atualizar_ausencia",payload={
            "p_discord_id":uid,"p_ausencia_id":identifier(payload.get("id")),"p_acao":decision}),uid)
    updated,message=deliver(repo,row,lambda r:absence_embed(r,current))
    return {"ok":True,"row":public_absence(updated,current),
            "discord_publicado":bool(updated.get("discord_publicado_em")),
            "message":message}
