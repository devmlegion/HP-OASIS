"""Pure planning for grouped Discord publications. No network or database writes.

Only a committed snapshot may be passed to plan(). The future DB reservation
must serialize changes per patient/specialty before calling any webhook.
"""
from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import UUID
import re

ENABLED = False
CHANNELS = {
    "psicologia": "1582358683617071184",
    "pediatria": "1582373337961599118",
    "obstetricia": "1582373368672559194",
    "exames": "1588243594362228838",
    "segunda_via": "1582376924733509833",
}
GROUPS = {
    "adoption":"psicologia", "weapons":"psicologia", "apprentice":"psicologia",
    "pre_cirurgica":"psicologia", "vaccination":"pediatria",
    "birth":"obstetricia", "pregnancyTest":"obstetricia", "ultra3":"obstetricia",
    "ultra6":"obstetricia", "gestante":"obstetricia", "blood":"exames",
    "urine":"exames", "dna":"exames", "amniocentesis":"obstetricia",
    "toxoplasmosis":"obstetricia",
}
ICONS = {"psicologia":"🧠","pediatria":"👶","obstetricia":"🤰","exames":"🔬"}
MAX_ATTACHMENTS = 10
PDF_NAMES = {
    "adoption":"laudo-psicologico-adocao", "weapons":"laudo-psicologico-porte-de-armas",
    "apprentice":"laudo-psicologico-jovem-aprendiz", "pre_cirurgica":"laudo-psicologico-avaliacao-pre-cirurgica",
    "vaccination":"carteira-de-vacinacao", "birth":"laudo-de-nascimento",
    "pregnancyTest":"teste-de-gravidez", "ultra3":"ultrassom-3-meses",
    "ultra6":"ultrassom-6-meses", "gestante":"carteirinha-da-gestante",
    "blood":"exame-de-sangue", "urine":"exame-de-urina", "dna":"teste-de-dna",
    "amniocentesis":"amniocentese", "toxoplasmosis":"toxoplasmose",
}

def snowflake(value):
    return isinstance(value,str) and bool(re.fullmatch(r"[1-9][0-9]{16,19}",value)) and int(value)<2**64

@dataclass(frozen=True)
class Document:
    patient: str
    group: str
    key: str
    kind: str
    job: str
    issued: datetime
    sha256: str
    second: bool = False
    attachment: str | None = None
    display_filename: str | None = field(default=None, compare=False)

    def validate(self):
        if GROUPS.get(self.kind)!=self.group or not re.fullmatch(r"[1-9][0-9]{0,29}",self.patient):
            raise ValueError("Paciente ou especialidade inválidos.")
        if not self.key or len(self.key)>180 or str(UUID(self.job))!=self.job:
            raise ValueError("Emissão inválida.")
        if not isinstance(self.issued,datetime) or self.issued.utcoffset() is None:
            raise ValueError("Data de emissão inválida.")
        if not re.fullmatch(r"[a-f0-9]{64}",self.sha256):
            raise ValueError("Hash inválido.")
        if self.attachment is not None and not snowflake(self.attachment):
            raise ValueError("Anexo inválido.")

    @property
    def base_filename(self):
        return ("2a-via-" if self.second else "")+PDF_NAMES[self.kind]

    @property
    def legacy_filename(self):
        return f"{self.kind.lower()}-{self.job}.pdf"

    @property
    def filename(self):
        return self.display_filename or self.base_filename+".pdf"

    def accepts_filename(self, name):
        # Recognize the exact former internal filename as well as numbered
        # friendly names. Never select a retained PDF by its name alone.
        return isinstance(name,str) and (name==self.legacy_filename or
            bool(re.fullmatch(re.escape(self.base_filename)+r"(?:-[2-9]|-10)?[.]pdf",name)))

@dataclass(frozen=True)
class Page:
    number: int
    message: str | None
    docs: tuple[Document,...]

@dataclass(frozen=True)
class Plan:
    action: str
    page: Page | None
    previous: Page | None

def plan(patient,group,pages,incoming,*,unresolved=False):
    """Plan an append, continuation, vaccine update or no-op, never mutate old pages.

    Institutional second-copy receipts remain separate. Call this only after
    they are confirmed. An external second copy is visible only if its source
    is not already present. Only a newer vaccination card replaces a PDF.
    """
    incoming.validate()
    if incoming.attachment is not None or incoming.patient!=patient or incoming.group!=group:
        raise ValueError("Documento fora do agrupamento.")
    if unresolved:
        raise ValueError("Publicação anterior aguardando conferência.")
    seen=set(); messages=set(); attachments=set(); jobs=set(); vaccine=None; same=None
    for n,page in enumerate(pages,1):
        if page.number!=n or not snowflake(page.message) or page.message in messages or not 1<=len(page.docs)<=MAX_ATTACHMENTS:
            raise ValueError("Histórico de páginas inválido.")
        messages.add(page.message)
        if n<len(pages) and len(page.docs)!=MAX_ATTACHMENTS:
            raise ValueError("Continuação fora de ordem.")
        for doc in page.docs:
            doc.validate()
            if (doc.patient,doc.group)!=(patient,group) or doc.key in seen or doc.job in jobs or doc.attachment is None or doc.attachment in attachments:
                raise ValueError("Histórico divergente.")
            seen.add(doc.key); jobs.add(doc.job); attachments.add(doc.attachment)
            if doc.job==incoming.job and (doc.key!=incoming.key or doc.sha256!=incoming.sha256):
                raise ValueError("Emissão divergente.")
            if doc.key==incoming.key: same=(page,doc)
            if doc.kind=="vaccination":
                if vaccine: raise ValueError("Carteira duplicada no histórico.")
                vaccine=(page,doc)
    if same:
        page,old=same
        if old.kind!=incoming.kind: raise ValueError("Origem divergente.")
        if old.job==incoming.job and old.sha256!=incoming.sha256:
            raise ValueError("PDF divergente.")
        return Plan("existing",page,page)
    elif incoming.kind=="vaccination" and vaccine:
        page,old=vaccine
        if incoming.second or incoming.issued<=old.issued:
            return Plan("existing",page,page)
    else:
        page=pages[-1] if pages else None
        if page is None or len(page.docs)==MAX_ATTACHMENTS:
            return Plan("create",Page(len(pages)+1,None,(incoming,)),None)
        return Plan("append",replace(page,docs=page.docs+(incoming,)),page)
    # Replace only the selected document; all other PDF IDs and positions stay.
    docs=tuple(incoming if d==old else d for d in page.docs)
    return Plan("replace",replace(page,docs=docs),page)

def named_page(page, retained=None):
    """Keep the exact name of each previously confirmed attachment ID.
    Allocate readable, unique names for newly uploaded PDFs on this page."""
    retained=retained or {}
    names=set()
    result=[]
    for d in page.docs:
        if d.attachment is None: continue
        name=retained.get(d.attachment,d.filename)
        if not d.accepts_filename(name) or name in names:
            raise ValueError("Nome do PDF anterior divergente.")
        names.add(name)
    for d in page.docs:
        if d.attachment is not None:
            name=retained.get(d.attachment,d.filename)
        else:
            name=d.base_filename+".pdf"
            n=2
            while name in names and n<=MAX_ATTACHMENTS:
                name=f"{d.base_filename}-{n}.pdf"
                n+=1
            if name in names: raise ValueError("Nome de PDF duplicado.")
            names.add(name)
        result.append(replace(d,display_filename=name))
    return replace(page,docs=tuple(result))


def attachment_payload(page):
    """All retained Discord attachment IDs must be included explicitly on PATCH."""
    if page is None or not 1<=len(page.docs)<=MAX_ATTACHMENTS:
        raise ValueError("Página inválida.")
    if len({d.filename for d in page.docs})!=len(page.docs):
        raise ValueError("Nomes de PDFs duplicados.")
    pending=[d for d in page.docs if d.attachment is None]
    if len(pending)!=1: raise ValueError("Uma única alteração por reserva.")
    return [{"id":d.attachment if d.attachment is not None else 0,"filename":d.filename}
            for d in page.docs]

def validate_receipt(page, result):
    """Require the exact ordered PDF set, original attachment IDs and channel.

    This only verifies attachment metadata; the actual source bytes are checked
    against the reserved SHA-256 before upload.
    """
    if not isinstance(result,dict) or not snowflake(result.get("id")) or result.get("channel_id")!=CHANNELS[page.docs[0].group]:
        raise ValueError("Recibo divergente.")
    if page.message is not None and result["id"]!=page.message:
        raise ValueError("Mensagem divergente.")
    files=result.get("attachments")
    if not isinstance(files,list) or len(files)!=len(page.docs):
        raise ValueError("Recibo incompleto.")
    byname={a.get("filename"):a.get("id") for a in files}
    if len(byname)!=len(files) or len(set(byname.values()))!=len(files):
        raise ValueError("Anexos duplicados.")
    docs=[]
    for d in page.docs:
        aid=byname.get(d.filename)
        if not snowflake(aid) or (d.attachment is not None and aid!=d.attachment):
            raise ValueError("PDF anterior não preservado.")
        docs.append(replace(d,attachment=aid))
    return Page(page.number,result["id"],tuple(docs))
