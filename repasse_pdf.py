"""Vector 100 x 210 mm roleplay finance receipt; original transparent assets."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from io import BytesIO
import fitz
from PIL import Image
from zoneinfo import ZoneInfo

ASSETS=Path(__file__).parent/"assets"/"pdf"
TZ=ZoneInfo("America/Sao_Paulo")
S=100*72/25.4/320
BLUE=0x143e65; GOLD=0xc6a34b; INK=0x243f56; GRAY=0x566777
def rgb(n):return tuple(((n>>i)&255)/255 for i in (16,8,0))
def money(value):return "R$ "+f"{Decimal(str(value)):,.2f}".replace(",","_").replace(".",",").replace("_",".")
def date(value):return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(TZ).strftime("%d/%m/%Y - %H:%M:%S")
def number(row):return f"HPOASIS-REP-{int(row['numero_comprovante']):06d}"
def receipt_composition(row):
    """Read the immutable deposit snapshot; never use the current catalog rate."""
    def valid_money(value):
        if isinstance(value,bool):raise ValueError("Composição financeira inválida.")
        try:
            n=Decimal(str(value))
            if not n.is_finite() or n<0 or n!=n.quantize(Decimal("0.01")):raise ValueError("Composição financeira inválida.")
        except (InvalidOperation,TypeError):raise ValueError("Composição financeira inválida.") from None
        return n
    def valid_rate(value):
        if type(value) is not int or not 1<=value<=99:
            raise ValueError("Percentual do comprovante inválido.")
        return value
    rate=row.get("percentual_repasse")
    composition=row.get("composicao_repasse")
    gross=valid_money(row["valor_comercializado"])
    deposit=valid_money(row["valor_deposito"])
    # Records from the previous application predate these two columns; all were 30%.
    if "composicao_repasse" not in row and "percentual_repasse" not in row:
        return [(30,gross,deposit)]
    # A historical single-rate record can be rendered using its stored rate.
    if composition is None or composition==[]:
        return [(valid_rate(rate),gross,deposit)]
    if not isinstance(composition,list) or not 1<=len(composition)<=99:
        raise ValueError("Composição financeira inválida.")
    parts=[]
    for part in composition:
        if not isinstance(part,dict):raise ValueError("Composição financeira inválida.")
        parts.append((valid_rate(part["percentual"]),valid_money(part["valor_comercializado"]),valid_money(part["valor_repasse"])))
    if len({p[0] for p in parts})!=len(parts) or sum(p[1] for p in parts)!=gross or sum(p[2] for p in parts)!=deposit:
        raise ValueError("Composição do depósito inconsistente.")
    if (len(parts)==1 and rate!=parts[0][0]) or (len(parts)>1 and rate is not None):
        raise ValueError("Percentual do depósito inconsistente.")
    return sorted(parts)

def receipt_percentage_label(parts):
    return f"{parts[0][0]}%" if len(parts)==1 else "Percentuais variados"

def render_receipt(row,confirmed=False):
    if confirmed and row["status"]!="confirmado":raise ValueError("Depósito não confirmado.")
    composition=receipt_composition(row)
    with fitz.open() as doc:
        page=doc.new_page(width=320*S,height=672*S)
        fonts={}
        def font(name):
            if name not in fonts:
                filename={"regular":"regular.ttf","bold":"bold.ttf","Diretor":"Daenerys.ttf","Diretora":"Astone.otf"}[name]
                path=ASSETS/"fonts"/filename
                key="F"+str(len(fonts)); page.insert_font(fontname=key,fontfile=str(path))
                fonts[name]=(key,fitz.Font(fontfile=str(path)))
            return fonts[name]
        def text(value,x,y,size=10,col=INK,style="regular",align="left",width=234):
            value=" ".join(str(value).split())
            key,f=font(style)
            size=min(size,width/max(f.text_length(value,fontsize=1),.1))
            tw=f.text_length(value,fontsize=size)
            if align=="center":x-=tw/2
            elif align=="right":x-=tw
            page.insert_text((x*S,y*S),value,fontsize=size*S,fontname=key,color=rgb(col),fill=rgb(col),render_mode=2 if style=="Diretor" else 0,border_width=.018 if style=="Diretor" else .05)
            return x+tw
        def line(x,y,x2,y2,c=GOLD,w=1):page.draw_line((x*S,y*S),(x2*S,y2*S),color=rgb(c),width=w*S)
        def rect(x,y,x2,y2,c):page.draw_rect(fitz.Rect(x*S,y*S,x2*S,y2*S),color=None,fill=rgb(c))
        def picture(name,box,angle=0):
            path=ASSETS/"finance"/name
            if not path.exists():path=path.with_suffix(".webp")
            im=Image.open(path).convert("RGBA")
            im=im.crop(im.getbbox())
            if angle:im=im.rotate(angle,Image.Resampling.BICUBIC,expand=True)
            b=BytesIO();im.save(b,format="PNG")
            page.insert_image(fitz.Rect(*(v*S for v in box)),stream=b.getvalue(),keep_proportion=True)
        def frame():
            rect(0,0,320,8,BLUE);rect(0,9,320,12,GOLD);rect(0,660,320,663,GOLD);rect(0,664,320,672,BLUE)
            for x in (8,291):rect(x,19,x+21,653,0xeef3f8)
            line(29,19,29,653);line(291,19,291,653)
            for i,y in enumerate(range(48,595,91)):
                for x in (18.5,301.5):
                    if i%2==0:
                        line(x-6,y,x+6,y,0x7795b1,2);line(x,y-6,x,y+6,0x7795b1,2)
                    else:
                        page.draw_circle((x*S,y*S),8*S,color=rgb(GOLD),width=.8*S)
                        text("$",x,y+4,12,0xaf8c37,"bold","center",18)
            picture("HP-socorristas.png",(77,20,243,99))
            line(42,105,278,105,GOLD,1.5)
        frame()
        text("COMPROVANTE DE REPASSE",160,124,13.5,BLUE,"bold","center")
        text("Nº "+number(row),160,140,10,GRAY,"regular","center")
        line(42,151,278,151,0xdbe3eb)
        text("FUNCIONÁRIO",43,168,9,GRAY,"bold")
        text(row["funcionario_nome"],43,184,13,BLUE,"bold")
        text("Cargo: "+row["funcionario_cargo"],43,201,10,GRAY)
        text("Registro: "+date(row["solicitado_em"]),43,218,10,GRAY)
        if row.get("numero_comprovante_origem") is not None:
            text(f"Reapresentação de: HPOASIS-REP-{int(row['numero_comprovante_origem']):06d}",43,228,8,GRAY)
        line(42,231,278,231,0xdbe3eb)
        text("Valor comercializado",43,251);text(money(row["valor_comercializado"]),277,251,11,BLUE,"bold","right",118)
        if len(composition)==1:
            text("Percentual de repasse",43,273);text(receipt_percentage_label(composition),277,273,11,BLUE,"bold","right")
        elif len(composition)==2:
            # Keep the approved one-page receipt for the common two-rate case.
            for y,(rate,gross,repasse) in zip((267,281),composition):
                text(f"Repasse {rate}% de {money(gross)}",43,y,9,GRAY,"regular",width=143)
                text(money(repasse),277,y,10,BLUE,"bold","right",85)
        else:
            text("Percentual de repasse",43,267,9)
            text("Variados",277,267,10,BLUE,"bold","right",85)
            text("Detalhamento nas páginas seguintes",43,281,8,GRAY)

        rect(41,288,279,354,0xedf3f8)
        text("VALOR CONFIRMADO" if confirmed else "VALOR DECLARADO",160,307,9,BLUE,"bold","center")
        text(money(row["valor_deposito"]),160,337,27,BLUE,"bold","center")
        rect(41,367,279,403,0xeaf4ed if confirmed else 0xfff4da)
        text("DEPÓSITO CONFIRMADO" if confirmed else "AGUARDANDO CONFIRMAÇÃO",160,389,11,0x216c44 if confirmed else 0x966b18,"bold","center")
        if confirmed:
            text("CONFIRMADO POR",43,425,9,GRAY)
            text(row["responsavel_nome"]+" - "+row["responsavel_cargo"],43,443,12,BLUE,"bold")
            text(date(row["analisado_em"]),43,460,10,GRAY)
            end=text(row["responsavel_nome"],145,514,24,0,row["responsavel_cargo"],"center",162)
            line(65,519,255,519,GRAY,.8)
            cx=min(247,max(213,end+11))
            picture("CarimboHPSUL.png",(cx-34,469,cx+34,537),45)
            text("Direção do Hospital do Sul",160,550,9,GRAY,"regular","center")
            text("Prestação de contas conferida e baixada",160,573,9,GRAY,"regular","center")
            text("no controle financeiro institucional.",160,585,9,GRAY,"regular","center")
        else:
            page.draw_circle((160*S,463*S),25*S,fill=rgb(0xf4f6f8),color=rgb(0xa5b6c6),width=S)
            line(160,447,160,463,0x6c879f,2);line(160,463,171,470,0x6c879f,2)
            text("Pendente de conferência pela direção.",160,511,10,GRAY,"bold","center")
            for y,v in [(540,"Este documento registra a declaração"),(553,"de depósito realizada pelo funcionário,"),(566,"sujeita à confirmação da direção.")]:text(v,160,y,9,GRAY,"regular","center")
        def footer():
            line(42,602,278,602,GOLD,1.5)
            rect(41,610,279,652,BLUE)
            text("HOSPITAL DO SUL",160,625,11,0xffffff,"bold","center")
            text("CIDADE OASIS ROLEPLAY",160,637,8,0xe4c771,"bold","center")
            text("DEPARTAMENTO FINANCEIRO",160,647,8,0xffffff,"regular","center")
        footer()
        # Exceptionally many rates are listed on additional pages of the SAME receipt.
        # No totals or assignments are recomputed; every amount comes from its snapshot.
        if len(composition)>2:
            page_size=22
            detail_pages=(len(composition)+page_size-1)//page_size
            for n in range(detail_pages):
                page=doc.new_page(width=320*S,height=672*S)
                fonts.clear()
                frame()
                text("COMPOSIÇÃO DO REPASSE",160,124,13,BLUE,"bold","center")
                text("Nº "+number(row),160,140,10,GRAY,"regular","center")
                text(f"Detalhamento {n+1}/{detail_pages}",160,155,9,GRAY,"regular","center")
                line(42,165,278,165,0xdbe3eb)
                text("Percentual",43,181,8,GRAY,"bold",width=62)
                text("Comercializado",183,181,8,GRAY,"bold","right",82)
                text("Repasse",277,181,8,GRAY,"bold","right",87)
                for i,(rate,gross,repasse) in enumerate(composition[n*page_size:(n+1)*page_size]):
                    y=199+i*16
                    if i%2==0:rect(42,y-11,278,y+4,0xedf3f8)
                    text(f"{rate}%",43,y,10,BLUE,"bold",width=55)
                    text(money(gross),183,y,9,INK,"regular","right",82)
                    text(money(repasse),277,y,9,BLUE,"bold","right",87)
                line(42,557,278,557,0xdbe3eb)
                text("Total comercializado",43,572,9,GRAY)
                text(money(row["valor_comercializado"]),277,572,10,BLUE,"bold","right",112)
                text("Repasse total",43,586,9,GRAY)
                text(money(row["valor_deposito"]),277,586,10,BLUE,"bold","right",112)
                footer()
        return doc.tobytes(garbage=4,deflate=True)
