"""One-time, director-controlled deletion of the 50 audited legacy messages.
No arbitrary message ID input; no course or publication writes. HTTP is injected
in tests. One job per request, with durable SQL reservation and result.
"""
import json
import math
import re
from uuid import uuid4
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request

from discord_documents import webhook_url
from rh_patient_grouped import snowflake
from rh_patient_grouped_delivery import decode_response
from rh_course_grouped import render_payload
from rh_course_grouped_delivery import GUILD, CHANNEL, acknowledged
from supabase_repository import RepositoryError


def summary(repo, actor):
    result = repo._request("rpc/hp_curso_limpeza_listar_v1", payload={"p_diretor": actor["discord_id"]})
    keys = ("total", "excluidas", "ausentes", "restantes", "espera")
    if (not isinstance(result, dict) or any(type(result.get(k)) is not int or result[k] < 0 for k in keys)
            or result["total"] != 50 or result["excluidas"] + result["ausentes"] + result["restantes"] != 50):
        raise RepositoryError("Controle de limpeza divergente.")
    return {k: result[k] for k in keys}


def error_data(exc):
    try:
        data = json.loads(exc.read(65536))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def wait_seconds(exc, data):
    values = []
    for value in (data.get("retry_after"), exc.headers.get("Retry-After") if exc.headers else None):
        try:
            n = float(value)
            if math.isfinite(n) and 0 <= n < 2147483646:
                values.append(n)
        except (TypeError, ValueError):
            pass
    # Missing/malformed wait is a conservative pause, not a tight retry.
    return max(1, math.ceil(max(values)) + 1) if values else 300


def execute(job, *, opener, url=None, visual=None):
    """Return outcome, seconds; never retry HTTP writes automatically."""
    write_started = False
    reading_old = False
    try:
        old, grouped = job["antiga"], job["agrupada"]
        if not snowflake(old) or not snowflake(grouped) or old == grouped:
            return "bloqueada", 0
        entries = [(entry["row"], entry["event"]) for entry in job["entradas"]]
        if sum(row.get("id") == job["solicitacao"] for row, _ in entries) != 1:
            return "bloqueada", 0
        payload = render_payload(entries, job["funcionario"], job["pagina"], visual=visual)
        url = urlsplit(url if url is not None else webhook_url("SOLICITACOES_CURSOS"))
        match = re.fullmatch(r"/api(?:/v[0-9]+)?/webhooks/([1-9][0-9]{16,19})/[A-Za-z0-9_-]+/?", url.path)
        if (url.scheme != "https" or url.netloc not in ("discord.com", "discordapp.com")
                or url.fragment or url.query not in ("", "wait=true") or not match):
            return "bloqueada", 0
        wid = match.group(1)
        base = urlunsplit((url.scheme, url.netloc, url.path.rstrip("/"), "", ""))
        headers = {"User-Agent": "HP-OASIS-RP/1.0"}
        meta = decode_response(opener, Request(base, headers=headers), 10)
        if (meta.get("id"), meta.get("guild_id"), meta.get("channel_id")) != (wid, GUILD, CHANNEL):
            return "bloqueada", 0
        # Always prove the replacement exists with exactly the confirmed contents.
        successor = decode_response(opener, Request(base + "/messages/" + grouped, headers=headers), 10)
        if not acknowledged(successor, payload, wid, grouped):
            return "bloqueada", 0
        target = base + "/messages/" + old
        reading_old = True
        legacy = decode_response(opener, Request(target, headers=headers), 10)
        reading_old = False
        if (legacy.get("id"), legacy.get("channel_id"), legacy.get("webhook_id")) != (old, CHANNEL, wid):
            return "bloqueada", 0
        # Individual messages may also use Components V2 (legacy text layout).
        # Reject the grouped header and any attachment, in addition to the
        # authoritative database exclusions and exact ID/owner checks.
        if legacy.get("attachments") != []:
            return "bloqueada", 0
        if legacy.get("flags", 0) & 32768:
            def text_nodes(nodes):
                for node in nodes:
                    if isinstance(node, dict):
                        if isinstance(node.get("content"), str):
                            yield node["content"]
                        if isinstance(node.get("components"), list):
                            yield from text_nodes(node["components"])
            texts = list(text_nodes(legacy.get("components") or []))
            if not texts or any("solicitações de cursos" in t.casefold() for t in texts):
                return "bloqueada", 0
        write_started = True
        with opener(Request(target, headers=headers, method="DELETE"), timeout=10) as response:
            if response.status != 204:
                return "incerta", 0
        return "excluida", 0
    except HTTPError as exc:
        data = error_data(exc)
        if exc.code == 429:
            return "limite", wait_seconds(exc, data)
        # Only Unknown Message on the exact legacy GET, after checking its
        # replacement and the webhook destination, confirms absence.
        if reading_old and exc.code == 404 and data.get("code") == 10008:
            return "ausente", 0
        if write_started and exc.code not in (400, 401, 403, 405):
            return "incerta", 0
        return "bloqueada", 0
    except Exception:
        return ("incerta" if write_started else "bloqueada"), 0


def step(repo, actor, *, opener):
    token = str(uuid4())
    director = actor["discord_id"]
    job = repo._request("rpc/hp_curso_limpeza_reservar_v1", payload={"p_diretor": director, "p_token": token})
    if not isinstance(job, dict):
        raise RepositoryError("Reserva de limpeza indisponível.")
    state = job.get("estado")
    if state == "concluido":
        return {"ok": True, "concluido": True, "message": "Limpeza concluída."}
    if state == "aguardar":
        seconds = job.get("espera")
        if type(seconds) is not int or seconds < 1:
            raise RepositoryError("Tempo de espera divergente.")
        return {"ok": False, "espera": seconds, "message": f"Aguarde {seconds} segundos antes de tentar novamente."}
    if state != "processando" or job.get("token") != token:
        raise RepositoryError("Reserva de limpeza divergente.")
    outcome, seconds = execute(job, opener=opener)
    receipt = repo._request("rpc/hp_curso_limpeza_recibo_v1", payload={
        "p_diretor": director, "p_token": token, "p_resultado": outcome, "p_espera": seconds})
    if not isinstance(receipt, dict) or receipt.get("resultado") != outcome:
        raise RepositoryError("Recibo não confirmado. Atualize antes de continuar.")
    messages = {
        "excluida": "Mensagem individual excluída.",
        "ausente": "Mensagem antiga já não existe; ausência confirmada.",
        "limite": f"Aguarde {seconds} segundos antes de tentar novamente.",
        "bloqueada": "Limpeza interrompida: não foi possível confirmar a segurança desta exclusão.",
        "incerta": "Exclusão não confirmada. Aguarde 180 segundos e atualize para conferir a mensagem.",
    }
    return {"ok": outcome in ("excluida", "ausente"), "espera": seconds, "message": messages[outcome]}
