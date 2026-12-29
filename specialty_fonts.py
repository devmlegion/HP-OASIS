"""Approved OFL signature font catalog. Role identifiers are internal, never client claims."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent/"assets"/"pdf"/"fonts"
ROLE_FONTS={
    "soc":("Allison","Oooh Baby","Qwigley"),
    "aero":("WindSong","Mrs Saint Delafield","Mea Culpa"),
    "esp":("Corinthia","The Nautigal","Whisper","Monsieur La Doulaise","Pinyon Script","Ruthie"),
    "ped":("La Belle Aurore",),
    "psi":("Carattere",),
    "obs":("Birthstone",),
}
ENV_ROLES={
    "soc":"DISCORD_INSTRUTOR_SOCORRISTA_ROLE_ID",
    "aero":"DISCORD_INSTRUTOR_AEROMEDICO_ROLE_ID",
    "esp":"DISCORD_ESPECIALISTA_ROLE_ID",
    "ped":"DISCORD_PEDIATRA_ROLE_ID",
    "psi":"DISCORD_PSICOLOGO_ROLE_ID",
    "obs":"DISCORD_OBSTETRA_ROLE_ID",
}
DEFAULT_FONTS={"Manuscrita":"manuscrita","Manuscrita forte":"manuscrita_forte","Cursiva":"cursiva","Diretor":"diretor","Diretora":"diretora"}
SPECIALTY_STYLES={name:"role_"+name.replace(" ","").lower() for fonts in ROLE_FONTS.values() for name in fonts}
STYLES={**DEFAULT_FONTS,**SPECIALTY_STYLES}
FONT_PATHS={}
for role, names in ROLE_FONTS.items():
    for name in names:
        stem=name.replace(" ","")
        slug=stem.lower()
        basename=stem+(".ttf" if slug=="labelleaurore" else "-Regular.ttf")
        FONT_PATHS[STYLES[name]]=ROOT/"specialties"/role/slug/basename

def font_path(style):
    if style in FONT_PATHS:return FONT_PATHS[style]
    return ROOT/{"diretor":"Daenerys.ttf","diretora":"Astone.otf"}.get(style,f"{style}.ttf")

def signature_options(access,roles):
    # Existing medical staff without a medical specialty retain all three choices.
    if access!="admin":return []
    roles=set(roles)
    medical=roles.intersection(("esp","ped","psi","obs"))
    options=list(DEFAULT_FONTS)[:3] if not medical else []
    for role, names in ROLE_FONTS.items():
        if role in roles:options.extend(names)
    if "director" in roles:options.append("Diretor")
    if "directress" in roles:options.append("Diretora")
    return options

def course_fonts(course,roles):
    role={"trainingAero":"aero","trainingSoc":"soc","trainingGam":"soc"}.get(course)
    if role is None or role not in roles:
        raise PermissionError("Acesso restrito ao instrutor deste curso.")
    # Each certificate uses its own three fonts.
    return ROLE_FONTS[role]


# Vinculos permanentes pelo Discord, nunca pelo nome ou pelo ID reutilizavel da cidade.
EXCLUSIVE_SIGNATURES={
    "387730677656846364":("WindSong","aero"),
    "1102231796919316511":("Oooh Baby","soc"),
    "791253232269262888":("Mrs Saint Delafield","aero"),
    "1250863760394948659":("Allison","soc"),
}
def personal_course_fonts(course, actor, original=None):
    allowed=course_fonts(course,actor.get("signature_roles",[]))
    # Uma emissao anterior sempre conserva a fonte original, inclusive ao baixar.
    if original in allowed:return (original,)
    linked=EXCLUSIVE_SIGNATURES.get(actor.get("discord_id"))
    if linked and linked[0] in allowed:return (linked[0],)
    return allowed
