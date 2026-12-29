"""Explicit brand spelling variants and references to displayed options."""
import re
from catalog import norm

ALIASES={
 "Taksim Fast Food":r"(?:taksim fast ?food|taksim|таксим(?: ?фаст ?фуд)?|таксым|таксем|тахсим|таксим fast food)",
 "Wok Point":r"(?:wok|вок|уок|ук|уокк|воук|вак|уак) *(?:поинт|пойнт|поинтт|поент|point|понт)",
 "Friday":r"(?:friday|fridai|фрайдей|фрайдэй|фрайди|фраидей|фридей|фрайдэйс)",
 "NAN Cakes&Bakes":r"(?:nan|нан)(?: *(?:cakes|кейкс|кейк|кэйкс)(?: *(?:and|энд|и|энд)? *(?:bakes|бейкс|бэйкс))?)?",
 "Afsona Family":r"(?:afsona|афсона|афсана|авсона|афсуна|афсоны|афсани|афсони) *(?:family|ф[эеа]мил[иы]|фемели|фемилий)",
 "AFSONA":r"(?:afsona|афсона|афсана|авсона|афсуна|афсоны|афсани|афсони)",
 "Sarqyt":r"(?:sarqyt|sarkyt|sarqit|sarkit|саркыт|саркит|саркыд)",
 "Traveler's Coffee":r"(?:travell?er(?: ?s)?|тр[аеэ]в[аеэ]л{1,2}[еэ]рс?)(?: *(?:coffee|coffe|коф[еи]|кофф[еи]))?"
}
# Sort alternatives by matched length, so AFSONA never shadows Afsona Family.
RULES=[(name,re.compile(r"\b(?:"+pattern+r")(?: *(?:нан|нен|дан|ден|тан|тен|га|ге|ка|ке|да|де|та|те|нын|нин|дын|дин|тын|тин|тагы|деги|дагы|теги|ты|ти|ды|ди|ны|ни)|а|у|е|ы|и)?\b")) for name,pattern in ALIASES.items()]

def brand_parts(text):
    t=norm(text)
    found=[]
    for name,rule in RULES:
        match=rule.search(t)
        if not match:continue
        if match.group()=='нан' and re.search(r'\b(?:бир нан|нан керек|нан кос|нан бар ма|нан алам|нан бер|нан канша)\b',t):continue
        found.append((match.start(),-len(match.group()),name,match))
    if not found:return None,t
    _,_,name,m=min(found)
    return name,(t[:m.start()]+" "+t[m.end():]).strip()

def option_number(t,options,byid):
    """Never select from a question, change of constraints or negation."""
    if re.search(r'\b(?:не|жок|емес|кроме|без остр\w*|ащы\w*|канша|сколько|цена|другие|баска|дорого|почему|кайсы|арзан\w*|адам\w*|чел\w*|бюджет\w*)\b',t):return None
    brand,rest=brand_parts(t)
    ordinal=re.search(r'\b(биринши\w*|бириншы\w*|екинши\w*|екыншы\w*|перв(?:ый|ую|ое|ого)|втор(?:ой|ую|ое|ого)|[12] *(?:ши\w*|шы\w*|й|ую|нуска\w*|вариант\w*))\b',rest)
    if ordinal:
        return 2 if ordinal[1].startswith(('е','втор','2')) else 1
    m=re.match(r'^(?:(?:беру|вариант|нуска|номер|выбираю|давай|кос|добавь) )?([12])(?:$| (?:алам\w*|ал|болсын|давай|беру|жеткиз\w*|достав\w*|самовывоз|алып|кос\w*|бер\w*|вариант\w*|нуска\w*|картой|ок)\b)',rest)
    if m:return int(m[1])
    if brand and re.fullmatch(r'(?:(?:из|в|я|хочу|магазин|ресторан|выбираю|беру|давай|болсын|алам\w*|керек|тандаймын|мага[нм]|сол|заказать|калаймын|жарайды|ок|да|иа|енди|закажем|закажу|жасайык|тандадым|алып кетем|аламыз|заказ|берши|давайте|пусть|будет|доставка|жеткизу|самовывоз)\s*)*',rest):
        indices=[n for n,(r,c) in enumerate(options,1) if r==brand]
        return indices[0] if len(indices)==1 else (0 if indices else None)
    if re.search(r'\b(?:аламын|алам|берши|беру|выбираю|тандадым|болсын|косшы)\b',rest):
        hits=[n for n,(r,c) in enumerate(options,1) if (not brand or r==brand) and any(norm(byid[k].name) in rest for k in c)]
        if len(hits)==1:return hits[0]
    return None
