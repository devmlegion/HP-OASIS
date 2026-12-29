"""Official in-game CMO identification, independent of professional certificates."""
from pathlib import Path
from datetime import date
import fitz
from specialty_fonts import STYLES,font_path
from training_documents import place_text

ROOT=Path(__file__).resolve().parent/"assets"/"pdf"
TEMPLATE=ROOT/"templates"/"identificacaoCMO.pdf"
FONTS={"Allura":"allura/Allura-Regular.ttf","Alex Brush":"alexbrush/AlexBrush-Regular.ttf",
       "Great Vibes":"greatvibes/GreatVibes-Regular.ttf","Italianno":"italianno/Italianno-Regular.ttf",
       "Parisienne":"parisienne/Parisienne-Regular.ttf","Sacramento":"sacramento/Sacramento-Regular.ttf"}
EXCLUSIVE={"Diretor","Diretora","WindSong","Oooh Baby","Mrs Saint Delafield","Allison"}

def font_file(name):
    if name in FONTS:return ROOT/"fonts"/"cmo"/FONTS[name]
    if name in EXCLUSIVE and name in STYLES:return font_path(STYLES[name])
    raise ValueError("Fonte de identificação inválida.")

def render_identification(row):
    name=row["nome"];city=str(row["id_cidade"]);registration=row["registro"]
    if not name or len(name)>110 or not city.isdigit() or not 1<=int(city)<=99999 or registration!="CMO - OASIS"+str(int(city)).zfill(5):
        raise ValueError("Identificação funcional inválida.")
    admission=date.fromisoformat(row["data_admissao"]).strftime("%d/%m/%Y")
    # Render the exact approved card dimensions and preserve original artwork.
    with fitz.open(TEMPLATE) as doc:
        p=doc[0];w=p.rect.width;h=p.rect.height
        def position(x,y):return (w*x/896,h*y/504)
        ink=(.035,.12,.22)
        def centered(value,style,x,y,width,size):
            cx,cy=position(x,y)
            path=font_path(style);ft=fitz.Font(fontfile=str(path))
            size=min(size*w/896,width*w/896/max(ft.text_length(value,fontsize=1),.01))
            if size<3:raise ValueError("Nome longo demais para a identificação.")
            fn="hpCMO"+style;p.insert_font(fontname=fn,fontfile=str(path))
            p.insert_text((cx-ft.text_length(value,fontsize=size)/2,cy),value,fontsize=size,fontname=fn,color=ink)
        def left(value,style,x,y,width,size):
            path=font_path(style);ft=fitz.Font(fontfile=str(path));cx,cy=position(x,y)
            size=min(size*w/896,width*w/896/max(ft.text_length(value,fontsize=1),.01))
            if size<3:raise ValueError("Nome longo demais para a identificação.")
            fn="hpCMO"+style;p.insert_font(fontname=fn,fontfile=str(path))
            p.insert_text((cx,cy),value,fontsize=size,fontname=fn,color=ink)
        centered(registration,"bold",743,152,205,20)
        left(name,"bold",94,244,560,23)
        left(city,"bold",55,277,290,20)
        left(admission,"bold",230,355,340,21)
        path=font_file(row["fonte"])
        if not path.is_file():raise ValueError("Fonte oficial da identificação indisponível.")
        f=fitz.Font(fontfile=str(path));fn="hpCMOPortador";p.insert_font(fontname=fn,fontfile=str(path))
        x,y=position(267,451);size=min((27 if row["fonte"]=="Diretora" else 40)*w/896,390*w/896/max(f.text_length(name,fontsize=1),.01))
        if size<3:raise ValueError("Assinatura muito longa.")
        signature_options={"color":(0,0,0),"fill":(0,0,0),"render_mode":2 if row["fonte"]=="Diretor" else 0,"border_width":.022 if row["fonte"]=="Diretor" else .06}
        # Measure visible ink, not the font's nominal descender (some cursive
        # fonts have very large or inaccurate metrics). Align to the printed line.
        with fitz.open() as measure:
            m=measure.new_page(width=150,height=70)
            m.insert_font(fontname=fn,fontfile=str(path))
            m.insert_text((10,35),name,fontname=fn,fontsize=size,**signature_options)
            ink_pix=m.get_pixmap(matrix=fitz.Matrix(6,6),colorspace=fitz.csGRAY,alpha=True)
            alpha=ink_pix.samples[1::2]
            bottom=max((i//ink_pix.width for i,v in enumerate(alpha) if v>16),default=-1)
            if bottom<0:raise ValueError("Assinatura inválida.")
            ink_bottom=(bottom+1)/6-35
        # Let natural descenders cross the writing guide, without
        # reaching the italic caption just below.
        y=position(267,459)[1]+.30-ink_bottom+min(1.8,max(0,ink_bottom))
        p.insert_text((x-f.text_length(name,fontsize=size)/2,y),name,fontname=fn,fontsize=size,overlay=True,**signature_options)
        doc.set_metadata({"title":"Hospital do Sul — Identificação Médica / CMO","subject":"Identificação funcional fictícia — OASIS Roleplay","author":"Hospital do Sul OASIS"})
        doc.subset_fonts()
        png=p.get_pixmap(matrix=fitz.Matrix(5.5,5.5),alpha=False).tobytes("png")
        return doc.tobytes(garbage=4,deflate=True),png
