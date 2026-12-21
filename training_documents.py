"""Certificate overlays for the approved fictional RP courses."""
from datetime import datetime
from pathlib import Path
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

def render_certificate(key,values,actor):
    values=validate_fields(key,values,actor)
    if values["resultado"]!="APROVADO":raise ValueError("O certificado é exclusivo para alunos aprovados.")
    with fitz.open(TEMPLATES/(key+".pdf")) as doc:
        page=doc[0]
        def text(value, style, x, y, width, size, color):
            path=font_path(style)
            font=fitz.Font(fontfile=str(path))
            if any(not font.has_glyph(ord(c)) for c in value if not c.isspace()):raise ValueError("O nome contém caracteres não suportados pela fonte.")
            size=min(size,width/max(font.text_length(value,fontsize=1),.01))
            if size<8:raise ValueError("Nome longo demais para o certificado.")
            fontname="hp"+style.replace("_","")
            page.insert_font(fontname=fontname,fontfile=str(path))
            page.insert_text((x-font.text_length(value,fontsize=size)/2,y),value,fontname=fontname,fontsize=size,color=color,overlay=True)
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
