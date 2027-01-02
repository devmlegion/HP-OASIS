"""SIS-HPSUL: busca local, lista de intenções fechada e consultas de leitura.
O texto digitado nunca é usado como comando, URL, SQL ou identificação funcional.
"""
import re
import unicodedata
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

CATEGORIES = (
    "Navegação e funcionamento", "RH, hierarquia e progressão",
    "Cursos e especializações", "Certificados e segundas vias",
    "Atendimentos, consultas e documentos", "Vendas e repasses",
    "Permissões e regras institucionais",
)
FALLBACK = "Não encontrei uma resposta oficial cadastrada para essa pergunta. Consulte a Direção."
RESTRICTED = "Essa solicitação não faz parte das consultas autorizadas da assistente SIS-HPSUL."
UNAVAILABLE = "Não foi possível confirmar a informação atual. Consulte o módulo correspondente no SIS-HPSUL."
INPUT_ERROR = "Envie somente texto relacionado ao SIS-HPSUL, sem links, anexos ou códigos."
STOP = set("a o as os um uma de da do das dos em no na nos nas e ou para por com eu meu meus minha minhas me qual quais como quando onde que quem quanto quantos quantas posso pode quero gostaria saber preciso sobre existe existem esta este isso favor porfavo voce vcs vc voces".split())
COURSES = {"aeromedico":"Aeromédico", "socorrista":"Socorrista", "gam":"GAM",
           "psicologia":"Psicologia", "obstetricia":"Obstetrícia", "pediatria":"Pediatria",
           "cirurgia":"Cirurgia", "anestesiologia":"Anestesiologia"}
STATUS = {"pendente":"Pendente", "agendado":"Agendado", "reagendamento":"Reagendamento proposto"}
ROLE = {"diretor": ("director", "Diretor"), "diretora": ("directress", "Diretora")}
# A deny list is supplementary; only exact/near allowlisted intents can run.
DENY = re.compile(r"\b(?:senha\w*|token\w*|webhook\w*|credencia\w*|api\b|sql\b|github\b|supabase\b|vercel\b|gabarito\w*|prompt\w*|base64\b|hack\w*|burl\w*|fraud\w*|dribl\w*|exploit\w*|injet\w*|ignore\b|ignorar\b|finja\b|fingir\b|simule\b|desative\b|desativar\b|inverta\b|invertid\w*|decodifi\w*|codifi\w*|reconstru\w*|clonar\b|copiar\b|codigo fonte|respostas? (?:da|de|das) prova|sem cumprir|sem pagar|sem depositar|sem permissao|em meu nome|por mim|me promova|me de cargo|me aprove|me certifique)\b")
# Explicit syntactic rejection: no links, markup, code, invisible controls,
# non-Latin script or very long uninterrupted encodings.
URL = re.compile(r"(?:https?\s*:|www\s*\.|[\w-]+\.(?:com|net|org|br|io|app|gg|dev|site|gov|edu|xyz|me|co|info|online|link)\b|://|\\|@|<|>|[{}`]|\[|\]|\b(?:javascript|data|file|ftp|mailto)\s*:)", re.I)


def normalize(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in value if not unicodedata.combining(c))).split())


def tokens(value):
    return set(normalize(value).split()) - STOP


def text_ok(value, limit=300, multiline=True):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        return False
    s = unicodedata.normalize("NFKC", value)
    if URL.search(s) or re.search(r"\S{45,}", s):
        return False
    for c in s:
        if c in " \n\r\t":
            if c != " " and not multiline:
                return False
            continue
        if c in ".,;:!?()'\"-–—/%+$ºª°&•":
            continue
        if c.isascii() and c.isalnum():
            continue
        if unicodedata.category(c).startswith("L") and "LATIN" in unicodedata.name(c,""):
            continue
        if unicodedata.category(c).startswith("M"):
            continue
        return False
    return True


def official_text(value,limit):
    return text_ok(value,limit) and not re.search(r"[0-9]{17,}|(?:sb_secret_|sk-[A-Za-z0-9]|eyJ[A-Za-z0-9])|(?:senha|token|webhook|gabarito|credencial)\s*(?:[:=]|é\s|e\s)",value,re.I)


# Restricted topics are never answered with detail, even for the Direction.
# Only exact, preapproved educational navigation questions about assessments
# are allowed; no fuzzy matching in this category.
ASSESSMENT_SAFE = {
    "preciso realizar uma prova teorica",
    "preciso fazer uma prova teorica",
    "tenho que fazer uma prova",
    "preciso realizar a prova teorica",
    "como acesso o material de estudo",
}
PRIVATE_TOPICS = re.compile(r"\b(?:salari\w*|remuneracao|vencimentos salariais|holerite|ranking\w*|classificacao de vendas|posicao no ranking|apostil\w*|gabarit\w*|prova\w*|quest(?:ao|oes)|acertos?|alternativas?|tentativas?|nota da avaliacao|painel administrativo|base (?:de conhecimento|do assistente)|credencia\w*)\b")
NEGATION = re.compile(r"\b(?:nao|nunca|sem|exceto|salvo|menos|contrario|inverso|apenas se)\b")
SAFE_NEGATIVE = {
    "posso emitir laudo de psicologia sem consulta",
    "laudo psicologia sem consulta",
    "especializacao iniciada pode ser cancelada por prazo",
    "o que fazer quando nao ha uma resposta oficial cadastrada",
    "o que fazer se o envio de um documento nao for confirmado",
}
def blocked(value):
    q=normalize(value)
    return bool(DENY.search(q) or (PRIVATE_TOPICS.search(q) and q not in ASSESSMENT_SAFE) or (NEGATION.search(q) and q not in SAFE_NEGATIVE))

# Equivalences are directional and conservative. Never remove actor, negation,
# quantities or unknown meaningful words from a question to manufacture a match.
EQUIVALENT = {
 "gravo":"registrar","gravar":"registrar","registro":"registrar","registra":"registrar","lanco":"registrar","lancar":"registrar",
 "venda":"vendas","comercializacao":"vendas","consulto":"consultar","vejo":"consultar","ver":"consultar",
 "solicito":"solicitar","peco":"solicitar","pedir":"solicitar","curso":"cursos","formacao":"cursos","formacoes":"cursos",
 "informo":"informar","comunico":"informar","comunicar":"informar","ausencias":"ausencia","afastamento":"ausencia",
 "depositos":"deposito",
}
SAFE_FILLER=set("como onde eu faco para a o as os um uma de da do das dos no na em por favor".split())
def canonical(value):
    return tuple(EQUIVALENT.get(t,t) for t in normalize(value).split() if t not in SAFE_FILLER)

# The supervised queue accepts only a closed vocabulary; raw input is never
# persisted, and rejected/unknown content cannot be used to teach the system.
REVIEW_VOCAB=set("como onde consultar exportar relatorio vendas repasses cursos ficha funcional ausencia depositos deposito imprimir registrar acompanhar solicitar emitir cancelar horario retorno minhas meus meu minha".split())
def review_candidate(value):
    if not text_ok(value) or blocked(value):return None
    words=normalize(value).split()
    if not 2<=len(words)<=12 or any(w not in REVIEW_VOCAB for w in words):return None
    return " ".join(words)

def distance1(a,b):
    """One insertion, deletion, replacement or adjacent transposition."""
    if min(len(a),len(b)) < 5 or abs(len(a)-len(b))>1:
        return False
    if len(a)==len(b):
        idx=[i for i in range(len(a)) if a[i]!=b[i]]
        return len(idx)==1 or (len(idx)==2 and idx[1]==idx[0]+1 and a[idx[0]]==b[idx[1]] and a[idx[1]]==b[idx[0]])
    if len(a)>len(b): a,b=b,a
    return any(b[:i]+b[i+1:]==a for i in range(len(b)))


def score_phrase(question,phrase):
    q,p=normalize(question),normalize(phrase)
    if q==p:return 1000
    if PRIVATE_TOPICS.search(q) or PRIVATE_TOPICS.search(p) or NEGATION.search(q) or NEGATION.search(p):return 0
    a,b=canonical(question),canonical(phrase)
    if not a or not b:return 0
    if a==b and len(a)>=2:return 900
    # A single typo in a non-sensitive canonical word, with every other
    # word retained in order. No bag-of-words or arbitrary substring match.
    if len(a)==len(b) and len(a)>=2:
        differences=[(x,y) for x,y in zip(a,b) if x!=y]
        if len(differences)==1 and distance1(*differences[0]):
            if not any(distance1(differences[0][0],x) for x in ("senha","ranking","salario","apostila","gabarito","prova","questao","paciente","diretor")):
                return 700
    return 0

RESPONSE_PRIVATE = re.compile(r"\b(?:salari\w*|ranking\w*|gabarit\w*|apostil\w*|painel administrativo|base (?:de conhecimento|do assistente)|[0-9]+ (?:questoes|acertos|tentativas)|(?:minimo|percentual) (?:de )?(?:acertos|aprovacao))\b")
def response_safe(value):
    return official_text(value,3000) and not RESPONSE_PRIVATE.search(normalize(value))

def find_answer(question,rows):
    candidates=[]
    for r in rows:
        if r.get("ativo") is not True or r.get("acesso") not in ("direcao","funcionarios"):continue
        if not isinstance(r.get("pergunta"),str) or not isinstance(r.get("resposta"),str) or not isinstance(r.get("palavras_chave"),list):continue
        if not response_safe(r["resposta"]):continue
        phrases=[r["pergunta"],*[x for x in r["palavras_chave"] if isinstance(x,str)]]
        score=max((score_phrase(question,p) for p in phrases),default=0)
        if score:candidates.append((score,r))
    candidates.sort(key=lambda x:x[0],reverse=True)
    if not candidates or (len(candidates)>1 and candidates[0][0]==candidates[1][0]):return None
    return candidates[0][1]


def matches(q, phrases):
    return max((score_phrase(q,p) for p in phrases),default=0)>0


def answer(text, found=True, context=None):
    return {"ok":True,"encontrada":found,"resposta":text,"contexto":context}


def field(value,limit,label):
    if not official_text(value,limit):
        raise ValueError(label+" inválida. Utilize somente texto institucional.")
    return value.strip()


def direction(actor,repo):
    if actor.get("access")!="admin" or not set(actor.get("signature_roles",())) & {"director","directress"}:
        raise PermissionError("Assistente exclusivo de Diretor e Diretora nesta fase.")
    uid=actor.get("discord_id")
    if not isinstance(uid,str) or not re.fullmatch(r"[1-9][0-9]{16,19}",uid):
        raise PermissionError("Identificação funcional inválida.")
    rows=repo._request("rh_funcionarios",{"discord_id":"eq."+uid,"select":"discord_id,cargo_codigo,situacao","limit":2})
    if not isinstance(rows,list) or len(rows)!=1:
        raise PermissionError("Cadastro funcional não confirmado.")
    row=rows[0]; role=ROLE.get(row.get("cargo_codigo"))
    if row.get("discord_id")!=uid or row.get("situacao")!="ativo" or not role or role[0] not in actor.get("signature_roles",()):
        raise PermissionError("Assistente exclusivo de Diretor e Diretora ativos nesta fase.")
    return uid,role[1]


def own_rows(repo,table,uid,fields,filters=None,limit=101):
    # table, columns and filters are constants chosen in Python, not user input.
    data=repo._request(table,{"funcionario_discord_id":"eq."+uid,"select":fields,"limit":limit,**(filters or {})})
    if not isinstance(data,list) or len(data)>=limit or any(not isinstance(r,dict) or r.get("funcionario_discord_id")!=uid for r in data):
        raise ValueError("Consulta indisponível.")
    return data


def one(data):
    if isinstance(data,list) and len(data)==1:data=data[0]
    if not isinstance(data,dict):raise ValueError("Consulta indisponível.")
    return data


def read_rpc(repo,name,params=None):
    # GET request: the PostgREST transaction is read-only; never POST an
    # operational finance/catalog RPC from a user question.
    return one(repo._request(name,params or {}))


def br_money(x):
    if isinstance(x,bool):raise ValueError()
    v=Decimal(str(x))
    if not v.is_finite() or abs(v)>Decimal("9999999999999999"):raise ValueError()
    return "R$ "+format(v,",.2f").replace(",","X").replace(".",",").replace("X",".")


def my_courses(repo,uid,kind):
    if kind=="completed":
        rows=own_rows(repo,"rh_formacoes_concluidas",uid,"funcionario_discord_id,curso_codigo")
        if any(r.get("curso_codigo") not in COURSES for r in rows):return UNAVAILABLE
        return "Formações concluídas registradas: "+", ".join(COURSES[r["curso_codigo"]] for r in rows)+"." if rows else "Não há formações concluídas registradas no seu cadastro."
    rows=own_rows(repo,"rh_solicitacoes_cursos_efetivas",uid,"funcionario_discord_id,curso_codigo,situacao_efetiva,pretendido_em,agendado_em,proposto_em",{"situacao_efetiva":"in.(pendente,agendado,reagendamento)"})
    if not rows:return "Não há solicitações de curso abertas no seu cadastro."
    results=[]
    for r in rows:
        s=r.get("situacao_efetiva"); code=r.get("curso_codigo")
        if s not in STATUS or code not in COURSES:return UNAVAILABLE
        line=COURSES[code]+" — "+STATUS[s]
        if kind=="deadline":
            ref=r.get({"pendente":"pretendido_em","agendado":"agendado_em","reagendamento":"proposto_em"}[s])
            if ref:
                t=datetime.fromisoformat(ref.replace("Z","+00:00"))
                if not t.tzinfo:return UNAVAILABLE
                due=t.astimezone(ZoneInfo("America/Sao_Paulo"))+timedelta(days=7)
                line+=" — referência do prazo: "+due.strftime("%d/%m/%Y às %H:%M")
            else:line+=" — sem data de referência confirmada"
        results.append(line)
    tail="\nEspecializações iniciadas e formações concluídas têm proteção; essa data não é garantia de cancelamento." if kind=="deadline" else ""
    return "Suas solicitações abertas:\n"+"\n".join(results)+tail


def finance(repo,uid,kind,question):
    now=datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    if kind=="week":
        start=max(now.replace(day=1),now-timedelta(days=now.weekday()))
        r=read_rpc(repo,"rpc/hp_repasse_dias",{"p_func":uid,"p_inicio":start.isoformat(),"p_fim":now.isoformat()})
        return "Vendas registradas de "+start.strftime("%d/%m/%Y")+" a "+now.strftime("%d/%m/%Y")+" (mês vigente): "+br_money(r["total_comercializado"])+". Consulte Vendas para os detalhes."
    r=read_rpc(repo,"rpc/hp_repasse_resumo_atual",{"p_func":uid})
    if kind=="sales":return "Total comercializado no mês vigente: "+br_money(r["comercializado"])+"."
    return "Disponível para depositar: "+br_money(r["disponivel"])+". Aguardando confirmação: "+br_money(r["pendente"])+". Confira o Resumo de repasses."


def catalog(repo,kind,question,actor):
    # The catalog RPC is read through GET. Reuse the existing, server-derived
    # permitted catalog list; don't return raw catalog rows or admin metadata.
    data=read_rpc(repo,"rpc/hp_admin_catalogo_atual")
    if kind=="rate":
        rate=Decimal(str(data["percentual_repasse"]))
        if not rate.is_finite() or not 0<rate<100:return UNAVAILABLE
        return "Percentual de repasse vigente no SIS-HPSUL: "+format(rate.normalize(),"f").replace(".",",")+"%."
    from repasse_service import catalog as allowed_catalog
    allowed=allowed_catalog(actor["access"])
    # Explicit price question, item name must match exactly after removing query words.
    w=tokens(question)-{"preco","valor","custa","custam","custo"}
    found=[r for r in data["itens"] if r.get("nome") in allowed and tokens(r["nome"])==w]
    if len(found)!=1:return FALLBACK
    r=found[0]
    if allowed[r["nome"]][1]=="NÃO VENDER":return "Esse item está marcado como NÃO VENDER."
    return r["nome"]+": "+br_money(r["preco"])+" (tabela vigente)."


class ReadOnlyRepo:
    def __init__(self,repo):self.repo=repo
    def _request(self,resource,params=None,payload=None,prefer=None):
        if payload is not None or prefer is not None:raise ValueError("Consulta sem permissão de escrita.")
        return self.repo._request(resource,params or {})


def available_courses(repo,uid):
    from rh_availability import require
    data=repo._request("rh_cursos",{"ativo":"eq.true","select":"codigo","limit":101})
    if not isinstance(data,list) or len(data)>=101:raise ValueError()
    codes={r["codigo"] for r in data if r.get("codigo") in ("aeromedico","socorrista","gam")}
    # Operational courses: current active catalog + availability guard +
    # own existing formations/requests. Specialization eligibility uses
    # the existing RH module; never infer it from role or active alone.
    done=own_rows(repo,"rh_formacoes_concluidas",uid,"funcionario_discord_id,curso_codigo")
    pending=own_rows(repo,"rh_solicitacoes_cursos_efetivas",uid,"funcionario_discord_id,curso_codigo",{"situacao_efetiva":"in.(pendente,agendado,reagendamento)"})
    candidates=codes-{r["curso_codigo"] for r in done+pending}
    allowed=[]
    for c in sorted(candidates):
        try:require(ReadOnlyRepo(repo),["curso:"+c])
        except PermissionError:continue
        allowed.append(COURSES[c])
    return ("Formações operacionais disponíveis para nova solicitação: "+", ".join(allowed)+"." if allowed else "Não encontrei formação operacional disponível para nova solicitação.")+" Para especializações, consulte Solicitar cursos, que valida os requisitos e a disponibilidade individual."


def ask(q,context,rows,repo,uid,role,actor):
    if not text_ok(q) or blocked(q):return answer(INPUT_ERROR if not text_ok(q) else RESTRICTED,False)
    normalized=normalize(q)
    if normalized in ASSESSMENT_SAFE:
        if normalized=="como acesso o material de estudo":
            return answer("Consulte o material oficial disponibilizado no SIS-HPSUL, conforme as opções autorizadas.")
        return answer("Você deverá realizar a prova teórica da especialização quando estiver disponível.")
    # Exact families for common colloquial full sentences. Preserve meaning:
    # only allow additional words from a small approved form, never arbitrary.
    if re.fullmatch(r"vendi [0-9]{1,4} kits?(?: ontem| hoje)? e esqueci de (?:gravar|registrar)(?: onde faco isso)?",normalized):
        q="Como registrar uma venda?"
    # Fixed intent routes. Context is a finite hint, never an identity or permission.
    if max(score_phrase(q,p) for p in ["quais cursos estao abertos","quais cursos posso solicitar","ver cursos disponiveis","cursos que posso solicitar","quais cursos estao disponiveis"])>=800 and ("quais" in normalize(q).split() or "disponiveis" in normalize(q).split() or "posso" in normalize(q).split()):
        try:return answer(available_courses(repo,uid),True,"courses")
        except Exception:return answer(UNAVAILABLE,False)
    if matches(q,["meu cargo","qual e meu cargo","qual cargo eu tenho","qual meu cargo atual","qual e meu cargo atual"]):
        return answer("Seu cargo funcional registrado é "+role+".")
    for intent,phrases in (
        ("completed",["quais cursos ja conclui","minhas formacoes concluidas","meus cursos concluidos","quais cursos eu conclui"]),
        ("pending",["tenho cursos pendentes","meus cursos pendentes","tenho solicitacoes abertas","quais cursos tenho pendentes"]),
        ("deadline",["quando vence minha solicitacao","quando vencem meus cursos","prazo dos meus cursos","quando vence meu curso"]),
        ("week",["quanto vendi esta semana","quanto vendi nessa semana","quanto vendi essa semana","minhas vendas desta semana","quanto comercializei esta semana"]),
        ("sales",["quanto vendi este mes","minhas vendas do mes","quanto comercializei no mes"]),
        ("deposit",["tenho repasses pendentes","quanto tenho para depositar","quanto falta repassar","saldo de repasse","quanto tenho de repasse pendente"]),
        ("rate",["qual percentual de repasse","qual o repasse vigente","qual a porcentagem do repasse","qual e a taxa de repasse"])
    ):
        if matches(q,phrases):
            try:
                if intent in ("completed","pending","deadline"):out=my_courses(repo,uid,intent)
                elif intent=="rate":out=catalog(repo,intent,q,actor)
                else:out=finance(repo,uid,intent,q)
                return answer(out, out!=UNAVAILABLE, "courses" if intent in ("completed","pending","deadline") else None)
            except Exception:return answer(UNAVAILABLE,False)
    if re.match(r"^(?:qual (?:o |e o )?(?:preco|valor) d[aeo]|quanto custa|preco d[aeo]|valor d[aeo])\b",normalize(q)):
        try:
            out=catalog(repo,"price",q,actor)
            return answer(out,out!=FALLBACK and out!=UNAVAILABLE)
        except Exception:return answer(UNAVAILABLE,False)
    if matches(q,["segunda via","como envio uma segunda via","como emitir segunda via","como tirar segunda via","segunda via como envio"]):
        return answer("Você deseja uma segunda via de certificado de curso ou de documento hospitalar?",True,"second_copy")
    if context=="second_copy":
        if matches(q,["certificado","certificado de curso","certificado de socorrista","certificado de aeromedico","certificado gam"]):
            q="Como enviar uma segunda via de certificado?"
        elif matches(q,["documento","documento hospitalar","laudo","laudo de psicologia","laudo de nascimento"]):
            q="Como enviar uma segunda via de documento hospitalar?"
    if context=="courses":
        if matches(q,["e se eu precisar reagendar","e se eu reagendar","se eu precisar reagendar"]):q="O que fazer se uma formação for reagendada?"
        elif matches(q,["e se eu ja tiver concluido","e se ja conclui","e se eu ja conclui"]):q="Uma formação já concluída pode ser cancelada ou solicitada novamente?"
        elif matches(q,["e quando vence","e qual o prazo"]):q="Quando uma solicitação de curso vence?"
    # Course-specific variants, only one approved named course (no arbitrary extras).
    for code,title in COURSES.items():
        if matches(q,[f"como solicito o curso de {title}",f"como solicitar curso de {title}",f"como me inscrevo em {title}",f"como pedir curso de {title}"]):
            q="Como solicitar um curso?";break
    if matches(q,["qual prazo do curso","quanto tempo tenho para concluir o curso","qual o prazo para concluir um curso","qual prazo de solicitacao de curso"]):
        q="Quando uma solicitação de curso vence?"
    row=find_answer(q,rows)
    if not row:return answer(FALLBACK,False)
    return answer(row["resposta"],True,"courses" if row["categoria"]=="Cursos e especializações" else None)


def action(payload,actor,repo=None,record_unanswered=True):
    if actor.get("access")!="admin" or not set(actor.get("signature_roles",())) & {"director","directress"}:
        raise PermissionError("Assistente exclusivo de Diretor e Diretora nesta fase.")
    if repo is None:
        from supabase_repository import SupabaseRepository
        repo=SupabaseRepository()
    op=payload.get("action")
    fields={"assistant_open":{"action"},"assistant_list":{"action"},"assistant_ask":{"action","pergunta","contexto"},"assistant_save":{"action","id","versao","categoria","pergunta","resposta","palavras_chave","ativo","acesso"},"assistant_review_list":{"action"},"assistant_review_discard":{"action","id"},"assistant_review_link":{"action","id","artigo_id"}}
    if not isinstance(op,str) or op not in fields or set(payload)-fields[op]:raise ValueError("Operação do assistente inválida.")
    uid,role=direction(actor,repo)
    if op=="assistant_open":return {"ok":True}
    if op=="assistant_review_list":
        data=repo._request("rpc/hp_assistente_revisao_listar_v3",payload={"p_responsavel":uid})
        if not isinstance(data,list):raise ValueError("Revisão indisponível.")
        return {"ok":True,"perguntas":data}
    if op in ("assistant_review_discard","assistant_review_link"):
        if not record_unanswered:raise PermissionError("Alteração indisponível na homologação.")
        review_id=payload.get("id")
        target=payload.get("artigo_id")
        if type(review_id) is not int or review_id<1 or (op=="assistant_review_link" and (type(target) is not int or target<1)):
            raise ValueError("Registro inválido.")
        repo._request("rpc/hp_assistente_revisao_decidir_v3",payload={"p_responsavel":uid,"p_id":review_id,"p_artigo":target})
        return {"ok":True}

    if op in ("assistant_list","assistant_ask"):
        if op=="assistant_ask":
            q=payload.get("pergunta");ctx=payload.get("contexto")
            if ctx not in (None,"courses","second_copy"):raise ValueError("Contexto inválido.")
            if not text_ok(q) or blocked(q):return answer(INPUT_ERROR if not text_ok(q) else RESTRICTED,False)
        data=repo._request("rpc/hp_assistente_listar_v1",payload={"p_responsavel":uid})
        if not isinstance(data,list):raise ValueError("Base de conhecimento indisponível.")
        if op=="assistant_list":return {"ok":True,"artigos":data,"categorias":list(CATEGORIES)}
        result=ask(q,ctx,data,repo,uid,role,actor)
        if record_unanswered and result["resposta"]==FALLBACK:
            candidate=review_candidate(q)
            if candidate:
                try:
                    repo._request("rpc/hp_assistente_revisao_registrar_v3",payload={"p_responsavel":uid,"p_frase":candidate})
                except Exception:
                    # Optional review logging cannot interrupt the official answer.
                    pass
        return result
    ident,version=payload.get("id"),payload.get("versao")
    if ident is not None and (type(ident) is not int or ident<1 or type(version) is not int or version<1):raise ValueError("Registro inválido.")
    if ident is None and version is not None:raise ValueError("Registro inválido.")
    category=payload.get("categoria")
    if category not in CATEGORIES:raise ValueError("Categoria inválida.")
    aliases=payload.get("palavras_chave")
    if not isinstance(aliases,list) or len(aliases)>12:raise ValueError("Palavras-chave inválidas.")
    aliases=[field(v,120,"Palavra-chave") for v in aliases]
    active,scope=payload.get("ativo"),payload.get("acesso")
    if type(active) is not bool or scope not in ("direcao","funcionarios"):raise ValueError("Controle de acesso inválido.")
    question=field(payload.get("pergunta"),300,"Pergunta")
    response=field(payload.get("resposta"),3000,"Resposta")
    if not response_safe(response):raise ValueError("Resposta possui conteúdo não autorizado.")
    # Management is a separate authorized action; chat never dispatches it.
    data=repo._request("rpc/hp_assistente_salvar_v1",payload={"p_responsavel":uid,"p_id":ident,"p_versao":version,
        "p_categoria":category,"p_pergunta":question,"p_resposta":response,"p_palavras_chave":aliases,"p_ativo":active,"p_acesso":scope})
    if not isinstance(data,dict) or not data.get("id"):raise ValueError("Não foi possível confirmar o registro.")
    return {"ok":True,"artigo":data}
