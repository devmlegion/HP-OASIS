"""Local draft: build a single approved request-group page from confirmed snapshots.
Not connected to the production sender. No network, writes, certificates or notifications.
The eventual reservation layer must own page membership, revision and receipt.
"""
import re
from uuid import UUID
from rh_courses import ALL_COURSES, STATES, course_embed, identifier, instant
from discord_documents import _plain_text
from rh_patient_grouped import snowflake
from rh_patient_grouped_delivery import visual_settings

ENABLED = True
MAX_SECTIONS = 8
STATUS_COLORS = {
    "pendente": "3983c9", "agendado": "36a269", "aprovado": "36a269",
    "reagendamento": "eab54b", "cancelado": "d14b4b",
    "reprovado": "d14b4b", "recusado": "d14b4b",
}
ICONS = {"pendente":"🎓","agendado":"✅","aprovado":"✅","reagendamento":"📅",
         "cancelado":"❌","reprovado":"❌","recusado":"❌"}

def request_key(row):
    return identifier(row["id"])

def validate_page(entries, employee):
    if not snowflake(employee) or not isinstance(entries,(list,tuple)) or not 1<=len(entries)<=MAX_SECTIONS:
        raise ValueError("Agrupamento inválido.")
    seen=set()
    for row,event in entries:
        key=request_key(row)
        if key in seen or row["funcionario_discord_id"]!=employee or row.get("discord_canal_separado") is not True:
            raise ValueError("Solicitação fora do agrupamento ou duplicada.")
        if row["curso_codigo"] not in ALL_COURSES or row["situacao"] not in STATES:
            raise ValueError("Curso ou situação inválida.")
        if not re.fullmatch(r"[0-9]{1,30}",row["funcionario_id_cidade"]):
            raise ValueError("ID da cidade inválido.")
        for field in ("funcionario_nome","funcionario_cargo"):
            if not isinstance(row[field],str) or not row[field].strip() or len(row[field])>150:
                raise ValueError("Identificação inválida.")
        if not instant(row["registrado_em"]) or not instant(row["pretendido_em"]):
            raise ValueError("Horário inválido.")
        seen.add(key)

def plan_update(pages, incoming, employee):
    """Update by request UUID, not course code. Historical attempts remain intact.
    Existing page indices and membership stay stable; a new request appends.
    Each page is an ordered sequence of confirmed (snapshot, event) pairs.
    """
    validate_page([incoming], employee)
    key=request_key(incoming[0])
    out=[list(p) for p in pages]
    seen=set()
    match=None
    for i,page in enumerate(out):
        validate_page(page,employee)
        for j,entry in enumerate(page):
            old_key=request_key(entry[0])
            if old_key in seen: raise ValueError("Solicitação em mais de uma página.")
            seen.add(old_key)
            if old_key==key: match=(i,j)
    if match is not None:
        i,j=match
        old=incoming[0]
        previous=out[i][j][0]
        if previous["curso_codigo"]!=old["curso_codigo"] or instant(old["atualizado_em"])<instant(previous["atualizado_em"]):
            raise ValueError("Atualização de solicitação divergente ou antiga.")
        out[i][j]=incoming
        return i,tuple(tuple(p) for p in out)
    if not out or len(out[-1])>=MAX_SECTIONS: out.append([])
    out[-1].append(incoming)
    return len(out)-1,tuple(tuple(p) for p in out)

def render_payload(entries, employee, number=1, *, visual=None):
    """Render existing approved course fields, moving only shared identity into header.
    An event is supplied only after the existing course_history verification.
    """
    validate_page(entries,employee)
    if type(number) is not int or number<1: raise ValueError("Número de página inválido.")
    base,logo=visual or visual_settings()
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+",base) or not re.fullmatch(r"<a?:[A-Za-z0-9_]{2,32}:[1-9][0-9]{16,19}>",logo):
        raise ValueError("Configuração visual inválida.")
    current=max((r for r,_ in entries),key=lambda r:instant(r["registrado_em"]))
    common_cargo=len({r["funcionario_cargo"] for r,_ in entries})==1
    header=f"🎓 **Solicitações de cursos**\n**Funcionário:** {_plain_text(current['funcionario_nome'])} | {current['funcionario_id_cidade']}"
    if common_cargo: header+=f"\n**Cargo:** {_plain_text(current['funcionario_cargo'])}"
    if number>1: header+=f"\n-# Continuação {number}"
    children=[{"type":10,"content":header}]
    for row,event in entries:
        channel,payload=course_embed(row,event)
        if channel!="SOLICITACOES_CURSOS" or len(payload.get("embeds",[]))!=1:
            raise ValueError("Comunicado fora do canal de solicitações.")
        data=payload["embeds"][0]
        code=row["curso_codigo"]; status=row["situacao"]
        lines=[f"{ICONS[status]} **{ALL_COURSES[code][0]}**"]
        if (row["funcionario_nome"],row["funcionario_id_cidade"])!=(current["funcionario_nome"],current["funcionario_id_cidade"]):
            lines.append(f"**Identificação na solicitação:** {_plain_text(row['funcionario_nome'])} | {row['funcionario_id_cidade']}")
        for field in data["fields"]:
            name=field["name"]
            if name in ("Funcionário","ID","Curso") or (name=="Cargo" and common_cargo): continue
            lines.append(f"**{name}:** {field['value']}")
        if data.get("description"): lines.append(data["description"])
        content="\n".join(lines)
        if len(content)>3500: raise ValueError("Solicitação muito longa para publicação.")
        children.extend([{"type":10,"content":content},
            {"type":12,"items":[{"media":{"url":f"{base}/grouped-bars/{STATUS_COLORS[status]}.png"},"description":"Identificação visual da situação do curso"}]}])
    children.append({"type":10,"content":f"-# {logo} *Hospital do Sul • SIS-HPSUL*"})
    return {"flags":32768,"components":[{"type":17,"components":children}],"allowed_mentions":{"parse":[]},"attachments":[]}
