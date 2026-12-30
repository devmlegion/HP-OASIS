"""Local vector PDF renderer for HP-OASIS (FiveM RP). No database or credentials."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from io import BytesIO
import json
import fitz
from PIL import Image
from specialty_fonts import STYLES,font_path

ASSETS = Path(__file__).resolve().parent / "assets" / "pdf"
MAPS = json.loads((ASSETS / "fields.json").read_text(encoding="utf-8"))
SECOND = {"adoption", "apprentice", "birth", "vaccination"}
TZ = ZoneInfo("America/Sao_Paulo")

def display_date(value):
    value = str(value or "")
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return value

def color(value):
    return tuple(((value >> n) & 255) / 255 for n in (16, 8, 0))

def render_document(key, values, second=False, issued=None, reissued=None):
    if key not in MAPS or (second and key not in SECOND):
        raise ValueError("Documento ou segunda via não disponível.")
    if not isinstance(values, dict):
        raise ValueError("Dados inválidos.")
    values = {name: str(value or "").strip() for name, value in values.items() if isinstance(value,(str,int,float))}
    if not values.get("medico_nome"):
        raise ValueError("Informe o profissional responsável.")
    if values.get("medico_fonte") not in STYLES:
        raise ValueError("Escolha uma fonte para a assinatura.")
    now = issued.astimezone(TZ) if issued else datetime.now(TZ)
    issued_text = now.strftime("%d/%m/%Y às %H:%M")
    values["issued"] = ("Emitido em " if key == "vaccination" else "") + issued_text
    if second and reissued:
        values["issued"] = "Emissão original: " + issued_text + "  |  2ª via: " + reissued.astimezone(TZ).strftime("%d/%m/%Y às %H:%M")
    values["validity"] = "Validade: 15 dias • Até " + (now + timedelta(days=15)).strftime("%d/%m/%Y às %H:%M")
    values["observacoes"] = values.get("observacoes","")[:50]
    for field in ("idade","idade_mae","idade_pai"):
        if values.get(field): values[field] += " anos"
    for field in list(values):
        if "nascimento" in field and field!="hora_nascimento" or "data_" in field or field.endswith("_data") or field == "previsao_parto":
            values[field] = display_date(values[field])
        if field.startswith("vacina_obs_"): values[field]=values[field][:25]
    if key=="pregnancyTest" and values.get("resultado") not in ("POSITIVO","NEGATIVO"):
        raise ValueError("Resultado inválido.")
    m = MAPS[key]
    with fitz.open(ASSETS / "templates" / f"{key}{'-second' if second else ''}.pdf") as doc:
        page = doc[0]
        font_objects={}
        def get_font(style):
            if style not in font_objects:
                path=font_path(style)
                fn="hp"+style.replace("_","")
                page.insert_font(fontname=fn,fontfile=str(path))
                font_objects[style]=(fn,fitz.Font(fontfile=str(path)))
            return font_objects[style]
        def text(v,x,y,size,w,style="italic",align="left",rgb=0x181d25):
            if not v: return x
            v=str(v).replace("\n"," ").replace("\r"," ")
            fn,font=get_font(style)
            size=min(size,w/max(font.text_length(v,fontsize=1),.01))
            if size < 4: raise ValueError("Um campo contém texto longo demais para o documento.")
            tw=font.text_length(v,fontsize=size)
            left=x-tw/2 if align=="center" else x
            if second and rgb not in (0x16803d,0xb91c1c):
                g=round(.299*((rgb>>16)&255)+.587*((rgb>>8)&255)+.114*(rgb&255));rgb=g*0x010101
            page.insert_text((left,y),v,fontname=fn,fontsize=size,color=color(rgb),fill=color(rgb),render_mode=2 if style in ("cursiva","diretor") else 0,border_width=.012 if style in ("cursiva","diretor") else .05,overlay=True)
            return left+tw
        def stamp(name,cx,cy,width,angle=30):
            im=Image.open(ASSETS/"stamps"/f"{name}.png").convert("RGBA")
            # More than 900 dpi at the printed stamp size; preserve the source asset,
            # but avoid embedding millions of unnecessary pixels in each PDF.
            max_pixels=800 if name=="second" else 600
            im.thumbnail((max_pixels,max_pixels),Image.Resampling.LANCZOS)
            rotated=im.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
            ratio=width/im.width; w,h=rotated.width*ratio,rotated.height*ratio
            buf=BytesIO();rotated.save(buf,format="PNG")
            page.insert_image(fitz.Rect(cx-w/2,cy-h/2,cx+w/2,cy+h/2),stream=buf.getvalue(),overlay=True)
        for field, f in m["fields"].items():
            value=values.get(field,"");style=f["font"];rgb=f["color"]
            if key=="vaccination" and field in ("tipo_sanguineo","alergias") and value:value="[ "+value+" ]"
            if field.startswith("vacina_medico_"):
                idx=field.split("_")[-1];style=STYLES.get(values.get("vacina_fonte_"+idx), "manuscrita");rgb=0
            if field=="resultado" or field.startswith("gest_exame_resultado_"):
                if value in ("POSITIVO","NEGATIVO"):
                    rgb=0x16803d if value=="POSITIVO" else 0xb91c1c;style="boldItalic"
            width=min(page.rect.width-70, f["maxWidth"]+150) if second and reissued and field=="issued" else f["maxWidth"]
            text(value,f["x"],f["y"],f["size"],width,style,f["align"],rgb)
        if "procedure_choices" in m:
            procedure=values.get("procedimento")
            if procedure not in m["procedure_choices"]:
                raise ValueError("Selecione um procedimento cirúrgico válido.")
            x0,y0,x1,y1=m["procedure_choices"][procedure]
            # Draw the X inside the original vector checkbox, leaving artwork intact.
            pad=1.05
            for a,b in (((x0+pad,y0+pad),(x1-pad,y1-pad)),((x0+pad,y1-pad),(x1-pad,y0+pad))):
                page.draw_line(a,b,color=color(0x101820),width=.8,overlay=True)
        if "paragraph" in m:
            accepted = values.get("parecer")
            options=("APTOS","INAPTOS") if key=="adoption" else ("APTO","INAPTO")
            if accepted not in options: raise ValueError("Informe o parecer do laudo.")
            positive=accepted==options[0]
            para=m["paragraph"]
            lines=para["lines"] if positive or key=="pre_cirurgica" else [
                "Após avaliação, o profissional responsável registrou o parecer",
                f"{accepted} para a finalidade indicada neste laudo.",
                "Consulte as observações clínicas para informações complementares."
            ]
            for line,y in zip(lines,para["ys"]):text(line,para["x"],y,para["size"],para["width"],"regular")
            for i,choice in enumerate(m["choices"]):
                line=choice["text"]
                if (i==0 and positive) or (i==1 and not positive):line=line.replace("[   ]","[ X ]")
                text(line,choice["x"],choice["y"],choice["size"],choice.get("maxWidth",211),choice.get("font","bold"))
        sign=m["signature"]
        if sign.get("addLine"):
            page.draw_line((sign["x"]-sign["width"]/2,sign["y"]),(sign["x"]+sign["width"]/2,sign["y"]),color=color(0x193f5b),width=.65)
            text("MÉDICO/ENFERMEIRO RESPONSÁVEL",sign["x"],sign["y"]+10,8,sign["width"]+50,"regular","center",0x193f5b)
        signature_style=STYLES[values["medico_fonte"]]
        signature_y=sign["y"]
        signature_size=sign["size"]
        if signature_style=="diretora":
            # Astone has long decorative descenders; keep the signature above the role label.
            signature_size*=.78
            signature_y-=signature_size*.60
        end=text(values["medico_nome"],sign["x"],signature_y,signature_size,sign["width"],signature_style,"center",0)
        stamp("hospital",min(end-1,sign["x"]+sign["width"]/2-5),sign["y"]-sign["stamp"]*.40,sign["stamp"])
        if second:
            positions={"adoption":(45,47,65),"apprentice":(45,47,65),"birth":(68,476,65),"vaccination":(58,525,76)}
            stamp("second",*positions[key])
        doc.set_metadata({"title":"Hospital do Sul OASIS — "+key+(" — 2ª via" if second else ""), "author":"Hospital do Sul OASIS", "subject":"Documento fictício para FiveM Roleplay"})
        return doc.tobytes(garbage=4,deflate=True)

def render_selected(key,values,second=False,issued=None):
    """Return each separate PDF, including the optional prenatal card."""
    if key=="prenatal":
        choice=values.get("ultrassom")
        if choice not in ("3 meses","6 meses","Sem ultrassonografia"): raise ValueError("Escolha a ultrassonografia ou a carteirinha.")
        docs=[]
        if choice in ("3 meses","6 meses"):
            k="ultra3" if choice=="3 meses" else "ultra6"
            docs.append((k,render_document(k,values,False,issued)))
        if values.get("carteirinha_gestante")=="Sim":
            docs.append(("gestante",render_document("gestante",values,False,issued)))
        if not docs:raise ValueError("Selecione um documento de pré-natal.")
        return docs
    return [(key,render_document(key,values,second,issued))]
