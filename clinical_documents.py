"""Five fictional clinical examination PDFs for FiveM RP, not medical records.

All results are predetermined game scenarios, not diagnostic calculations.
Templates preserve the approved static vector artwork and labels.
"""
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from io import BytesIO
import json
import fitz
from PIL import Image
from specialty_fonts import STYLES,font_path,signature_options
from discord_documents import MAX_PDF_BYTES

ASSETS=Path(__file__).resolve().parent/"assets"/"pdf"
MAPS=json.loads((ASSETS/"clinical_fields.json").read_text(encoding="utf-8"))
TZ=ZoneInfo("America/Sao_Paulo")
TITLES={"blood":"Exame de Sangue","urine":"Exame de Urina","amniocentesis":"Amniocentese","toxoplasmosis":"Toxoplasmose","dna":"Teste de DNA"}
REQUIRED_FIELDS={
 "blood":"nome id nascimento data_coleta serie_vermelha serie_branca serie_plaquetaria",
 "urine":"nome id nascimento data_coleta resultado",
 "amniocentesis":"nome id nome_pai id_pai idade_gestacional data_coleta sexo_fetal resultado",
 "toxoplasmosis":"nome id nascimento material data_coleta resultado",
 "dna":"nome_pai id_pai nome_mae id_mae nome id nascimento material data_coleta resultado",
}
STATUS=("NORMAL","ALTERADO")
BLOOD_TYPES=frozenset(a+" "+b for a in ("A","B","AB","O") for b in ("+","-"))
BINARY=("POSITIVO","NEGATIVO")
TOXO=("SUSCETÍVEL","IMUNIDADE PREGRESSA","INFECÇÃO AGUDA/RECENTE")
ALTERATIONS=("13","18","21","Sexuais")
GREEN=0x18784e
RED=0xa43c35
INK=0x173140

def validate_fields(key,values,actor=None):
    if key not in REQUIRED_FIELDS or not isinstance(values,dict):raise ValueError("Exame inválido.")
    if actor is not None and actor.get("access")!="admin":raise PermissionError("Exame exclusivo do cargo AdministrativoHP.")
    v={}
    for field in (REQUIRED_FIELDS[key]+" medico_nome medico_fonte").split():
        val=values.get(field)
        if not isinstance(val,str) or not val.strip() or len(val.strip())>120:raise ValueError("Preencha todos os campos obrigatórios do exame.")
        v[field]=" ".join(val.split())
    if v["medico_fonte"] not in STYLES:raise ValueError("Fonte de assinatura inválida.")
    if actor is not None and v["medico_fonte"] not in signature_options("admin",actor.get("signature_roles",[])):
        raise PermissionError("Fonte de assinatura não autorizada para seu cargo.")
    for field in ("nascimento","data_coleta"):
        if field in v:
            try:dt=datetime.strptime(v[field],"%Y-%m-%d")
            except ValueError:raise ValueError("Data inválida.") from None
            v[field]=dt.strftime("%d/%m/%Y")
    if key=="blood":
        blood=values.get("tipo_sanguineo")
        if blood not in BLOOD_TYPES:raise ValueError("Selecione o tipo sanguíneo.")
        v["tipo_sanguineo"]=blood
        if any(v[f] not in STATUS for f in ("serie_vermelha","serie_branca","serie_plaquetaria")):raise ValueError("Selecione os resultados das três séries.")
    elif key in ("urine","dna"):
        if v["resultado"] not in BINARY:raise ValueError("Selecione o resultado do exame.")
    elif key=="amniocentesis":
        if v["resultado"] not in STATUS or v["sexo_fetal"] not in ("Feminino","Masculino"):raise ValueError("Selecione o resultado e o sexo fetal.")
        if v["resultado"]=="ALTERADO":
            if values.get("alteracao") not in ALTERATIONS:raise ValueError("Informe a alteração do exame.")
            v["alteracao"]=values["alteracao"]
        obs=values.get("observacoes","")
        if not isinstance(obs,str) or len(obs.strip())>125:raise ValueError("Observações: máximo de 125 caracteres.")
        v["observacoes"]=" ".join(obs.split())
    elif key=="toxoplasmosis":
        if v["resultado"] not in TOXO:raise ValueError("Selecione uma situação do exame.")
    return v

def game_results(key,v):
    """Return text and optional color overrides for the selected RP scenario."""
    vals=dict(v);colors={}
    def flag(field,altered):colors[field]=RED if altered else GREEN
    if key=="blood":
        vals["tipagem_display"]="[ "+v["tipo_sanguineo"]+" ]"
        r,w,p=(v[f]=="ALTERADO" for f in ("serie_vermelha","serie_branca","serie_plaquetaria"))
        vals.update(rbc="3,50" if r else "4,65",hgb="10,5" if r else "13,8",
                    hct="32,0" if r else "41,0",wbc="12.500" if w else "7.800",
                    platelets="120.000" if p else "265.000")
        for f,b in (("serie_vermelha",r),("serie_branca",w),("serie_plaquetaria",p)):flag(f,b)
        for f,b in (("rbc",r),("hgb",r),("hct",r),("wbc",w),("platelets",p)):colors[f]=RED if b else INK
    elif key=="urine":
        positive=v["resultado"]=="POSITIVO"
        vals.update(result=v["resultado"],result_table="POSITIVO (Reagente)" if positive else "NEGATIVO (Não Reagente)",result_detail="(Reagente)" if positive else "(Não Reagente)")
        for f in ("result","result_table","result_detail"):flag(f,not positive)
    elif key=="amniocentesis":
        altered=v["resultado"]=="ALTERADO"
        chosen=v.get("alteracao")
        sex="XX" if v["sexo_fetal"]=="Feminino" else "XY"
        vals.update(result=v["resultado"],karyotype=(
            "Alteração sexual (RP)" if chosen=="Sexuais" else f"47,{sex},+{chosen}" if altered else f"46,{sex}"
        ),conclusion=v["observacoes"] or (
           "Alteração em cromossomos sexuais (RP)." if chosen=="Sexuais" else f"Alteração no cromossomo {chosen} (RP)." if altered else "Sem alterações cromossômicas na simulação de RP."
        ))
        for n in (13,18,21):
            f=f"chr_{n}";a=chosen==str(n)
            vals[f]="Alteração identificada" if a else "Sem alterações";flag(f,a)
        for f in ("result","conclusion","karyotype"):flag(f,altered)
    elif key=="toxoplasmosis":
        situation=v["resultado"]
        igg=situation!="SUSCETÍVEL";igm=situation=="INFECÇÃO AGUDA/RECENTE"
        vals.update(igg_value="25,0 UI/mL" if igg else "0,50 UI/mL",igm_value="2,30" if igm else "0,30",
                    igg_result="REAGENTE" if igg else "NÃO REAGENTE",igm_result="REAGENTE" if igm else "NÃO REAGENTE",
                    conclusion=situation)
        flag("conclusion",igm)
    elif key=="dna":
        positive=v["resultado"]=="POSITIVO"
        vals.update(result=v["resultado"],father_probability="99,99%" if positive else "00,00%",
                    conclusion="Paternidade confirmada (RP)" if positive else "Paternidade não confirmada (RP)",
                    father_1="15 / 17" if positive else "12 / 14",
                    father_2="11 / 14" if positive else "10 / 12",
                    father_3="16 / 19" if positive else "15 / 16",
                    shared_1="15" if positive else "—",shared_2="11" if positive else "—",shared_3="19" if positive else "—")
        for f in ("result","father_probability","conclusion","shared_1","shared_2","shared_3"):flag(f,not positive)
    return vals,colors

def rgb(i):return tuple(((i>>n)&255)/255 for n in (16,8,0))

def render_clinical(key,values,actor=None,issued=None):
    v=validate_fields(key,values,actor)
    vals,colors=game_results(key,v)
    now=(issued or datetime.now(TZ)).astimezone(TZ)
    vals.update(signature=v["medico_nome"],issued=now.strftime("Emitido em %d/%m/%Y às %H:%M - horário de Brasília"))
    with fitz.open(ASSETS/"templates"/(key+".pdf")) as doc:
        page=doc[0];fonts={}
        for slot in MAPS[key]:
            f=slot["field"];value=vals.get(f)
            if value is None:raise ValueError("Campo do exame não configurado.")
            style=STYLES[v["medico_fonte"]] if f=="signature" else {"I":"italic","B":"bold","R":"regular"}[slot["font"]]
            if style not in fonts:
                path=font_path(style);name="hp"+style.replace("_","")
                page.insert_font(fontname=name,fontfile=str(path));fonts[style]=(name,fitz.Font(fontfile=str(path)))
            name,font=fonts[style]
            if any(not font.has_glyph(ord(c)) for c in value if not c.isspace()):raise ValueError("Um campo contém caracteres não suportados pela fonte.")
            size=min(slot["size"],slot["width"]/max(.01,font.text_length(value,fontsize=1)))
            if size<4.8:raise ValueError("Um campo contém texto longo demais para o documento.")
            tw=font.text_length(value,fontsize=size)
            x=slot["x"]-(tw/2 if slot["align"]=="center" else tw if slot["align"]=="right" else 0)
            y=slot["y"]-(2 if f=="signature" and style.startswith("role_") else 0)
            col=rgb(colors.get(f,int(slot["color"].lstrip("#"),16)))
            page.insert_text((x,y),value,fontsize=size,fontname=name,color=col,overlay=True)
            if f=="signature":
                # Use the existing institutional stamp, never a substitute logo.
                im=Image.open(ASSETS/"stamps"/"hospital.png").convert("RGBA")
                im=im.crop(im.getbbox());im.thumbnail((600,600),Image.Resampling.LANCZOS)
                im=im.rotate(45,Image.Resampling.BICUBIC,expand=True)
                b=BytesIO();im.save(b,format="PNG")
                w=53;h=w*im.height/im.width
                cx=min(x+tw+10,slot["x"]+slot["width"]/2+9)
                cy=slot["y"]-17
                page.insert_image(fitz.Rect(cx-w/2,cy-h/2,cx+w/2,cy+h/2),stream=b.getvalue(),overlay=True)
        doc.set_metadata({"title":"Hospital do Sul OASIS — "+TITLES[key],"subject":"Documento de simulação FiveM Roleplay, sem validade clínica","author":"Hospital do Sul OASIS"})
        doc.subset_fonts()
        pdf=doc.tobytes(garbage=4,deflate=True)
        if len(pdf)>MAX_PDF_BYTES:raise ValueError("Exame excede o limite de envio.")
        return pdf
