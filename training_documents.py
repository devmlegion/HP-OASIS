"""Certificate overlays for the approved fictional RP courses."""
from datetime import datetime
from pathlib import Path
import hashlib
import math
import fitz
from specialty_fonts import STYLES,font_path,course_fonts
from discord_documents import MAX_PDF_BYTES

TEMPLATES=Path(__file__).resolve().parent/"assets"/"pdf"/"templates"
COURSES={"trainingAero":"Formação de Aeromédico","trainingSoc":"Formação de Socorrista","trainingGam":"Formação no GAM"}

def gam_template_ready():
    path=TEMPLATES/"trainingGam.pdf"
    return path.is_file() and path.stat().st_size<MAX_PDF_BYTES

def validate_fields(key,values,actor):
    if key not in COURSES or not isinstance(values,dict):raise ValueError("Curso inválido.")
    choices=course_fonts(key,actor.get("signature_roles",[]))
    if key=="trainingGam" and not gam_template_ready():raise ValueError("Timbrado do GAM ainda indisponível.")
    cleaned={}
    for field,limit in (("nome",110),("id",40),("medico_nome",100),("medico_fonte",60),("resultado",15)):
        v=values.get(field)
        if not isinstance(v,str) or not v.strip() or len(v.strip())>limit:
            raise ValueError("Preencha os dados obrigatórios do curso.")
        cleaned[field]=" ".join(v.split())
    if cleaned["medico_fonte"] not in choices:raise PermissionError("Fonte não autorizada para este curso.")
    if cleaned["resultado"] not in ("APROVADO","REPROVADO"):raise ValueError("Selecione o resultado.")
    if cleaned["resultado"]=="REPROVADO":
        notice=values.get("parecer")
        if not isinstance(notice,str) or not notice.strip() or len(notice.strip())>500:raise ValueError("Informe o parecer da reprovação (até 500 caracteres).")
        cleaned["parecer"]=" ".join(notice.split())
    return cleaned

def place_text(page,value,style,x,y,width,size,color,*,signature_stroke=False,actual_text=False):
    path=font_path(style)
    font=fitz.Font(fontfile=str(path))
    if any(not font.has_glyph(ord(c)) for c in value if not c.isspace()):raise ValueError("O nome contém caracteres não suportados pela fonte.")
    size=min(size,width/max(font.text_length(value,fontsize=1),.01))
    if size<8:raise ValueError("Nome longo demais para o certificado.")
    fontname="hp"+style.replace("_","")
    page.insert_font(fontname=fontname,fontfile=str(path))
    # PyMuPDF scales border_width by font size: preserve the approved
    # absolute 0.14 pt vector outline, rather than an oversized fake bold.
    options={"fill":color,"render_mode":2,"border_width":.14/size} if signature_stroke else {}
    contents_before=set(page.get_contents()) if actual_text else set()
    page.insert_text((x-font.text_length(value,fontsize=size)/2,y),value,fontname=fontname,fontsize=size,color=color,overlay=True,**options)
    if actual_text:
        # Decorative fonts may map plain letters to accented Unicode aliases.
        # Preserve the exact accessible/copyable name without changing glyphs.
        added=set(page.get_contents())-contents_before
        if len(added)!=1:raise ValueError("Assinatura não confirmada.")
        xref=added.pop()
        doc=page.parent
        actual=("FEFF"+value.encode("utf-16-be").hex()).upper().encode("ascii")
        doc.update_stream(xref,b"/Span << /ActualText <"+actual+b"> >> BDC\n"+doc.xref_stream(xref)+b"\nEMC\n")

def render_certificate(key,values,actor):
    values=validate_fields(key,values,actor)
    if values["resultado"]!="APROVADO":raise ValueError("O certificado é exclusivo para alunos aprovados.")
    with fitz.open(TEMPLATES/(key+".pdf")) as doc:
        page=doc[0]
        def text(value, style, x, y, width, size, color):
            place_text(page,value,style,x,y,width,size,color)
        if key=="trainingGam":
            text(values["nome"],"bold",297.64,190,300,22,(.09,.16,.24))
            text(values["medico_nome"],STYLES[values["medico_fonte"]],171.74,335,155,25,(0,0,0))
        else:
            text(values["nome"],"bold",297.64,190,300,22,(.09,.16,.24))
            text(values["medico_nome"],STYLES[values["medico_fonte"]],161,335,145,25,(0,0,0))
        doc.set_metadata({"title":"Hospital do Sul — "+COURSES[key],"subject":"Certificado fictício para FiveM Roleplay","author":"Hospital do Sul OASIS"})
        doc.subset_fonts()
        pdf=doc.tobytes(garbage=4,deflate=True)
        if len(pdf)>MAX_PDF_BYTES:raise ValueError("Certificado excede o limite de envio.")
        return pdf


# Exact 16:9 official artwork supplied for the five specializations.
# No operational certificate is used as a substitute.
_SPECIALIZATION_16_9={
    "page_size":(595.2756,334.8425),
    "student":(297.64,181.5,320,22),
    "supervisor":(211.1,280.1,132,22),
}
# Institutional responsibility is fixed by certificate, not by the person
# approving the examination, by the browser, or by the issuing supervisor.
SPECIALIZATION_DIRECTION={
    "trainingAnestesiologia":("Maske Legion","diretor"),
    "trainingCirurgia":("Maske Legion","diretor"),
    "trainingPsicologia":("Maske Legion","diretor"),
    "trainingObstetricia":("Yasmin Legion","diretora"),
    "trainingPediatria":("Yasmin Legion","diretora"),
}
SPECIALIZATION_LAYOUTS={
    "trainingAnestesiologia":{**_SPECIALIZATION_16_9,"sha256":"f4b48500d94d85369a6d238b4cf3723bf85b72d8cd7adf8ecbe036f2654127e3","delivery_sha256":"5ec2a38c969ce00a97fb5939a6b3b9181fb0f197386b18b7c8e6cce407b08d18"},
    "trainingCirurgia":{**_SPECIALIZATION_16_9,"sha256":"826d62d60a6fc0007b1c4647f19e310c4c12978d8155b526e694a6d339ed7af6","delivery_sha256":"897412f315585f375eb43347655acac6c271fe94839988485c1ae1f0d24bb291"},
    "trainingObstetricia":{**_SPECIALIZATION_16_9,"sha256":"79892725894c7fcfc2ed37e62dc9e98510aabee1f244fd54574941999a5d690e","delivery_sha256":"1373f7727eabfe5cfad3524d96d2f63b230c7a9a9c1e1ed3b5b1a3df52666add"},
    "trainingPediatria":{**_SPECIALIZATION_16_9,"sha256":"92b49a07f1b0afe442e0ac01f5f7d66f1092f7ff2481ab36dc5ba76c6adb48b9","delivery_sha256":"a6ee7a71332ea53dbc97225a5d3874de7bae417bf012892eb1eb390b6921e606"},
    "trainingPsicologia":{**_SPECIALIZATION_16_9,"sha256":"c7bbc65a6da8f25ea93bdeb638199247c4c44a3208aeb5fa851dc00766c09e10","delivery_sha256":"caba804ab783131e7be1ab418e9c7c55ec22c0202c69d1437a29de679144b1b2"},
}
SPECIALIZATION_FONTS=frozenset(name for name in STYLES if STYLES[name].startswith("role_")
                               and name not in {"Allison","Oooh Baby","Qwigley","WindSong","Mrs Saint Delafield","Mea Culpa"}) | {"Manuscrita"}

def _verified_template_bytes(raw, layout):
    # Only reviewed template revisions are accepted. A separately verified
    # delivery copy may be pinned later, if its metadata changes during transfer.
    digest=hashlib.sha256(raw).hexdigest()
    return digest==layout["sha256"] or digest==layout.get("delivery_sha256")

def specialization_template_ready(key):
    layout=SPECIALIZATION_LAYOUTS.get(key)
    if not layout or key not in SPECIALIZATION_DIRECTION:return False
    path=TEMPLATES/(key+".pdf")
    try:
        if not path.is_file() or not 0<path.stat().st_size<=MAX_PDF_BYTES:return False
        raw=path.read_bytes()
        if not _verified_template_bytes(raw,layout):return False
        with fitz.open(stream=raw,filetype="pdf") as doc:
            if doc.needs_pass or len(doc)!=1:return False
            page=doc[0]
            if page.rotation or any(abs(a-b)>0.5 for a,b in zip((page.rect.width,page.rect.height),layout["page_size"],strict=True)):return False
            name,style=SPECIALIZATION_DIRECTION[key]
            label="Diretora" if style=="diretora" else "Diretor"
            text=page.get_text()
            # Designation and signature belong to the pinned, vector timbrado.
            # Reject old or unsigned artwork even if the file is readable.
            if text.count(name)!=1 or text.splitlines().count(label)!=1:
                return False
            if text.count("CERTIFICADO DE CONCLUSÃO")!=1 or text.count("Especialista Orientador")!=1:
                return False
            expected_font="astone" if style=="diretora" else "daenerys"
            if not any(expected_font in f[3].lower() for f in page.get_fonts()):
                return False
            for field in ("student","supervisor"):
                x,y,width,size=layout[field]
                if not all(math.isfinite(v) for v in (x,y,width,size)) or width<=0 or size<8 or x-width/2<0 or x+width/2>page.rect.width or not size<y<page.rect.height:return False
            return True
    except (OSError,ValueError,TypeError,KeyError,RuntimeError):return False

def render_specialization_certificate(key,values,title):
    """Only a pre-approved layout and immutable server-provided certificate fields."""
    if not specialization_template_ready(key):raise ValueError("Timbrado oficial ainda não aprovado.")
    clean={}
    for field,limit in (("nome",110),("id",40),("medico_nome",100),("medico_fonte",60)):
        value=values.get(field)
        if not isinstance(value,str) or not value.strip() or len(value.strip())>limit:
            raise ValueError("Dados do certificado inválidos.")
        clean[field]=" ".join(value.split())
    if clean["medico_fonte"] not in SPECIALIZATION_FONTS:raise PermissionError("Fonte não aprovada.")
    layout=SPECIALIZATION_LAYOUTS[key]
    raw=(TEMPLATES/(key+".pdf")).read_bytes()
    if not _verified_template_bytes(raw,layout):raise ValueError("Timbrado divergente.")
    with fitz.open(stream=raw,filetype="pdf") as doc:
        page=doc[0]
        place_text(page,clean["nome"],"bold",*layout["student"],(.09,.16,.24))
        place_text(page,clean["medico_nome"],STYLES[clean["medico_fonte"]],*layout["supervisor"],(0,0,0))
        # The institutional signature is already embedded as vector text in
        # the verified timbrado. Never sign a second time during emission.
        doc.set_metadata({"title":"Hospital do Sul — "+title,"subject":"Certificado fictício para FiveM Roleplay","author":"Hospital do Sul OASIS"})
        doc.subset_fonts()
        pdf=doc.tobytes(garbage=4,deflate=True)
    if not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:raise ValueError("Certificado inválido ou excede o limite de envio.")
    return pdf


def render_institutional_certificate(key,name):
    """Separate initial-recognition certificate; never represents a completed course."""
    from rh_specializations import SPECIALIZATIONS
    if not specialization_template_ready(key):raise ValueError("Timbrado oficial ainda não aprovado.")
    if not isinstance(name,str) or not 1<=len(name.strip())<=110:
        raise ValueError("Nome institucional inválido.")
    name=" ".join(name.split())
    code=next(code for code,(_,model,_) in SPECIALIZATIONS.items() if model==key)
    specialty={"psicologia":"Psicologia","cirurgia":"Cirurgia","anestesiologia":"Anestesiologia",
               "obstetricia":"Obstetrícia","pediatria":"Pediatria"}[code]
    _,beneficiary_role=SPECIALIZATION_DIRECTION[key]
    signer_role="diretora" if beneficiary_role=="diretor" else "diretor"
    signer="Yasmin Legion" if signer_role=="diretora" else "Maske Legion"
    raw=(TEMPLATES/(key+".pdf")).read_bytes()
    if not _verified_template_bytes(raw,SPECIALIZATION_LAYOUTS[key]):raise ValueError("Timbrado divergente.")
    with fitz.open(stream=raw,filetype="pdf") as doc:
        page=doc[0]
        # Remove all original completion text, both signature lines and the
        # original responsible director signature; retain the underlying artwork.
        for box in page.get_text("blocks"):
            if box[6]==0:page.add_redact_annot(fitz.Rect(box[:4]),fill=False,cross_out=False)
        page.add_redact_annot(fitz.Rect(130,250,465,305),fill=False,cross_out=False)
        page.apply_redactions(images=0,graphics=2,text=0)
        if page.get_text().strip() or len(page.get_drawings())!=1 or not page.get_images():
            raise ValueError("Não foi possível preservar o timbrado institucional.")
        x=page.rect.width/2;color=(.09,.16,.24)
        # The approved origin font is bundled, so the Vercel runtime never
        # depends on fonts installed in its operating system.
        title_path=font_path("NotoSerifDisplay-Bold")
        title_font=fitz.Font(fontfile=str(title_path))
        page.insert_font(fontname="hpInstitutionTitle",fontfile=str(title_path))
        for title,baseline in (("CERTIFICADO DE",86),
                               ("HABILITAÇÃO INSTITUCIONAL",128)):
            size=19
            page.insert_text((x-title_font.text_length(title,fontsize=size)/2,baseline),
                             title,fontname="hpInstitutionTitle",fontsize=size,
                             color=color,overlay=True)
        place_text(page,"O Hospital do Sul reconhece a habilitação institucional de","regular",x,149.5,390,11.5,color)
        place_text(page,name,"bold",*SPECIALIZATION_LAYOUTS[key]["student"],color)
        place_text(page,"para exercer as atribuições de Médico Especialista em "+specialty+",","regular",x,207,430,11.5,color)
        place_text(page,"conforme reconhecimento formal da Direção.","regular",x,223,390,11.5,color)
        page.draw_line((x-85,287.26),(x+85,287.26),color=(.22,.29,.35),width=.55)
        place_text(page,signer,signer_role,x,280,160,17 if signer_role=="diretora" else 24,(0,0,0),signature_stroke=(signer_role=="diretor"),actual_text=True)
        place_text(page,"Diretora" if signer_role=="diretora" else "Diretor","regular",x,300,140,9,color)
        doc.set_metadata({"title":"Hospital do Sul — Habilitação Institucional em "+specialty,
                          "subject":"Reconhecimento institucional fictício — Hospital do Sul OASIS","author":"Hospital do Sul OASIS"})
        doc.subset_fonts()
        pdf=doc.tobytes(garbage=4,deflate=True)
    if not pdf.startswith(b"%PDF-") or len(pdf)>MAX_PDF_BYTES:raise ValueError("Certificado inválido.")
    return pdf
