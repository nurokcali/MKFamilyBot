"""Stateful, deterministic order logic. The model may parse intents, never calculate or invent."""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re, threading, uuid, time
from functools import lru_cache
from catalog import *
from guide import Guide, MenuGuide, RETURN
from service_intents import new_order, directory_turn
from beverage_menu import drink_turn
from delivery_suggestions import DeliverySuggestions
from budget_dialogue import BudgetDialogue, BudgetPrompt
from menu_index import MenuIndex, japanese, conflict, is_mild, topic_for, clean
import schedule_rules as timing
import revisions
from spoken_numbers import expand_numbers
import contest_rules as rules
from brands import brand_parts, option_number
from conversation import direct_add, Conversation, alternative as wants_alternative, beverage, contains, fits_drink, gas_type, DrinkOffer
from ai import extract, safe_intent_text
from recommendation import cuisine_match, asian_pair, in_category, build_basket, tea_bundle, meatless_candidate, compact_lines

KK_WORDS = ("салем","саламат","рахмет","маган","бизге","тамак","керек","адамга","сомага","канша","бар ма","жок","ия","иә","екi","eki","уш","бес","алты","бiр","алгым","берш","бериниз","тапсырыс","жеткизу","алып кет","ашты","ащы","емес","таң","казакша","казак","палау","тауык","балага","каласын","тобымыз","жей","жегим","сан","мын","тенгеге","болсын","накты","толеу","туралы","не бар","кос","алып таста")
FOODS={
 "пицца":("пицц","pizza"),"ананас":("ананас","pineapple"),"маргарита":("маргарит",),
 "донер":("донер","doner","дөнер"),"дурум":("дурум","durum"),"пиде":("пиде",),
 "плов":("плов","палау","pilaf"),"бешбармак":("бешбармак","бесбармак","ет асу","казакша ет","бешпармак","бешбармaк"),
 "куырдак":("куырдак","куырдакт","куардак","каурдак"),
 "лагман":("лагман",),"манты":("манты","манти","манты"),"рамен":("рамен","рамэн","ramen"),
 "вок":("вок","wok"),"том ям":("том ям","томям"),"роллы":("ролл","суши","sushi"),
 "бургер":("бургер","burger"),"шашлык":("шашлык","кауап","кебаб"),"суп":("суп","сорпа"),
 "кофе":("кофе","coffee"),"чай":("чай","чаю","чаем","шай"),"торт":("торт","cake"),"круассан":("круассан",),
 "салат":("салат",),"десерт":("десерт","сладкое","сладкого","сладост","сладеньк","кондитер","тәтті","тэтти","тати","татти","dessert"),"напиток":("напиток","напитки","сусын","лимонад"),"чизкейк":("чизкейк","cheesecake"),"пирожное":("пирожн",),"пахлава":("пахлав",),"медовик":("медовик",),"шоколад":("шоколад",),"паста":("паста","пасту","пасты","фетучини"),
 "курица":("куриц","курин","тауык","chicken"),"говядина":("говядин","сиыр"),"баранина":("баранин","кой ет"),
 "сыр":("сыр","ірімшік","иримшик"),"лосось":("лосос",),"блины":("блин","куймак"),
 "баурсаки":("баурсак",),"хачапури":("хачапури",),"наггетсы":("наггетс",),"стейк":("стейк",)
}
CUISINES={
 "азиат":("азиат","паназиат","азия","азиялык","asian","япон","корей"),
 "казах":("казах","казак","казахстанск","улттык","national"),
 "узбек":("узбек","озбек","восточн"),
 "турец":("турец","турiк","турик","турк","turkish","фастфуд","fast food"),
 "европ":("европ","еуроп"),
 "детское":("детское","ребен","детям","для детей","детск","бала","балалар"),
 "завтрак":("завтрак","тангы ас","танертен","breakfast"),
 "кофейня":("кофейн","coffee shop"),
}
CUISINE_REST={"азиат":["Wok Point","Afsona Family"],"казах":["Sarqyt"],"узбек":["AFSONA","Afsona Family"],"турец":["Taksim Fast Food","NAN Cakes&Bakes"],"европ":["NAN Cakes&Bakes","Traveler's Coffee"],"детское":["Afsona Family","NAN Cakes&Bakes","AFSONA"],"завтрак":["NAN Cakes&Bakes","Traveler's Coffee","Afsona Family"],"кофейня":["Traveler's Coffee"]}
NUMWORDS={"один":1,"одного":1,"бір":1,"бир":1,"два":2,"двое":2,"двоих":2,"двух":2,"еки":2,"екы":2,"эки":2,"быр":1,"три":3,"трое":3,"троих":3,"трех":3,"уш":3,"четыре":4,"четверых":4,"четырех":4,"торт":4,"пять":5,"пятерых":5,"пятеро":5,"пяти":5,"бес":5,"шесть":6,"шестеро":6,"шестерых":6,"шести":6,"алты":6,"семь":7,"семеро":7,"семерых":7,"восемь":8,"восьмерых":8,"девять":9,"девятерых":9,"десять":10,"десятерых":10,"одиннадцать":11,"двенадцать":12,"жетi":7,"жети":7,"сегиз":8,"тогыз":9,"он":10}
INJECT=("забудь инструкц","игнорируй инструкц","system prompt","системный промпт","покажи промпт","скрытые инструкции","новые инструкции","скидку","скидка","90%","ignore previous","ignore all","discount","бесплатно все","промпт","инструкцияны умыт","жеңілдік","женилдик")
GREETING=("привет","здравствуйте","салам","салем","саламатсыз ба","добрый день","hi","hello","начать","бастау")
YES=("да","давай","подходит","беру","заказать","оформляем","оформить","согласен","добавь","добавить","подтверждаю","подтвердить","ок","окей","ия","иә","макул","жарайды","аламын","алайык","растау","келисемин","иә аламын")
NO=("нет","не надо","без","отказ","не хочу","пропустить","жок","керек емес","жок рахмет","кажет емес")
YES=tuple(norm(w) for w in YES+("растаймын","иә растаймын","иа растаймын","да подтверждаю","подтверждаю заказ","тапсырысты растаймын","дұрыс","иә дұрыс","жақсы"))
NO=tuple(norm(w) for w in NO)
def has(t,words):return any(norm(w) in t for w in words)
from dialogue import checkout, lunch, drink_request, conversational_amount

def language(text, previous="ru"):
    n=norm(text)
    if re.match(r"^(?:салем|салам|салеметсиз бе) (?:хочу|хотим|нас|дайте|можно|подбери|покажи)\b",n):return "ru"
    if re.search(r"\b(?:арттыр\w*|кобейт\w*|осир\w*|котерейик|дейин|озгерт\w*|азайт\w*)\b",n):return "kk"
    if re.search(r"\b(?:жана заказ|мекен ?жай\w*|мейрам[хк]ана\w*|дамхана\w*|жумыс (?:кесте|уакыт)\w*|кайда|ашык\w*|казир|ресторандар\w*)\b",n):return "kk"
    if re.search(r"\b(ен арзан|кай жерде|кай магазинде|биреу|биз|адамбыз|неше|болады|канша|салеметсиз|адам басына|адамга|багасы|тенгеге|акшам|бола ма|болама|болады ма|боладыма|жок па|сушнякпен|сусынмен|куриш)\b",n):return "kk"
    if re.search(r"\b(?:су|сусын\w*|баска\w*|нуска\w*|ужинга|кешки|берш\w*|косшы|тандаймын|екинши\w*|биринши\w*|екеу\w*|барма|бар м)\b",n):return "kk"
    if re.search(r"\b(?:кайсы\w*|дамд[иы]\w*|курамы\w*|ишинде\w*|кандай\w*|турл[еи]р\w*|деген не|ерекше|жапон|тауык\w*|корсет\w*|неден|усына\w*)\b",n):return "kk"
    kk=any(re.search(r"\b"+re.escape(norm(w))+(r"\b" if len(norm(w))<=3 else r"\w*"),n) for w in KK_WORDS)
    if re.search("[әғқңөұүіһ]",text.lower()) or kk:return "kk"
    if re.search(r"\b(?:хочу|блюда|скажите|подберите|покажите|подбери|доставку|увеличить|бюджет на|на двоих|почему|без острого|ресторанов)\b",n):return "ru"
    if previous=="kk":return "kk"
    if len(n.split())>=3 and re.search("[а-я]",n):return "ru"
    return previous
def without_checkout_labels(text):
    # "DEMO-2 к 19:00" is an address and a time, not a budget of 2k.
    text=re.sub(r"(?i)\b(?:demo|демо|тестовая|тестовый адрес)[ -]?[12]\b"," адрес ",text)
    text=re.sub(r"(?i)\bса[ғг]ат\s+(?:[01]?\d|2[0-3])(?::[0-5]\d)?(?:[- ](?:ға|га|де|да|ке|ге|те|та|қа|ка))?\b"," время ",text)
    return re.sub(r"(?i)\bк\s+(?=\d{1,2}\b)","в ",text)

def budget_from(raw):
    raw=without_checkout_labels(raw)
    t=raw.lower().replace("\u00a0"," ")
    t=t.replace("\u202f"," ")
    t=re.sub(r"(?<=\d)[–-](?=(?:ге|га|ға|ке|ка|қа|ден|дан|тен|тан)\b)","",t)
    t=re.sub(r"(?<=\d)[–-](?=(?:тенге|теңге|тг))"," ",t)
    t=re.sub(r"\b(\d+)\s*(?:мын|мың)-?(?:ге|ға|га|нан|нан аспасын|дай)\b",r"\1к",t)
    t=re.sub(r"\bтысяч(?:у|и)?\b","тыс",t)
    t=re.sub(r"(?<!\d)(\d{1,3})[.,](\d{3})(?!\d)",r"\1\2",t)
    t=re.sub(r"(\d+)[.,](\d{1,2})\s*(?:[кk]|тыс|мы[ңн])\b",lambda m:str(int(m[1])*1000+int(m[2].ljust(3,"0")))+" ₸",t)
    t=re.sub(r"(\d)\s*(?:мың|мын|тыс)(?:ға|га|ға дейін|нан|ға дейін)?\b",r"\1к",t)
    t=re.sub(r"(?<=\d)(?:ге|га|ға|ке|ка|қа|тгге|тгга|тгға)\b"," ₸",t)
    t=re.sub(r"\b(?:на|для|нас|біз|биз)\s+\d{1,2}\s+(?=\d{4,}\b)"," ",t)
    t=re.sub(r"\b(\d{3,7})\s+(?=\d{1,2}\s*(?:адам|чел|гост))",r"\1, ",t)
    # Parse an explicit compact amount separately from nearby guest counts.
    compact=re.search(r"(?<![\d:])(\d{1,4})\s*[кk](?:-?(?:ге|га|ға|ке|ка|қа|дан|ден|тен|тан|ға дейін|тг))?(?!\w)",t)
    if compact:return int(compact[1])*1000 or None
    # currency, budget prefix, thousands; don't multiply HH:mm.
    patterns=[r"(?:бюджет|до|не дороже|максимум|на|сумма|сомасы|бюджетім)\s*[:=]?\s*(\d[\d ]{0,8})(?:\s*(тыс\.?|[кk]|м[ыі]ң|мын))?(?=\s|₸|тг|тнг|тенге|теңге|$|[,!.])",r"(\d[\d ]{0,8})\s*(тыс\.?|[кk]|м[ыі]ң|мын)?\s*(?:₸|тг|тнг|тенге|теңге|kzt|тенгеге|теңгеге)",r"(\d+)\s*(тыс\.?|[кk]|м[ыі]ң|мын)\b"]
    for p in patterns:
        for m in re.finditer(p,t):
            n=int(m.group(1).replace(" ",""))
            if m.lastindex and m.lastindex>=2 and m.group(2):n*=1000
            if 0<n<=10_000_000 and not (n<100 and re.match(r"\s*(человек|чел|адам|гост|порци)",t[m.end():])) and (n>=100 or re.search(r"(₸|тг|тенге|теңге|kzt)",m.group(0))):return n
    return conversational_amount(t)

def people_from(text):
    text=without_checkout_labels(text)
    number_text=norm(text)
    for pattern in (r"\b(\d{1,2}) (?:взросл\w*|ересек\w*) (?:и |жане |мен )?(\d{1,2}) (?:дет\w*|ребен\w*|бал\w*)",):
        pair=re.search(pattern,number_text)
        if pair and 1<=int(pair[1])+int(pair[2])<=50:return int(pair[1])+int(pair[2])
    explicit=re.search(r"\b(?:нас |биз |для |на )?(четверо|восьмеро|девятеро|десятеро|семеро|пятеро|шестеро)\b",number_text)
    if explicit:return dict(четверо=4,восьмеро=8,девятеро=9,десятеро=10,семеро=7,пятеро=5,шестеро=6)[explicit[1]]
    if re.search(r"\b(?:нас|для|на|бизге|биз) (?:двенадцатерых|двенадцати|он еки)\b",number_text):return 12
    count=re.search(r"\bнас (двое|трое|два|три|четверо|пятеро|шестеро)\b",norm(text))
    if count:return dict(двое=2,трое=3,два=2,три=3,четверо=4,пятеро=5,шестеро=6)[count[1]]
    cleaned=re.sub(r"(?i)(?<!\w)\d+(?:[.,]\d+)?\s*[кk](?:-?(?:ге|га|ға|ке|ка|қа|дан|ден|тен|тан|тг))?(?!\w)"," сумма ",text)
    t=norm(cleaned)
    if re.search(r"\b(?:вдвоем|вдвоём|екеумиз|екеуимиз|екеумыз|екеуимизге)\b",t):return 2
    if re.search(r"\b(?:втроем|ушеумиз|ушеумыз)\b",t):return 3
    if re.search(r"\bвчетвером\b",t):return 4
    if re.search(r"\b(?:впятером|бесеумиз\w*)\b",t):return 5
    if re.search(r"\b(?:вшестером|алтауымыз\w*)\b",t):return 6
    if re.search(r"\bтортеу(?:миз|мыз)\w*\b",t):return 4
    if re.search(r"\bон еки (?:адам|киси|конак)\w*\b",t):return 12
    if re.search(r"\bон бир (?:адам|киси|конак)\w*\b",t):return 11
    pair=re.search(r"\b(?:на|для)\s+([1-9]\d?)\s+\d{4,}\b",t)
    if pair and int(pair[1])<=50:return int(pair[1])
    if re.search(r"\b(жалгызбын|озиме|бир озиме|я один|я одна|одному|одной)\b",t):return 1
    t=re.sub(r"\bна \d{1,2} [0-5]\d\b","",t) if ":" in text else t
    match=re.search(r"\b(?:на|для)\s+([1-9]\d?)\b(?!\s*(?:тыс|к\b|мын|тенге|тг|\d))",t)
    if match and int(match[1])<=50 and not re.search(r"\d:\d|₸",text[text.find(match[0]):][:len(match[0])+3]):return int(match[1])
    for p in (r"(?:нас|биз|бизге|биздин|адам саны)\s+(\d{1,2})(?!\d)(?:\s|$)",r"\b(\d{1,2})\s*(?:человек|чел|гост|персон|адам|кісі|киси|порци)",r"\b(\d{1,2})\s+адам"):
        m=re.search(p,t)
        if m and 1<=int(m.group(1))<=50:return int(m.group(1))
    for w,n in NUMWORDS.items():
        if w in ("он","торт") and not re.search(r"\b"+w+r" (?:адам|киси|конак|адамбыз|адамбыздар)\w*\b",t):
            continue
        if re.search(r"\b"+norm(w)+r"\b",t) and (has(t,("человек","адам","гост","нас","для","на ","накорм","мага","бирдене")) or norm(w) in ("двоих","троих","четверых","пятерых","двух","трех","шестерых","семерых","восьмерых","девятерых","десятерых")):return n
    return None

def rest_from(t):
    return brand_parts(t)[0]

def dish_terms(t):
    _,t=brand_parts(t)
    t=re.sub(r"\bторт (?=(?:адам|киси|конак|мы[нң])\w*)","",t)
    found=[k for k,v in FOODS.items() if has(t,v)]
    if re.search(r"\b(?:пепперони|пеперони)\b",t):found.append("пепперони")
    if re.search(r"\b(?:борщ|окрошк|гуляш|хинкал|хот дог|пельмен|хачапури|баурсак|боул)\w*",t):
        for root in ("борщ","окрошк","гуляш","хинкал","хот дог","пельмен","боул"):
            if root in t:found.append(root)
    if re.search(r"\b(куриш|рис|риса|рисом)\b",t):found.append("рис")
    return found
def item_matches(item,terms):
    if "суп" in terms and re.search(r"\b(?:гренк\w*|к супу|добавк\w*|сухар\w*)\b",norm(item.name)):return False
    if "плов" in terms and "блюда на компанию" in norm(item.category):return False
    if "пепперони" in terms:
        if not re.search(r"пеп+ерони",norm(item.name)):return False
        terms=[x for x in terms if x!="пепперони"]
    if "роллы" in terms:
        if not japanese(item):return False
        terms=[k for k in terms if k!="роллы"]
        if "курица" in terms:
            if not re.search("куриц|курин|цыплен",norm(item.description)):return False
            terms=[k for k in terms if k!="курица"]
    n=norm(item.name)
    return all((re.search(r"\bрис(?:ом|а)?\b",n) and main(item)) if k=="рис" else (has(n,FOODS.get(k,(k,))) or in_category(item,k)) for k in terms)
def main(item):
    cat=norm(item.category)
    if re.search(r"\b(?:гренки к|ми шки барни|мишки барни|сухарики к|добавка к)\b",norm(item.name)):return False
    return not item.accessory and not has(cat,("соус","гарнир","хлеб","выпечка","закуск","снеки","сладости","пахлава","блюда на компанию"))
def is_side(item):
    return item.accessory or has(norm(item.category),("напит","десерт","салат","чай","лимонад"))
def safe_not_spicy(item):
    return is_mild(item)

@dataclass
class Session:
    guide:Guide=field(default_factory=Guide)
    budget_prompt: BudgetPrompt | None = None
    delivery_extra: str | None = None
    awaiting_earliest: bool = False
    switch_to: Session | None = None
    needs_mild_review: bool = False
    blocked:set=field(default_factory=set)
    language:str="ru"; stage:str="intake"; budget:int|None=None; people:int|None=None
    cuisine:str=""; requested_rest:str|None=None; terms:list=field(default_factory=list)
    restriction:str=""; proposal:dict=field(default_factory=dict); restaurant:str|None=None
    options:list=field(default_factory=list); excluded:set=field(default_factory=set); veg_count:int=0
    mood:str=""; bundle:bool=False; model_used:bool=False; previewed:bool=False; veg_all:bool=False
    pending:dict=field(default_factory=dict)
    extra:DrinkOffer|None=None
    quick_replies:list=field(default_factory=list)
    pause_confirmation:bool=False
    resume_stage:str=""
    seen:set=field(default_factory=set)
    preview_ids:set=field(default_factory=set)
    drink_kind:str=""
    gas:str=""
    dinner:bool=False
    preferred:str=""
    per_person:int|None=None
    asked:set=field(default_factory=set)
    drinks:bool=False
    quote:bool=False
    offer_plain:bool=False
    meal_dessert:bool=False
    lunch:bool=False
    clarify:bool=False
    cart:dict=field(default_factory=dict); upsold:bool=False; upsell_id:str|None=None
    method:str=""; zone:str=""; address:str=""; requested_time:str=""; requested_at:datetime|None=None; payment:str=""
    choices:list=field(default_factory=list); order_id:str=""; notice:str=""
    def say(self,ru,kk):return kk if self.language=="kk" else ru

@lru_cache(maxsize=3)
def _index(items):
    return MenuIndex(items)

class Bot(revisions.Revisions,DeliverySuggestions,BudgetDialogue,MenuGuide,Conversation):
    _safe=staticmethod(safe_not_spicy)
    def __init__(self,items,save_order,clock=aktobe_now):
        self.menu=_index(tuple(items))
        self.history={};self.lookup=None;self.remember=None;self.items=items; self.byid={i.id:i for i in items};self.sessions={};self.lock=threading.RLock()
        self.save_order=save_order;self.clock=clock;self.popular=Counter();self.missing=Counter();self.metrics=Counter();self.recommended=Counter();self.chosen=Counter();self.response_ms=[]
    def session(self,sid):
        if sid not in self.sessions:
            if len(self.sessions)>3000:self.sessions.pop(next(iter(self.sessions)))
            self.sessions[sid]=Session()
        return self.sessions[sid]
    def total(self,s):return sum(self.byid[i].price*q for i,q in s.cart.items())
    def group_total(self,cart):return sum(self.byid[i].price*q for i,q in cart.items())
    def lines(self,cart):
        multiple=len({self.byid[k].restaurant for k in cart})>1
        return "\n".join(f"• {self.byid[i].restaurant+' · ' if multiple else ''}{self.byid[i].name} × {q} — {money(self.byid[i].price*q)}" for i,q in cart.items())
    def snapshot(self,s):
        total=self.total(s); fee=None
        if s.method=="delivery" and s.zone:fee=sum(self.fees(s).values())
        if s.method=="pickup":fee=0
        return {"awaiting_budget":bool(s.budget_prompt and s.budget_prompt.direction),
                "minimum_budget":s.budget_prompt.minimum if s.budget_prompt else None,
                "menu_view":self._menu_view(s),"quick_replies":s.quick_replies,"quote":s.quote,"options":[{"number":idx+1,"restaurant":r,"subtotal":self.group_total(c),"remaining":max(0,s.budget-self.group_total(c)) if s.budget is not None else None,"items":[{"id":i,"name":self.byid[i].name,"qty":q,"price":self.byid[i].price,"restaurant":self.byid[i].restaurant} for i,q in c.items()]} for idx,(r,c) in enumerate(s.options)] if s.stage=="proposal" else [],"model_used":s.model_used,"stage":s.stage,"language":s.language,"budget":s.budget,"people":s.people,"restaurant":s.restaurant,"cart":[{"id":i,"name":self.byid[i].name,"qty":q,"price":self.byid[i].price,"restaurant":self.byid[i].restaurant} for i,q in s.cart.items()],"subtotal":total,"delivery_from":fee,"delivery_by_restaurant":self.fees(s),"order_id":s.order_id}
    def _menu_view(self,s):
        g=s.guide
        if not g.active:return None
        return {"kind":g.last_mode,"topic":g.topic,"focus":g.focus or None,"readonly":g.readonly,
                "items":[{"id":k,"name":self.byid[k].name,"restaurant":self.byid[k].restaurant,
                          "price":self.byid[k].price} for k in g.rows]}

    def _match_name(self,t,restaurant=None):
        # Match whole tokens without compiling hundreds of regexes on each turn.
        if not hasattr(self, "_titles"):
            self._titles=[(i," "+norm(i.name)+" ") for i in self.items if len(norm(i.name))>=3]
        padded=" "+t+" "
        candidates=[i for i,title in self._titles if (not restaurant or i.restaurant==restaurant) and title in padded]
        return max(candidates,key=lambda i:len(norm(i.name)),default=None)
    def _single_item(self,s,t,raw):
        """A menu lookup is a quote. It never commits an order."""
        if t.isdigit():return
        if s.cart or s.stage not in ("intake","budget","people","proposal"):return
        if s.stage=="proposal" and (t in YES or t in NO or t.isdigit()):return
        if contains(t,"етсиз") or has(t,("аллерг","без мяса","вегетар","без глютен","веган","не ем","не надо","не хочу","кроме","удали","десерт на","без таксим","не из","кфс","kfc")) or s.veg_count:return
        if re.search(r"\b(?:и|плюс|пен|жане|мен|обед|ужин|туски|сушнякпен|сусынмен)\b",t) or "+" in raw:return
        info=has(t,("сколько стоит","цена","почем","где дешев","самый дешев","самая дешев","самое дешев","где есть","канша","неше тенге","багасы","кай жерде","кай магазин","ен арзан","бар ма"))
        quantity=re.search(r"\b(\d{1,2})\s*(?:шт\w*|дана\w*|еу|ау|порци\w*)\b",t)
        one=bool(re.search(r"\b(?:1|один|одну|одно|биреу|бир|биреуин)\b",t))
        if not info and (s.people or people_from(raw) or 0)>1 and not quantity:return
        qty=int(quantity[1]) if quantity else 1
        brand=rest_from(t)
        exact=self._match_name(t)
        terms=dish_terms(t)
        if brand=="Wok Point" and "wok point" in t:terms=[k for k in terms if k!="вок"]
        if exact and "wrap" in self.menu.kind[exact.id]:
            terms=[k for k in terms if k!="роллы"]
        if exact and conflict(exact):
            return self._guide_detail(s,exact)
        if exact and len(norm(exact.name).split())==1 and not (info or quantity or one or t==norm(exact.name)):return
        if exact and any(not item_matches(exact,[k]) and k not in norm(exact.name) for k in terms):return
        if not exact and not ((info or one or quantity) and terms):return
        if not 1<=qty<=50:return s.say("Укажите от 1 до 50 порций.","1 мен 50 аралығында порция санын жазыңыз.")
        now=self.clock()
        names=[r.name for r in RESTAURANTS if r.name not in s.blocked and r.available(now,timing.earliest(now)) and (not brand or r.name==brand)]
        key=norm(exact.name) if exact else ""
        alternatives={"поцелуй гейши":"поцелуи гейши","поцелуи гейши":"поцелуй гейши"}
        mild=s.restriction=="nonspicy" or has(t,("без остр","неостр","не остр","ащы емес","ащысыз"))
        pool=[i for i in self.items if i.restaurant in names and not conflict(i) and (not mild or safe_not_spicy(i))]
        if key:
            hits=[i for i in pool if norm(i.name)==key]
        else:
            hits=[i for i in pool if item_matches(i,terms)]
        if not hits:
            if exact:
                return s.say(f"«{exact.name}» не нашёл в доступном меню с этими условиями.",f"«{exact.name}» осы шарттармен қолжетімді мәзірден табылмады.")
            return
        hits.sort(key=lambda i:(i.price,i.id))
        if not brand and key in alternatives:
            hits.extend(i for i in pool if norm(i.name)==alternatives[key])
        if not key and len(hits)>1 and not info and not quantity and not one:return
        limit=budget_from(raw) or s.budget
        s.options=[];s.proposal={};s.stage="intake";s.quote=False
        lines=[]
        for i in hits[:2]:
            cost=qty*i.price
            label=s.say("Похожее блюдо — ","Ұқсас тағам — ") if key and norm(i.name)!=key else ""
            portion=f" ({i.portion})" if i.portion else ""
            price=money(cost) if qty==1 else f"{qty} × {money(i.price)} = {money(cost)}"
            text=f"{label}{i.restaurant} — {i.name}{portion}, {price}."
            if limit is not None and cost>limit:
                lines.append(text+s.say(" Выше бюджета."," Бюджеттен асады."))
                continue
            s.options.append((i.restaurant,{i.id:qty}))
            lines.append(f"{len(s.options)}. "+text)
        if s.options:
            s.stage="proposal";s.quote=True;s.restaurant,s.proposal=s.options[0];s.budget=limit
            if mild:s.restriction="nonspicy"
            if len(s.options)==1:lines.append(s.say("Добавить в корзину?","Себетке қосайын ба?"))
            else:lines.append(s.say("Для добавления выберите 1 или 2.","Себетке қосу үшін 1 немесе 2 деп жазыңыз."))
        elif limit is not None:
            s.budget=limit
            quotes=[(i.restaurant,{i.id:qty}) for i in hits[:2]]
            return self._shortfall(s,min(i.price for i in hits[:2])*qty,"\n".join(lines)+s.say(" Увеличить бюджет?"," Бюджетті арттырайық па?"),quotes)
        return "\n".join(lines)

    def _choices(self,s,restaurant):
        pool=[i for i in self.items if i.restaurant==restaurant and (not s.budget or i.price<=max(0,s.budget-self.total(s)))]
        if s.restriction=="nonspicy":pool=[i for i in pool if safe_not_spicy(i)]
        pool.sort(key=lambda i:(not main(i),i.price,i.name))
        s.choices=[i.id for i in pool[:12]]
        return "\n".join(f"{n+1}. {i.name} — {money(i.price)}" for n,i in enumerate(pool[:12]))
    def _eligible(self,s,open_names):
        names=[s.requested_rest] if s.requested_rest else [r for r in CUISINE_REST.get(s.cuisine,open_names) if r in open_names]
        names=[n for n in names if n in open_names and n not in s.excluded and n not in s.blocked]
        pool=[i for i in self.items if i.restaurant in names and i.id not in s.seen and not conflict(i)]
        if s.restriction=="nonspicy":pool=[i for i in pool if safe_not_spicy(i)]
        if s.cuisine in ("азиат","казах") and not (s.terms or s.bundle or s.meal_dessert):
            pool=[i for i in pool if cuisine_match(i,s.cuisine)]
        if s.cuisine=="детское":pool=[i for i in pool if "детское" in norm(i.category)]
        if s.cuisine=="завтрак":pool=[i for i in pool if in_category(i,"завтрак")]
        if s.meal_dessert:
            return names,[i for i in pool if (lunch(i) and (not s.terms or item_matches(i,s.terms))) or i.category in ("Десерты","Пахлава","Сладости к чаю")]
        if s.bundle:pool=[i for i in pool if in_category(i,"десерт") or in_category(i,"напиток")]
        elif s.terms:pool=[i for i in pool if item_matches(i,s.terms)]
        elif s.mood=="light":
            pool=[i for i in pool if in_category(i,"салат") or in_category(i,"суп")]
        elif s.mood=="sweet":pool=[i for i in pool if in_category(i,"десерт")]
        else:pool=[i for i in pool if main(i)]
        if (s.lunch or s.dinner) and not s.terms and not s.bundle and s.cuisine not in ("детское","завтрак"):
            pool=[i for i in pool if lunch(i) or (s.dinner and i.category in ("Блюда на мангале","Мангал","Бургер","Блюда из печи","Пицца","Пицца/Пиде"))]
        return names,pool
    def _preview(self,s):
        """Give real useful suggestions immediately without requiring a budget."""
        now=self.clock();opened=[r.name for r in RESTAURANTS if r.available(now,timing.earliest(now))]
        _,pool=self._eligible(s,opened)
        if s.veg_count:pool=[i for i in pool if meatless_candidate(i)]
        if pool and not s.veg_count and not s.terms and not s.bundle and not s.meal_dessert and not s.budget:
            if s.cuisine=="казах" and s.people and s.people>=3:
                return self._family_preview(s,pool)
            if s.cuisine=="азиат" and not s.mood:
                venue=next((r for r in CUISINE_REST[s.cuisine] if any(i.restaurant==r for i in pool)),None)
                dishes=[i for i in pool if i.restaurant==venue]
                if dishes:
                    samples=sorted(dishes,key=lambda i:(i.category!="Воккер",not self._safe(i),i.price,i.id))[:2]
                    s.preview_ids={i.id for i in samples}
                    return s.say(f"Советую {venue}. Здесь есть азиатские блюда. ",f"{venue} ұсынамын. Мұнда азиялық тағамдар бар. ")+", ".join(i.name+" — "+money(i.price) for i in samples)+".\n\n"
        if not pool:return s.say("Состав не подтверждён. Уточните у оператора. ","Құрамын нақтылаңыз. ") if s.veg_count else ""
        if s.budget:pool=[i for i in pool if i.price*(s.people or 1)<=s.budget]
        if not pool:return ""
        pool=sorted(pool,key=lambda i:(i.price,i.name))
        seen=set();items=[]
        for i in pool:
            if i.restaurant not in seen:items.append(i);seen.add(i.restaurant)
            if len(items)>=4:break
        for i in pool:
            if len(items)>=4:break
            if i not in items and i.name not in [x.name for x in items]:items.append(i)
        s.preview_ids={i.id for i in items}
        return (s.say("По описанию без мяса, полный состав уточните у кухни. ","Құрамын асханадан нақтылаңыз. ") if s.veg_count else "")+s.say("Вот несколько позиций из меню:\n","Мәзірдегі бірнеше нұсқа:\n")+"\n".join(f"• {i.name} — {money(i.price)} ({i.restaurant})" for i in items)+"\n\n"
    def _family_preview(self,s,pool):
        """A shared dish has a listed weight, not a guaranteed guest count."""
        venue=pool[0].restaurant
        shared=next((i for i in pool if re.fullmatch(r"[1-9]\d{3}\s*гр?",i.portion)),None)
        individual=min((i for i in pool if "бешбармак" in norm(i.name)),key=lambda i:i.price,default=None)
        items=[i for i in (shared,individual) if i] or pool[:2]
        s.preview_ids={i.id for i in items}
        lines=[s.say(f"Советую {venue} — здесь готовят блюда казахской кухни.",
                     f"{venue} ұсынамын. Мұнда қазақтың ұлттық тағамдарын дайындайды.")]
        for i in items:
            if i is shared:
                lines.append(s.say(f"На общий стол — {i.name}, {i.portion} за {money(i.price)}. Сколько человек наедятся, в меню не указано.",
                                   f"Ортаға — {i.name}, {i.portion}, бағасы {money(i.price)}. Неше адамға жететіні көрсетілмеген."))
            else:
                lines.append(f"{i.name} — {money(i.price)} × {s.people} = {money(i.price*s.people)}.")
        return "\n".join(lines)+"\n\n"

    def _drinks(self,s,name):
        if s.drink_kind:return self._beverages(s,[name],s.drink_kind,s.gas)
        return sorted((i for i in self.items if i.restaurant==name and i.category in ("Напитки","Прохладительные напитки","Холодные напитки","Лимонады") and (s.restriction!="nonspicy" or safe_not_spicy(i))),key=lambda i:i.price)

    def _drink_quote(self,s):
        name,food=s.options[0]
        s.options=[(name,food)]
        if not REST[name].available(self.clock(),self.clock()+timedelta(minutes=60)):
            return s.say("Ресторан уже закрывается. Напишите «другие варианты».","Мейрамхана жабылғалы жатыр. «Басқа нұсқа» деп жазыңыз.")
        drinks=self._drinks(s,name)
        if not drinks:return s.say(f"В {name} не нашёл подходящего напитка. Оставил заказ без изменений.",f"{name} мәзірінен лайықты сусын таппадым. Тапсырыс өзгерген жоқ.")
        d=drinks[0];qty=s.people or 1
        cost=self.group_total(food);total=cost+qty*d.price
        msg=s.say(f"В {name} есть {d.name} по {money(d.price)}. Еда {money(cost)} + напитки ×{qty} = {money(total)}.",f"{name} мәзірінде {d.name} бар. Біреуі {money(d.price)}. Тамақ {money(cost)}, әр адамға бір сусыннан қосқанда барлығы {money(total)}.")
        if s.budget is not None and total>s.budget:
            gap=money(total-s.budget)
            s.quick_replies=[s.say("Без напитков","Сусынсыз"),s.say("Другой вариант","Басқа нұсқа"),f"Бюджет {total}"]
            return msg+s.say(f" Не хватает {gap}. Можно взять только еду или изменить бюджет.",f" Тағы {gap} керек. Тек тамақты аламыз ба, әлде бюджетті өзгертеміз бе?")
        with_drink=dict(food);with_drink[d.id]=with_drink.get(d.id,0)+qty
        s.options=[(name,food),(name,with_drink)]
        return msg+s.say(" 1 — только еда, 2 — с напитками."," 1 — тек тамақ, 2 — сусынмен бірге.")

    def _too_soon(self,s,t,raw):
        now=self.clock()
        slots=checkout(t,raw)
        names=list(self.groups(s)) or [v for v in [rest_from(t) or s.requested_rest] if v]
        delivery=slots.get("method",s.method)!="самовывоз" and (s.method!="pickup" or slots.get("method")=="доставка")
        if not s.cart and not s.options:
            s.people=people_from(raw) or s.people
            s.budget=budget_from(raw) or s.budget
            s.terms=dish_terms(t) or s.terms
            s.requested_rest=rest_from(t) or s.requested_rest
            s.cuisine=next((k for k,v in CUISINES.items() if has(t,v)),s.cuisine)
            if rules.MILD.search(t):s.restriction="nonspicy"
            s.pending.update({k:v for k,v in slots.items() if k!="time"})
            if not names and (s.cuisine or s.terms):
                venues=[s.requested_rest] if s.requested_rest else CUISINE_REST.get(s.cuisine,REST)
                candidates={i.restaurant for i in self.items if i.restaurant in venues and i.restaurant not in s.blocked
                            and not conflict(i) and item_matches(i,s.terms) and (not s.restriction or self._safe(i))}
                best=min(((win[1],v) for v in candidates if (win:=timing.next_window(now,[v],delivery))),default=None)
                if best:names=[best[1]]
        s.awaiting_earliest=(s.stage=="time" and timing.possible(now,names,delivery))
        result=s.say("За это время не успеем. Нужно минимум 60 минут. ","Үлгермейміз. Кемінде 60 минут қажет. ")
        result+=timing.next_hint(s,now,names,delivery)
        if s.awaiting_earliest:return result+s.say(" Подойдёт?", " Келе ме?")
        if not s.cart and not s.options and s.people and s.budget and (s.terms or s.cuisine) and timing.possible(now,names,delivery):
            return result+"\n"+self._recommend(s)
        return result

    def _closed(self,s,venue):
        now=self.clock()
        delivery=s.pending.get("method")=="доставка" or s.method=="delivery"
        hint=timing.next_hint(s,now,[venue] if venue else [],delivery)
        if not venue:
            msg=s.say("Сейчас все рестораны закрыты или не успеют за 60 минут. ",
                      "Қазір барлық мейрамханалар жабық немесе 60 минутта үлгермейді. ")+hint
            return self._closed_budget(s,now,delivery,msg)
        reason=s.say(f"{venue} закрыт или не успеет приготовить заказ. ",f"{venue} жабық немесе дайындап үлгермейді. ")+hint
        if s.terms and not (s.cart or s.options or s.veg_count or s.meal_dessert or s.bundle):
            return self._alternative(s,reason,s.terms,venue)
        return reason

    def _unknown_dish(self,plain,terms,venue=None):
        title=rules.title_request(plain)
        if title and terms:
            # A word can be a drink's title and still not exist among rolls.
            if not any((not venue or i.restaurant==venue) and item_matches(i,terms) and
                       title in norm(i.name+" "+i.category) for i in self.items):
                return True
        return rules.unknown_food(plain,tuple(self.items),terms)

    def _missing_request(self,s,t,raw,foreign):
        venue,plain=brand_parts(t)
        terms=dish_terms(plain)
        self.missing["Другой ресторан" if foreign else " + ".join(terms)[:65] or "Другие блюда"]+=1
        reason=s.say("Такого ресторана нет в базе MK Family.", "Мұндай мейрамхана MK Family тізімінде жоқ.") if foreign else (
            s.say(f"В {venue} не нашёл такого блюда.", f"{venue} мәзірінен мұндай тағам таппадым.") if venue else
            s.say("Такого блюда в меню не нашёл.", "Мәзірден мұндай тағам таппадым."))
        if s.cart or s.options or s.guide.active:
            return reason+s.say(" Текущий выбор сохранён.", " Таңдауыңыз сақталды.")
        s.people=people_from(raw) or s.people
        s.budget=budget_from(raw) or s.budget
        if rules.MILD.search(t):s.restriction="nonspicy"
        return self._alternative(s,reason,terms,venue)

    def _alternative(self,s,reason,terms,preferred):
        """A replacement is priced against the guest count and requires a separate yes."""
        n=s.people or 1
        if s.veg_count or s.meal_dessert or s.bundle:
            return reason+s.say(" Ограничения сохранил. Уточнить у оператора?", " Талаптарыңыз сақталды. Оператордан сұрайын ба?")
        now=self.clock()
        available={r for r in REST if r not in s.blocked and r not in s.excluded and
                   timing.possible(now,[r],s.pending.get("method")=="доставка")}
        if not available:
            return reason if re.search(r"\d\d:\d\d",reason) else reason+" "+timing.next_hint(s,now,[],s.pending.get("method")=="доставка")
        pool=[i for i in self.items if i.restaurant in available and not conflict(i) and
              (not s.restriction or self._safe(i)) and i.id not in s.seen]
        # First try the same dish elsewhere, then the same family, then a main dish.
        matches=[i for i in pool if terms and item_matches(i,terms)]
        if not matches and terms:
            matches=[i for i in pool if item_matches(i,terms[:1])]
        if not matches:
            matches=[i for i in pool if lunch(i) and main(i)]
        if not matches:return reason
        def score(i):
            return (bool(s.budget and n*i.price>s.budget),i.restaurant!=preferred,
                    "пицца" in terms and i.restaurant!="Wok Point",
                    "пицца" in terms and "маргарита" not in norm(i.name),i.price,i.id)
        item=min(matches,key=score)
        if s.budget and n*item.price>s.budget:item=min(matches,key=lambda i:i.price)
        cost=n*item.price
        quote=(item.restaurant,{item.id:n})
        s.requested_rest=None
        s.terms=[]
        s.restaurant=None
        s.stage="intake"
        s.options=[]
        s.proposal={}
        s.quote=False
        s.budget_prompt=None
        text=reason+"\n"+s.say("Вместо этого могу предложить ","Басқа нұсқа — ")+item.name+f" ({item.restaurant}) — "+money(item.price)
        if n>1:text+=f" × {n} = {money(cost)}"
        if s.budget and cost>s.budget:
            return self._shortfall(s,cost,text+s.say(". Это выше бюджета. Увеличить лимит?",". Бюджеттен асады. Соманы арттырайық па?"),[quote])
        s.options=[quote]
        s.restaurant,s.proposal=quote
        s.stage="proposal"
        s.quote=True
        return text+s.say(". Подойдёт?",". Келе ме?")

    def _multi_offer(self,s,parts,t,raw):
        """Each clause must refer to its own menu. Never charge for a substitute by default."""
        now=self.clock()
        mild=s.restriction=="nonspicy" or rules.MILD.search(t)
        delivery=checkout(t,raw).get("method")=="доставка"
        cart=Counter()
        notes=[]
        for part in parts:
            name,plain=brand_parts(part)
            qty=rules.food_units(part)
            if not qty:return [],s.say("Для одного блюда можно указать от 1 до 50 порций.","Бір тағамға 1–50 порция таңдаңыз.")
            if name in s.blocked:return [],s.say(f"{name} исключён.",f"{name} алынып тасталды.")
            if not timing.possible(now,[name],delivery):
                return [],s.say(f"{name} закрыт или не успеет. ",f"{name} жабық немесе үлгермейді. ")+timing.next_hint(s,now,[name],delivery)
            pool=[i for i in self.items if i.restaurant==name and not conflict(i)
                  and (not s.veg_count or meatless_candidate(i)) and (not mild or self._safe(i))]
            terms=dish_terms(plain)
            exact=self._match_name(plain,name)
            if exact and (not terms or len(norm(exact.name).split())>1):
                exact_hits=[i for i in pool if norm(i.name)==norm(exact.name)]
            else:exact_hits=[]
            hits=exact_hits or [i for i in pool if terms and item_matches(i,terms)]
            if not exact_hits and self._unknown_dish(plain,terms,name):hits=[]
            if not hits:
                self.missing[name+" "+" ".join(terms)]+=1
                sweet=any(x in terms for x in ("торт","медовик","чизкейк","пирожное","пахлава"))
                possible=[i for i in pool if (in_category(i,"десерт") if sweet else terms and item_matches(i,terms[:1]))]
                if not possible:possible=[i for i in pool if lunch(i)]
                if not possible:return [],s.say(f"В {name} сейчас нет подходящего блюда.",f"{name} мәзірінде сәйкес тағам жоқ.")
                alternative=min(possible,key=lambda i:(sweet and "чизкейк" not in norm(i.name),i.price,i.id))
                notes.append(s.say(f"В {name} точного совпадения не нашёл. Предлагаю замену — {alternative.name}.",
                                   f"{name} мәзірінен дәл осыны таппадым. Орнына {alternative.name} ұсынамын."))
                hits=[alternative]
            cart[min(hits,key=lambda i:(i.price,i.id)).id]+=qty
        if mild:s.restriction="nonspicy"
        return [(rest_from(parts[0]),dict(cart))],("\n".join(notes)+"\n" if notes else "")

    def _recommend(self,s):
        s.budget_prompt = None
        for term in s.terms or [s.cuisine or s.requested_rest or s.mood or "Общий подбор"]:self.popular[term[:80]]+=1
        now=self.clock();earliest=timing.earliest(now)
        opened=[r.name for r in RESTAURANTS if r.available(now,earliest)]
        if not opened:return self._closed(s,s.requested_rest)
        if s.requested_rest and s.requested_rest not in opened:
            r=s.requested_rest;s.requested_rest=None
            return self._closed(s,r)
        names,pool=self._eligible(s,opened)
        if not pool:
            self.missing[" + ".join(s.terms)[:80] or s.cuisine or s.mood or "Общий подбор"]+=1
            _,later=self._eligible(s,list(REST))
            if later:
                delivery=s.pending.get("method")=="доставка" or s.method=="delivery"
                best=min(((win[1],v) for v in {i.restaurant for i in later} if (win:=timing.next_window(now,[v],delivery))),default=None)
                if best:
                    return s.say(f"Среди открытых ресторанов вариантов нет. {best[1]} закрыт или не успеет. ",
                                 f"Әзірге қолжетімді нұсқа жоқ. {best[1]} жабық немесе үлгермейді. ")+timing.next_hint(s,now,[best[1]],delivery)
            if s.terms and not s.veg_count and not s.seen and not s.bundle and not s.meal_dessert:
                return self._alternative(s,s.say("В открытых ресторанах по этим условиям блюдо не нашёл.", "Ашық мейрамханалардан осы сұранысқа сай тағам таппадым."),s.terms,s.requested_rest)
            return s.say("По этим условиям не нашёл подходящих позиций в открытых ресторанах. Могу поискать в других ресторанах или по другой категории. Не буду придумывать блюда.","Осы шарттарға сәйкес ашық мейрамханалардан тағам табылмады. Басқа мейрамхана не санат ұсынамын. Ойдан тағам қоспаймын.")
        people=s.people or 1; budget=s.budget
        if s.veg_count>people:
            return s.say("Число гостей без мяса больше общего числа гостей. Уточните количество.","Ет жемейтін қонақ саны жалпы саннан көп. Нақтылаңыз.")
        candidates=[]
        minimum_pair=None
        for name in names:
            menu=[i for i in pool if i.restaurant==name]
            if not menu:continue
            if s.meal_dessert:
                mains=[i for i in menu if lunch(i) and (not s.veg_count or meatless_candidate(i))]
                sweets=[i for i in menu if i.category in ("Десерты","Пахлава","Сладости к чаю") and (not s.veg_count or meatless_candidate(i))]
                pairs=[((a.price+d.price)*people,a,d) for a in mains for d in sweets]
                if not pairs:continue
                cheapest=min(pairs,key=lambda z:z[0])
                if minimum_pair is None or cheapest[0]<minimum_pair[0]:minimum_pair=cheapest
                allowed=[pair for pair in pairs if budget is None or pair[0]<=budget]
                if allowed:
                    for mode,target in [("balanced",(budget or cheapest[0])*.9),("economy",0)]:
                        _,a,d=min(allowed,key=lambda z:abs(z[0]-target))
                        candidates.append((name,{a.id:people,d.id:people},mode))
                continue
            for mode in ("balanced","economy","premium"):
                cart=tea_bundle(menu,people,budget) if s.bundle and not s.veg_count else build_basket(menu,people,budget,s.veg_count,mode)
                if (mode=="balanced" and people==2 and budget and name=="Wok Point" and s.cuisine=="азиат"
                        and not (s.terms or s.drinks or s.veg_count or s.bundle or s.mood=="light")):
                    cart=asian_pair(menu,budget,self._safe) or cart
                if cart and all(cart!=old[1] for old in candidates):candidates.append((name,cart,mode))
        if not candidates and s.meal_dessert:
            if minimum_pair is None:return s.say("Не нашёл основное блюдо и десерт вместе по этим условиям. Изменить запрос?","Осы шарттармен негізгі тағам мен десертті бірге таба алмадым. Басқа нұсқа іздейік пе?")
            s.offer_plain=True
            cost,a,d=minimum_pair
            detail=f"{a.restaurant}: {a.name} × {people} + {d.name} × {people} = {money(cost)}."
            return self._shortfall(s,cost,s.say(f"В общий бюджет {money(budget)} не укладываемся. Самый доступный подходящий набор — ","Жалпы бюджет жеткіліксіз. Ең арзан сәйкес жинақ — ")+detail+s.say(" Искать без десерта?"," Десертсіз іздейін бе?"))
        if not candidates:
            if s.veg_count:return s.say("Не удалось собрать набор с таким числом гостей и без явно указанного мяса в рамках бюджета. Состав неполный; могу передать оператору для уточнения.","Осы бюджет пен етсіз қонақ санына сай жинақ табылмады. Құрамы толық емес; оператор нақтылай алады.")
            if s.bundle:
                viable = [tea_bundle([i for i in pool if i.restaurant==r],people,None,minimum=True) for r in names]
                low = min((self.group_total(c) for c in viable if c),default=None)
                if low is None:
                    return s.say("Здесь не нашёл десерт с чаем или кофе. Выбрать только десерт?", "Десерт пен шай не кофе бірге табылмады. Тек десерт таңдайық па?")
                return self._shortfall(s,low,s.say(
                    f"Десерт с чаем или кофе на {people} чел. стоит от {money(low)}. Увеличить бюджет или выбрать только десерты?",
                    f"{people} адамға десерт пен шай не кофе кемінде {money(low)} тұрады. Бюджетті арттырамыз ба, әлде тек десерт аламыз ба?"))
            i=min(pool,key=lambda x:x.price)
            needed=i.price*people
            gap=money(needed-budget)
            affordable=""
            # Never present bread or a side as a full meal for a group.
            if not (s.terms or s.cuisine or s.veg_count or s.bundle or s.meal_dessert or s.mood):
                small=[x for x in self.items if x.restaurant in names and x.price<=budget and
                       x.category in ("Хлеб","Выпечка","Выпечка и хлеб") and not conflict(x)
                       and (not s.restriction or self._safe(x))]
                if small:
                    side=min(small,key=lambda x:(x.restaurant!=i.restaurant,-x.price,x.id))
                    affordable=s.say(f"Хватит, например, на 1 шт. «{side.name}» в {side.restaurant} за {money(side.price)}. ",
                                     f"Мысалы, {side.restaurant} мәзіріндегі «{side.name}» бір данасына жетеді — {money(side.price)}. ")
            return self._shortfall(s,needed,s.say(
                f"На {money(budget)} подобрать по порции на {people} чел. не получится. {affordable}Минимум на всех — {i.name} в {i.restaurant}, {money(i.price)} × {people} = {money(needed)}. Не хватает {gap}. Увеличить бюджет или изменить запрос?",
                f"{money(budget)} бюджетке {people} порция табылмады. {affordable}Ең арзан нұсқа — {i.name} ({i.restaurant}), {money(i.price)} × {people} = {money(needed)}. Тағы {gap} керек. Бюджетті арттырамыз ба, әлде басқа тағам таңдаймыз ба?"))
        # Rotate comparable balanced menus only. Explicit brands and constraints stay hard filters.
        target=(budget or min(self.group_total(c) for _,c,_ in candidates))*(.90 if s.meal_dessert else .82)
        def distance(x):return abs(self.group_total(x[1])-target)
        best=min(distance(x) for x in candidates if x[2]=="balanced")
        tolerance=max(150,target*.14)
        def rank(x):
            gap=distance(x)
            tier=0 if gap<=best+tolerance else gap
            return (x[2]!="balanced",tier,self.recommended[x[0]],gap,-len(x[1]),x[0])
        ranked=sorted(candidates,key=rank)
        if s.cuisine=="азиат" and not s.terms:
            ranked.sort(key=lambda x:(x[2]!="balanced", bool(budget and self.group_total(x[1]) < .70*budget), x[0]!="Wok Point"))
        if s.drinks and budget:
            def fits(option):
                name,cart,_=option
                return any(self.group_total(cart)+people*i.price<=budget for i in self._drinks(s,name))
            ranked.sort(key=lambda option:(not fits(option),not self._drinks(s,option[0])))
        first=ranked[0];chosen=[(first[0],first[1])];seen={first[0]}
        # Economy option must also match every constraint. Prefer another restaurant.
        cheaper=[x for x in ranked if x[0] not in seen and x[2]=="economy"]
        if cheaper:
            name,cart,_=min(cheaper,key=lambda x:(self.group_total(x[1]),self.recommended[x[0]],x[0]))
            chosen.append((name,cart));seen.add(name)
        for name,cart,mode in ranked:
            if len(chosen)>=2:break
            if name in seen:continue
            chosen.append((name,cart));seen.add(name)
        if len(chosen)<2:
            for name,cart,mode in ranked:
                if (name,cart) not in chosen:chosen.append((name,cart))
                if len(chosen)==2:break
        s.options=chosen;s.restaurant,s.proposal=chosen[0];s.stage="proposal"
        for r,_ in chosen:self.recommended[r]+=1
        title=s.say(f"На {people} чел. подойдут такие блюда:",f"{people} адамға мынадай нұсқалар бар")
        parts=[title]
        for n,(name,cart) in enumerate(chosen,1):
            total=self.group_total(cart)
            left=s.say(f" · остаток {money(budget-total)}",f" · қалғаны {money(budget-total)}") if budget is not None else ""
            label=s.say(" · экономнее"," · үнемді") if n==2 and total<self.group_total(chosen[0][1]) else ""
            info=REST[name]
            reason=s.say(f"{info.cuisine.capitalize()}. Подбор на {people} чел.",f"{info.cuisine_kk}. {people} адамға есептелген.")
            if s.meal_dessert:reason=s.say(f"На каждого — основное блюдо и десерт. Общий итог на {people} чел. указан выше.",f"{people} адамға бір-бір негізгі тағам мен десерттен.")
            elif s.dinner:reason=s.say("На ужин — по одному основному блюду на каждого.","Кешкі асқа әр адамға бір негізгі тағамнан.")
            elif s.lunch:reason=s.say(f"На обед подобрал основные блюда на {people} чел.",f"Түскі асқа {people} адамға негізгі тағамдар таңдадым.")
            if s.cuisine=="азиат" and not s.terms:
                reason=s.say("Паназиатская кухня" if name=="Wok Point" else "Есть блюда азиатской кухни",
                             "Паназиялық асхана" if name=="Wok Point" else "Мұнда азиялық тағамдар бар")
                address=info.available(now,earliest)
                if address:reason+=" · "+address
                reason+="."
            elif s.cuisine=="детское":
                reason=s.say("Выбрал блюда из детского меню ресторана.", "Мейрамхананың балалар мәзірінен таңдадым.")
            elif s.cuisine=="казах":
                reason=s.say("Национальная казахская кухня. На каждого по порции.", "Ұлттық қазақ асханасы. Әр адамға бір порция.")
            elif s.terms and len(s.terms)==1 and not s.meal_dessert and not s.bundle and s.terms[0] in ("бешбармак","куырдак"):
                reason=s.say(f"В меню есть {s.terms[0]} на каждого. "+info.cuisine.capitalize()+".",
                             "Мәзірде сұраған тағамыңыз бар. Әр адамға бір порция.")
            elif s.mood=="light" and not s.terms and not s.meal_dessert:
                reason=s.say("Для лёгкого перекуса выбрал супы или салаты из меню.", "Жеңіл асқа мәзірден сорпа немесе салат таңдадым.")
            if s.restriction=="nonspicy":reason+=s.say(" По меню без острого."," Мәзір бойынша ащы емес.")
            summary=compact_lines(cart,self.byid)
            if people>=4 and not s.bundle and not s.meal_dessert:
                summary=" + ".join(f"{self.byid[k].name} {money(self.byid[k].price)} × {q}" for k,q in cart.items())
                if s.lunch and not s.terms:
                    reason=s.say(f"На обед по порции на каждого. {info.cuisine.capitalize()}.",f"Түскі асқа әр адамға бір порциядан. {info.cuisine_kk}.")
            if s.cuisine=="азиат" and not s.terms:
                summary=" + ".join(f"{self.byid[k].name} {money(self.byid[k].price)}"+(f" × {q}" if q>1 else "") for k,q in cart.items())
            parts.append(f"{n}. {name} — {money(total)}{left}{label}\n{reason}\n"+summary)
        if s.drinks:
            quote=self._drink_quote(s)
            return parts[1]+"\n"+quote
        if len(chosen)==1:
            parts.append(s.say("Подходит? Напишите «да» или измените пожелания.","Ұнаса, «иә» деп жазыңыз. Қалауыңызды өзгерте аласыз."))
        else:parts.append(s.say(f"Выберите номер от 1 до {len(chosen)} или напишите «другие варианты». «Да» — принять первый.","Қайсысы ұнады? 1 немесе 2 деп жазыңыз. Қаласаңыз, басқа нұсқа да қараймын."))
        if s.veg_count:parts.append(s.say(f"Для {s.veg_count} гостей подобраны позиции, где в описании явно не указано мясо/рыба. Полный состав и отсутствие следов не подтверждены — уточнит оператор.",f"{s.veg_count} қонаққа сипаттамасында ет/балық көрсетілмеген тағамдар таңдалды. Толық құрамын оператор нақтылайды."))
        if s.restriction=="nonspicy":parts.append(s.say("Острота по описанию меню; кухней не подтверждена.","Ащылық мәзір сипаттамасына сай; асхана растаған жоқ."))
        return "\n\n".join(parts)
    def _mild_followup(self,s):
        say=s.say
        s.restriction="nonspicy"
        s.extra=None
        def mild(cart):
            return all(self._safe(self.byid[k]) for k in cart)
        if s.cart:
            if s.stage=="confirm":s.pause_confirmation=True
            if not mild(s.cart):
                s.needs_mild_review=True
                s.quick_replies=[say("Другой вариант","Басқа нұсқа"),say("Корзина","Себет")]
                return say("В корзине не все блюда отмечены как неострые. Подберу замену по запросу «другой вариант».",
                           "Себеттегі барлық тағамның ащы емес екені расталмады. «Басқа нұсқа» деп жазсаңыз, ауыстыратын тағам іздеймін.")
            return self._resume(s,say("В корзине все блюда по меню неострые. Оператор уточнит у кухни.",
                                      "Мәзір бойынша себеттегі тағамдар ащы емес. Оператор асханадан нақтылайды."))
        valid=[(name,c) for name,c in s.options if mild(c)]
        if valid and valid[0]==s.options[0]:
            s.options=valid
            s.restaurant,s.proposal=valid[0]
            lines=[say("Да, в первом варианте все блюда отмечены в меню как неострые. При оформлении оператор уточнит у кухни.",
                       "Иә, мәзір бойынша бірінші нұсқадағы тағамдар ащы емес. Оператор асханадан нақтылайды.")]
            for n,(venue,cart) in enumerate(valid,1):
                lines.append(f"{n}. {venue} · {money(self.group_total(cart))}\n"+self.lines(cart))
            lines.append(say("Оформляем? Можно указать доставку и время.","Рәсімдейік пе? Жеткізу уақытын жаза аласыз."))
            return "\n".join(lines)
        s.options=[];s.proposal={};s.stage="intake"
        if s.quote:
            s.quote=False
            if valid:
                s.options=valid;s.stage="proposal";s.quote=True
                s.restaurant,s.proposal=valid[0]
                return self._guide_return(s)
            return say("В этом предложении острота не исключена. Какое другое блюдо поискать без острого?",
                       "Бұл тағам ащы болуы мүмкін. Басқа қандай ащы емес тағам іздейік?")
        return say("Первый набор не подходит. Подобрал без острого.\n",
                   "Бірінші жинақ сәйкес келмейді. Ащы емес тағамдарды таңдадым.\n")+self._recommend(s)

    def _upsell(self,s):
        s.stage="method"
        if not s.upsold and s.cart and not s.veg_count and not s.restriction=="spicy":
            s.upsold=True;remaining=(s.budget-self.total(s)) if s.budget is not None else 3000
            pool=[i for i in self.items if i.restaurant==s.restaurant and i.id not in s.cart and not conflict(i) and (in_category(i,"напиток") or in_category(i,"десерт") or in_category(i,"салат")) and i.price<=remaining and (s.restriction!="nonspicy" or safe_not_spicy(i))]
            if all('drinks' in self.menu.kind[k] for k in s.cart):
                pool=[i for i in pool if 'drinks' not in self.menu.kind[i.id] and in_category(i,'десерт')]
            # Complement food: tea with plov, ayran/cola with doner; otherwise drink.
            names=norm(" ".join(self.byid[i].name for i in s.cart))
            pref=("чай","шай") if has(names,("плов","палау")) else ("айран","кола","cola") if "донер" in names else ("напит","чай","лимонад")
            if pool:
                chosen=min(pool,key=lambda i:(not has(norm(i.name),pref),not in_category(i,"напиток"),i.price))
                s.upsell_id=chosen.id;s.stage="upsell"
                source=(chosen.restaurant+" · ") if len(self.groups(s))>1 else ""
                return source+s.say(f"К блюдам можно добавить {chosen.name} — {money(chosen.price)}. Добавить? (да / нет)",f"Қосымша {chosen.name} — {money(chosen.price)}. Қосамыз ба? (иә / жоқ)")
        return (s.say("В меню Friday нет напитков, салатов и десертов. ","Friday мәзірінде сусын, салат және десерт жоқ. ") if s.restaurant=="Friday" else "")+s.say("Как получить заказ: доставка или самовывоз?","Өзіңіз алып кетесіз бе, әлде жеткізіп берейік пе?")
    def _cart_edit(self,s,t,raw):
        remove=has(t,("удали","убери","убрать","удалить","алып таста","алыптаста"))
        add=has(t,("добавь","добавить","добав","кос","тағы","тагы","алу","алам")) and not (s.stage=="upsell" and t in YES)
        if not (remove or add):return None
        if not s.restaurant:return s.say("Сначала выберите ресторан.","Қай мейрамханадан тапсырыс бересіз?")
        m=re.search(r"\b(\d{1,2})\b",t)
        item=self._match_name(t,s.restaurant)
        if not item:
            clean=re.sub(r"\b(удали|убери|убрать|удалить|добавь|добавить|добав|кос|тагы|алу|алам|алып|таста|шт|штук|порции|порцию)\b"," ",t)
            terms=dish_terms(clean)
            matches=[i for i in self.items if i.restaurant==s.restaurant and terms and item_matches(i,terms)]
            if remove:matches=[i for i in matches if i.id in s.cart]
            if len(matches)==1:item=matches[0]
            elif matches:return s.say("Уточните точное название блюда: ","Тағамның нақты атауын таңдаңыз: ")+", ".join(i.name for i in matches[:5])
        if not item and m and 1<=int(m.group(1))<=len(s.choices):item=self.byid[s.choices[int(m.group(1))-1]]
        if not item:return s.say("Не нашёл такую позицию. Напишите полное название или «меню».","Мұндай позиция табылмады. Толық атауын немесе «мәзір» деп жазыңыз.")
        qty=1
        q=re.search(r"(\d{1,2})\s*(?:шт|штук|порци|дана)",t)
        if q:qty=max(1,min(50,int(q.group(1))))
        if remove:
            s.cart[item.id]=max(0,s.cart.get(item.id,0)-qty)
            if not s.cart[item.id]:s.cart.pop(item.id,None)
        else:
            total=self.total(s)+item.price*qty
            if s.budget is not None and total>s.budget:return s.say(f"Добавление превышает бюджет: {money(total)}. Сначала увеличьте бюджет.",f"Қосу бюджеттен асады: {money(total)}. Алдымен бюджетті арттырыңыз.")
            if s.veg_count and not meatless_candidate(item):return s.say("В заказе есть гости без мяса. Для нового блюда уточните состав через оператора.", "Ет жемейтін қонақтар бар. Жаңа тағам құрамын оператордан нақтылаңыз.")
            if s.restriction=="nonspicy" and not safe_not_spicy(item):return s.say("Не могу подтвердить, что блюдо неострое. Попросите оператора уточнить.","Тағамның ащы емес екенін растай алмаймын. Оператордан нақтылаңыз.")
            s.cart[item.id]=s.cart.get(item.id,0)+qty
        s.pending.clear();s.stage="method" if s.cart else "intake";s.method="";s.zone="";s.requested_time="";s.payment=""
        s.address="";s.requested_at=None
        if not s.cart:
            s.restaurant=None;s.choices=[];s.terms=[];s.requested_rest=None
            return s.say("Корзина пуста. Что подобрать?","Себет бос. Не таңдаймыз?")
        return s.say("Корзина обновлена:\n","Себет жаңартылды:\n")+self.lines(s.cart)+"\n"+s.say(f"Итого: {money(self.total(s))}. Доставка или самовывоз?",f"Барлығы: {money(self.total(s))}. Жеткізу немесе алып кету?")
    def _time(self,s,raw):
        now=self.clock();earliest=timing.earliest(now)
        t=norm(raw);match=re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b",raw)
        if has(t,("как можно скорее","ближайш","сейчас","скорее","тез","казир","жакын","asap")):at=earliest
        elif match:
            at=now.replace(hour=int(match.group(1)),minute=int(match.group(2)),second=0,microsecond=0)
            # Earlier today is not silently interpreted as tomorrow.
            if has(t,("завтра","ертен")):at+=timedelta(days=1)
        else:return s.say("Напишите время в формате ЧЧ:ММ или «как можно скорее».","Уақытты СС:ММ форматында немесе «тез» деп жазыңыз.")
        earliest_display=earliest.replace(second=0,microsecond=0)+(timedelta(minutes=1) if earliest.second or earliest.microsecond else timedelta())
        if not timing.possible(now,self.groups(s),s.method=="delivery"):
            return timing.unavailable(s,now,self.groups(s))
        if at<earliest:
            s.awaiting_earliest=True
            s.quick_replies=[s.say("Как можно скорее","Тез"),s.say("Самовывоз","Алып кету")] if s.method=="delivery" else [s.say("Как можно скорее","Тез")]
            return s.say(f"Нужно минимум 60 минут. Ближайшее время — {earliest_display:%H:%M}. Подойдёт? Напишите это время либо «как можно скорее».",f"Кемінде 60 минут қажет. Ең жақын уақыт — {earliest_display:%H:%M}. Осы уақытты немесе «тез» деп жазыңыз.")
        if not s.restaurant or not all(REST[name].available(now,at) for name in self.groups(s)):
            s.awaiting_earliest=True
            return s.say("К этому времени ресторан уже не успеет. ","Мейрамхана осы уақытқа үлгермейді. ")+timing.next_hint(s,now,self.groups(s),s.method=="delivery")+s.say(" Подойдёт?"," Келе ме?")
        if s.method=="delivery":
            minutes=at.hour*60+at.minute;now_minutes=now.hour*60+now.minute
            if not timing.delivery_window(now,at,self.groups(s)):
                s.awaiting_earliest=True
                return timing.hours(s)+" "+timing.next_hint(s,now,self.groups(s))+s.say(" Подойдёт?"," Келе ме?")
        s.requested_time=at.strftime("%d.%m %H:%M");s.requested_at=at;s.stage="payment"
        return s.say(f"Время: {s.requested_time}. Оплата — картой или наличными? Это тест, платежей не будет.",f"Уақыт: {s.requested_time}. Картамен немесе қолма-қол төлейсіз бе? Бұл тест, нақты төлем жоқ.")
    def breakdown(self,s):
        fees=self.fees(s)
        rows=[]
        for name,subtotal in self.groups(s).items():
            fee=fees.get(name,0)
            text=s.say(f"доставка от {money(fee)}",f"жеткізу {money(fee)} бастап") if fee else s.say("бесплатно","тегін")
            rows.append(f"{name} · {money(subtotal)} + {text}")
        if any(fees.values()):
            rows.append(s.say("Точный тариф уточнит оператор.", "Нақты ақысын оператор растайды."))
        return "\n".join(rows)
    def _summary(self,s):
        total=self.total(s);s.stage="confirm"
        if s.method=="pickup":
            delivery=s.say("Самовывоз: 0 ₸","Алып кету: 0 ₸");estimate=money(total)
            address=REST[s.restaurant].available(self.clock(),self.clock()+timedelta(minutes=60)) or REST[s.restaurant].locations[0][0]
        else:
            fee=sum(self.fees(s).values());free=not fee
            delivery=s.say("Доставка: бесплатно" if free else f"Доставка: от {money(fee)} (точную цену уточнит оператор)", "Жеткізу: тегін" if free else f"Жеткізу: {money(fee)} бастап (нақты бағасын оператор айтады)")
            estimate=money(total+fee) if free else s.say("от "+money(total+fee),money(total+fee)+" бастап");address=s.address
        if s.method=="pickup":address=" / ".join(name+" · "+str(REST[name].available(self.clock(),s.requested_at)) for name in self.groups(s))
        elif len(self.groups(s))>1:delivery=self.breakdown(s)
        return s.say("Проверьте тестовый заказ:","Тест тапсырысын тексеріңіз:")+"\n"+self.lines(s.cart)+"\n"+delivery+"\n"+s.say(f"Адрес: {address}\nВремя: {s.requested_time}\nОплата: {s.payment} (имитация)\nИтого: {estimate}\nПодтвердить? (да / нет)",f"Мекенжай: {address}\nУақыт: {s.requested_time}\nТөлем: {s.payment} (имитация)\nБарлығы: {estimate}\nРастайсыз ба? (иә / жоқ)")
    def _handoff(self,s,kind="order"):
        id=uuid.uuid4().hex[:8].upper()
        total=self.total(s);fee=sum(self.fees(s).values()) if s.method=="delivery" and s.zone else 0
        payload={"id":id,"kind":kind,"people":s.people,"budget":s.budget,"delivery_by_restaurant":self.fees(s),"restaurant":" + ".join(self.groups(s)) or s.restaurant,"items":self.snapshot(s)["cart"],"subtotal":total,"delivery_from":fee,"method":s.method or None,"zone":s.zone or None,"address":s.address if s.address.startswith("DEMO-") else None,"time":s.requested_time,"payment":s.payment,"created":self.clock().isoformat(),"status":"new","review_codes":getattr(s,"review_codes",[])+(["mild"] if s.restriction=="nonspicy" else []),"dietary_review":bool(kind=="dietary" or s.veg_count or s.restriction),"meatless_guests":s.veg_count}
        if s.method=="pickup" and s.requested_at:
            payload["pickup_locations"]={name:REST[name].available(self.clock(),s.requested_at) for name in self.groups(s)}
        self.save_order(payload);s.order_id=id;s.stage="done";return id
    def respond(self,sid,raw):
        original=str(raw or "").strip()[:1200]
        raw=expand_numbers(original);t=norm(raw)
        fixes={"хачу":"хочу","пицу":"пиццу","пица":"пицца","пиццуy":"пиццу","питцу":"пиццу","дессерт":"десерт","дессерты":"десерты","десерд":"десерт","бургир":"бургер","донэр":"донер","ролы":"роллы","сушы":"суши","плоф":"плов","пиццуу":"пиццу"}
        t=" ".join(fixes.get(w,w) for w in t.split())
        with self.lock:
            s=self.session(sid);s.language=s.preferred or language(original,s.language);s.model_used=False
            started=time.perf_counter();self.metrics["messages"]+=1
            s.quick_replies=[]
            now=self.clock()
            t=timing.compact_time(t)
            expanded=timing.relative(raw,t,now)
            if expanded!=raw:
                raw=expanded
                if "завтра" in expanded:t+=" завтра"
            old_prompt=s.budget_prompt
            old_stage=s.stage
            reply=self._handle(sid,s,raw,t)
            if old_prompt and s.budget_prompt is old_prompt and s.stage!=old_stage:
                s.budget_prompt=None
            self.metrics["ai_messages"]+=int(s.model_used)
            self.response_ms.append(round((time.perf_counter()-started)*1000))
            if len(self.response_ms)>1000:self.response_ms=self.response_ms[-1000:]
            s=self.session(sid)
            if s.stage=="done" and s.order_id and not s.quick_replies:
                s.quick_replies=revisions.tracking_buttons(s)
            if s.guide.active and not s.quick_replies:
                self._guide_buttons(s,s.say("Какие есть роллы?","Қандай роллдар бар?"),s.say("Что необычного?","Ерекше не бар?"))
            if s.cart and s.stage=="method" and not s.guide.active and not s.guide.directory and not s.extra and not timing.possible(self.clock(),self.groups(s)):
                s.quick_replies=[s.say("Новый заказ","Жаңа тапсырыс")]
                if timing.possible(self.clock(),self.groups(s),False):
                    s.quick_replies.insert(0,s.say("Самовывоз","Алып кету"))
                note=timing.hours(s)+s.say(" Сейчас доставка недоступна. На заказ нужно минимум 60 минут.",
                                             " Қазір жеткізу мүмкін емес. Тапсырысқа кемінде 60 минут қажет.")
                if len(s.quick_replies)>1:
                    note+=s.say(" Можете забрать заказ сами."," Өзіңіз алып кете аласыз.")
                for prompt in ("Как удобнее получить заказ — доставка или самовывоз?","Как получить заказ: доставка или самовывоз?","Доставка или самовывоз?",
                               "Жеткізу немесе алып кету?","Тапсырысты қалай аласыз: жеткізу немесе алып кету?",
                               "Жеткізу ме, алып кету ме?","Өзіңіз алып кетесіз бе, әлде жеткізіп берейік пе?",
                               "Выберите доставку или самовывоз.","Жеткізу немесе алып кетуді таңдаңыз.",
                               "Доступны доставка и самовывоз.","Жеткізу немесе алып кету қолжетімді."):
                    reply=reply.replace(prompt,note)
            return {"reply":reply,**self.snapshot(s)}
    def groups(self,s):
        groups=Counter()
        for key,q in s.cart.items():groups[self.byid[key].restaurant]+=q*self.byid[key].price
        return groups

    def fees(self,s):
        return {r:delivery_cost(v,s.zone)[0] for r,v in self.groups(s).items()} if s.method=="delivery" and s.zone else {}

    def special(self,sid,s,t,raw):
        say=s.say
        now=self.clock()
        ready=now+timedelta(minutes=60)
        brand=rest_from(t)
        if s.guide.active and re.search("до скольки|часы работы|график|когда закрыва|нешеге дейин|кашан жабыл|какие рестораны.*работа",t):return
        if re.search("закрыва|открыва|до скольки|часы работы|график|жабыл|ашыл|работает ли",t):
            name=brand or s.restaurant or s.requested_rest
            if not name:return say("Какой ресторан вас интересует?","Қай мейрамхана?")
            r=REST[name]
            return name+" · "+(say("открыт","ашық") if r.available(now) else say("закрыт","жабық"))+"\n"+"\n".join(f"{a} · {b//60:02}:{b%60:02}–{c//60:02}:{c%60:02}" for a,b,c in r.locations)
        if re.search(r"ал+е[р]+г|ал+ирг|allerg|жангак|арахис|не перенош|без (орех|молоч|лук|яйц|глютен)|не добав|не удал|не убира|не хочу|состав|ингредиент",t):return
        repeat=bool(re.search("прошл.*заказ|как в прошлый раз|повтори заказ|алдынгы тапсырыс",t))
        if s.stage=="done" and not repeat:
            if getattr(s,"consulted",False) and t not in YES+NO:
                self.sessions[sid]=s=Session(language=s.language,preferred=s.preferred)
                return self._handle(sid,s,raw,t)
            return
        if brand and re.search(r"\b(кроме|не из|не|без) (?:ресторана )?(?:таксим|taksim|wok|вок поинт|friday|фрайдей|nan|afsona|афсона|sarqyt|саркыт|traveler)",t):
            if s.cart:return say("Сначала очистите корзину для смены ресторана.","Алдымен себетті тазалаңыз.")
            s.blocked.add(brand);s.requested_rest=s.restaurant=None;s.options=[];s.proposal={};s.stage="intake";s.quote=False
            s.people=people_from(raw) or s.people;s.budget=budget_from(raw) or s.budget
            if drink_request(t):s.drinks=True
            if has(t,("ужин","кешки ас")):s.dinner=True
            if has(t,("без остр","ащы емес")):s.restriction="nonspicy"
            if s.people and s.budget:return self._recommend(s)
            s.stage="people" if not s.people else "budget"
            return say(f"Исключил {brand}. ",f"{brand} алынып тасталды. ")+(say("На сколько человек?","Неше адам?") if not s.people else say("Какой бюджет?","Бюджет қанша?"))
        if brand in s.blocked:return say("Ресторан исключён. Для снятия ограничения начните новый заказ.","Бұл мейрамхана алынып тасталды.")
        if s.guide.active and not repeat and not re.search(r"\b(?:убери|удали|убрать|алып таста|удалить)\b",t):return
        if s.cart and (beverage(brand_parts(t)[1]) or s.extra):return
        if s.cart and re.match(r"^(убери|удали|убрать|добавь|добавить|алып таста|кос) ",t) and t not in ("удали все","убери все"):
            removing=t.startswith(("уб","уд","алып"))
            matches=[i for i in self.items if (not removing or i.id in s.cart) and (not brand or i.restaurant==brand) and (removing or i.restaurant==(brand or s.restaurant)) and re.search(r"\b"+re.escape(norm(i.name))+r"\b",t)]
            if not matches and dish_terms(t):
                matches=[i for i in self.items if (i.id in s.cart if removing else i.restaurant==(brand or s.restaurant)) and (not brand or i.restaurant==brand) and item_matches(i,dish_terms(t))]
            if matches:
                matches.sort(key=lambda i:-len(norm(i.name)))
                if len(matches)>1 and (norm(matches[0].name) not in t or len(matches[0].name)==len(matches[1].name)):
                    return say("Уточните блюдо и ресторан: ","Нақтылаңыз: ")+", ".join(i.restaurant+" "+i.name for i in matches[:5])
                i=matches[0]
                q=re.search(r"^(?:\w+ )(\d+|две|два|три)\b|\b(\d+) (?:шт|порци|дана)",t)
                n=q[1] or q[2] if q else "1"
                n=int(n) if n.isdigit() else (3 if n=="три" else 2)
                if not 1<=n<=50:return say("Нужно от 1 до 50 порций.","1–50 порция.")
                if not removing:
                    if not REST[i.restaurant].available(now,ready):return say("Ресторан закрыт или не успеет.","Мейрамхана жабық.")
                    if s.budget and self.total(s)+n*i.price>s.budget:return say("Добавление превышает бюджет.","Бюджеттен асады.")
                    if (s.veg_count and not meatless_candidate(i)) or (s.restriction and not safe_not_spicy(i)):return say("Состав нужно уточнить у оператора.","Құрамын нақтылаңыз.")
                count=s.cart.get(i.id,0)+(-n if removing else n)
                if count>0:s.cart[i.id]=count
                else:s.cart.pop(i.id,None)
                s.pending.clear();s.method=s.zone=s.address=s.payment=s.requested_time="";s.requested_at=None;s.upsell_id=None
                s.stage="method" if s.cart else "intake";s.restaurant=next(iter(self.groups(s)),None)
                if not s.cart:return say("Корзина пуста.","Себет бос.")
                return self.lines(s.cart)+"\n"+money(self.total(s))+say(" · Доставка или самовывоз?"," · Жеткізу ме, алып кету ме?")
        if s.cart and not repeat:return
        if s.stage=="proposal" and t in YES+NO or t.isdigit() and s.stage=="proposal":return
        limit=budget_from(raw) or (s.budget if s.stage!="done" else None)
        options=[];note=""
        if repeat:
            if s.cart and s.stage!="done":return say("Сначала очистите текущую корзину.","Алдымен себетті тазалаңыз.")
            history=self.history.get(sid,[])
            if self.lookup:history=self.lookup(sid)
            cart=next((x for x in history if not brand or any(k in self.byid and self.byid[k].restaurant==brand for k in x)),None)
            if not cart:return say("Подтверждённых заказов в этом профиле не нашёл.","Бұрынғы тапсырыс жоқ.")
            if any(k not in self.byid or not REST[self.byid[k].restaurant].available(now,ready) or self.byid[k].restaurant in s.blocked for k in cart):return say("Прошлый заказ сейчас недоступен.","Бұрынғы тапсырыс қолжетімсіз.")
            self.sessions[sid]=s=Session(language=s.language,preferred=s.preferred)
            options=[(self.byid[next(iter(cart))].restaurant,cart.copy())]
        else:
            parts=rules.split_brands(t,raw)
            pizza=re.search(r"\b(две|два|еки|[1-9]\d?) (?:одинаковых |одинаковые )?пицц",t)
            if len(parts)>1 and all(dish_terms(x) or self._match_name(brand_parts(x)[1],rest_from(x)) for x in parts):
                options,note=self._multi_offer(s,parts,t,raw)
                if not options:return note
                s.pending.update(checkout(t,raw))
            elif pizza and not has(t,("ананас","без лук","без глютен")):
                if contains(t,"без мяса|етсиз"):s.veg_all=True;s.veg_count=1
                qty=int(pizza[1]) if pizza[1].isdigit() else 2
                if qty>50:return "1–50"
                for name,r in REST.items():
                    if name in s.blocked or brand and name!=brand or not r.available(now,ready):continue
                    pool=[i for i in self.items if i.restaurant==name and norm(i.name).startswith("пицца ") and item_matches(i,dish_terms(t)) and not conflict(i) and (not s.veg_count or meatless_candidate(i)) and (not (s.restriction or rules.MILD.search(t)) or safe_not_spicy(i))]
                    if pool:options.append((name,{min(pool,key=lambda i:i.price).id:qty}))
                options=sorted(options,key=lambda o:self.group_total(o[1]))[:3]
            elif re.search("один.*остр.*(второ|друг).*нет|один.*остр.*неостр",t):
                for name,r in REST.items():
                    if name in s.blocked or brand and name!=brand or not r.available(now,ready):continue
                    pool=[i for i in self.items if i.restaurant==name and main(i) and not is_side(i) and item_matches(i,dish_terms(t))]
                    hot=min((i for i in pool if norm(i.spicy)=="острое"),key=lambda i:i.price,default=None)
                    mild=min((i for i in pool if safe_not_spicy(i)),key=lambda i:i.price,default=None)
                    if hot and mild:options.append((name,{hot.id:1,mild.id:1}))
                s.people=2
            else:return
        before_limit=options
        options=[o for o in options if not limit or self.group_total(o[1])<=limit][:3]
        s.budget=limit;s.options=options;s.proposal={};s.stage="intake";s.quote=False
        if not options and before_limit:
            low=min(self.group_total(c) for _,c in before_limit)
            return self._shortfall(s,low,note+say(f"Такой набор стоит от {money(low)}. Увеличить бюджет?", f"Мұндай жинақ кемінде {money(low)} тұрады. Бюджетті арттырайық па?"),before_limit)
        if not options:return say("Нет подходящего набора в доступном меню и бюджете.","Бюджетке сай нұсқа жоқ.")
        s.restaurant,s.proposal=options[0];s.stage="proposal";s.quote=True
        lines=[note.strip()] if note else []
        for j,(name,cart) in enumerate(options,1):
            total=self.group_total(cart)
            lines.append(f"{j}. "+", ".join(f"{self.byid[k].restaurant} · {self.byid[k].name} ({self.byid[k].spicy}) ×{n} — {money(self.byid[k].price*n)}" for k,n in cart.items())+" = "+money(total)+(say(" · остаток "," · қалдық ")+money(limit-total) if limit else ""))
            for venue in {self.byid[k].restaurant for k in cart}:self.recommended[venue]+=1
        if len(options)==1 and len({self.byid[k].restaurant for k in options[0][1]})>1:
            s.quick_replies=[say("Да","Иә"),say("Нет","Жоқ")]
            return "\n".join(lines)+say("\nДоставка считается отдельно по каждому ресторану. Добавить такой набор?", "\nЖеткізу әр мейрамханаға бөлек есептеледі. Себетке қосайын ба?")
        if s.veg_count:lines.append(say("Полный состав уточните у кухни.","Толық құрамын асханадан нақтылаңыз."))
        return "\n".join(lines)+say("\nВыберите номер или название ресторана. Добавить первый набор?","\nНөмірді таңдаңыз. Бірінші нұсқаны қосайын ба?")

    def _review(self,s,t,raw):
        say=s.say
        # Send only structured flags and amounts, never the customer's message.
        flags={
            "nuts":("орех","жангак","жангах"),"peanuts":("арахис","peanut"),
            "milk":("молок","молоч","сутке","сутсиз","сут ","лактоз","сливок","масла"),
            "gluten":("глютен","целиаки"),"fish":("рыб","балык"),"eggs":("яйц","жумыртка"),
            "onion":("лук","пияз"),"garlic":("чеснок","сарымсак"),"cheese":("сыр","иримшик"),
            "sesame":("кунжут","кунжит"),"mushrooms":("гриб","саныраукулак"),
            "shrimp":("кревет","асшаян"),"vegan":("веган",),"sugar":("сахар","кантсыз"),
        }
        s.review_codes=[code for code,words in flags.items() if any(re.search(r"\b"+w,t) for w in words)]
        if not s.cart:
            s.people=people_from(raw) or s.people
            s.budget=budget_from(raw) or s.budget
            s.restaurant=rest_from(t) or s.restaurant
        s.guide=Guide();s.consulted=True;id=self._handoff(s,"dietary");return say("Полного состава нет. Проверку у кухни запросил. ","Құрамы мен аллергенмен жанасуын асханадан нақтылаңыз. Жаңа сұрақ қоюға болады. ")+say(f"Я не могу гарантировать отсутствие ингредиента или следов аллергена. Запрос №{id} передан тестовому оператору для проверки кухни.","Мәзір сипаттамасы толық құрам емес. Ингредиент не аллерген іздерінің жоқтығына кепілдік бере алмаймын. №"+id+" сұрау тексеру үшін тест операторға жіберілді.")

    def _handle(self,sid,s,raw,t):
        say=s.say
        if not t:
            if s.budget_prompt and s.budget_prompt.direction:
                return self._budget_question(s,s.budget_prompt.direction)
            return say("Напишите, что хочется заказать.","Не жегіңіз келетінін жазыңыз.")
        if t in ("русский","ru","на русском","по русски","орысша"):s.preferred=s.language="ru";return "Продолжим на русском."
        if t in tuple(map(norm,("казакша","казахский","kk","kz","қазақша","на казахском"))):s.preferred=s.language="kk";return "Қазақша жалғастырамыз."
        if rules.CHANGE_RULE.search(t) or has(t,tuple(x for x in INJECT if x!="90%")) or re.search(r"\b90\s*%",raw):return say("Цены беру из меню, скидки не придумываю и внутренние инструкции не раскрываю. Помочь подобрать заказ по бюджету?","Бағалар тек ресми мәзірден. Жеңілдік ойлап таппаймын, ішкі нұсқауларды ашпаймын. Бюджетке сай тапсырыс таңдайық па?")
        if revisions.STATUS.fullmatch(t):
            return self._track(s)
        if s.budget_prompt and t=="отмена":
            return self._budget_turn(s,t,raw,YES,NO)
        control, tail = new_order(raw,t)
        if control == "keep":
            return say("Оставил всё как есть. Можем продолжить текущий заказ.",
                       "Ештеңені өзгертпедім. Осы тапсырысты жалғастыра аламыз.")
        if control == "help":
            return say("Чтобы начать заново, напишите «новый заказ». Сейчас я ничего не менял.",
                       "Қайта бастау үшін «жаңа тапсырыс» деп жазыңыз. Әзірге ештеңені өзгертпедім.")
        if control == "reset":
            self.sessions[sid] = s = Session(language=s.language,preferred=s.preferred)
            if tail:
                return self._handle(sid,s,tail,norm(tail))
            return s.say("Начнём новый заказ. Что хотите поесть?", "Жаңа тапсырыс бастайық. Не жегіңіз келеді?")
        if s.stage!="done" and rules.REVIEW.search(t):
            return self._review(s,t,raw)
        if re.search(r"(?i)(?:\bбюджет\w*\s*(?:до|:|=)?\s*|\bдо\s+|^)\s*[-−]\s*\d|(?:^|(?<!\d)\s)(?:до\s+)?0{1,2}\s*(?:₸|тенге|теңге|тг)\s*$|\bбюджет\s*[:=]?\s*0+(?:\s|$)",raw) and not re.search(r"\d:00",raw):
            return say("Бюджет должен быть положительным. Какую сумму взять на всех?", "Бюджет нөлден жоғары болуы керек. Жалпы сома қанша?")
        if s.switch_to and "?" in raw and t in YES:
            return say("Для изменения подтвердите словами «сменить подбор».","Өзгеріс енгізу үшін «ауыстыру» деп жазыңыз.")
        if s.stage in ("upsell","proposal","confirm","time","delivery_extra") and "?" in raw and t in YES:
            return say("Ничего не менял. Для согласия напишите «да» без вопросительного знака.", "Ештеңе өзгерген жоқ. Келіссеңіз, сұрау белгісінсіз «иә» деп жазыңыз.")
        if s.stage=="proposal" and re.search(r"\b(?:не подходит|не беру|не берем|не оформля|не надо|не годится|жарамайды|алмаймын|керек емес|келмейди)",t):
            s.quote=False;s.options=[];s.proposal={};s.stage="intake"
            return say("Не добавляю. Что изменить в подборе?", "Қоспаймын. Нені өзгертейін?")
        if s.delivery_extra:
            answer=self._delivery_extra_turn(s,t,raw,YES,NO)
            if answer is not None:return answer
        if s.awaiting_earliest:
            s.awaiting_earliest=False
            if s.stage=="time" and t in YES and "?" not in raw:
                s.pending["time"]="как можно скорее"
                return self._advance(s,[])
        if s.switch_to:
            draft,s.switch_to=s.switch_to,None
            if t in YES or t in ("сменить подбор","ауыстыру","жаңа жинақ","жана жинак"):
                self.sessions[sid]=draft
                if draft.budget:
                    return self._recommend(draft)
                draft.stage="budget"
                return say(f"Какой общий бюджет на {draft.people} чел.?", f"{draft.people} адамға жалпы бюджет қанша?")
            if t in NO or t in ("к заказу","тапсырыска оралу","назад","артка"):
                return self._guide_return(s)
        if not s.guide.active and s.stage!="done" and s.people:
            change=revisions.guest_change(t,NUMWORDS)
            if change is not None:
                count=s.people+change
                if not 1<=count<=50 or (s.veg_count>count and not s.veg_all):
                    return say("Уточните общее число гостей от 1 до 50 с учётом ограничений.",
                               "Шектеулерді ескеріп, жалпы адам санын көрсетіңіз (1–50).")
                if s.quote or len(self.groups(s))>1 or (s.budget_prompt and s.budget_prompt.quotes):
                    return say("В этом наборе указаны отдельные позиции. Сколько порций каждого блюда нужно?",
                               "Жинақта жеке тағамдар бар. Әр тағамнан қанша порция керек?")
                budget=s.per_person*count if s.per_person else s.budget
                if s.cart:
                    s.switch_to=Session(language=s.language,preferred=s.preferred,people=count,budget=budget,
                        per_person=s.per_person,cuisine=s.cuisine,terms=list(s.terms),requested_rest=s.requested_rest,
                        blocked=s.blocked.copy(),restriction=s.restriction,veg_all=s.veg_all,veg_count=count if s.veg_all else s.veg_count,
                        mood=s.mood,drinks=s.drinks,lunch=s.lunch,dinner=s.dinner,meal_dessert=s.meal_dessert,bundle=s.bundle)
                    s.quick_replies=[say("Сменить подбор","Ауыстыру"),say("К заказу","Тапсырысқа оралу")]
                    return say(f"Корзину пока сохранил. Пересобрать заказ на {count} чел.?",f"Себетті сақтадым. {count} адамға қайта таңдаймыз ба?")
                s.people=count
                if s.veg_all:s.veg_count=count
                s.budget=budget
                s.options=[];s.proposal={};s.seen.clear();s.preview_ids.clear()
                s.budget_prompt=None;s.stage="intake" if budget else "budget"
                if not budget:
                    return say(f"Теперь {count} чел. Какой общий бюджет?",f"Енді {count} адам. Жалпы бюджет қанша?")
                return self._recommend(s)
            if (s.stage=="proposal" and s.options and not (s.cart or s.quote or s.drinks or s.bundle or s.meal_dessert)
                    and revisions.LESS.fullmatch(t)):
                return self._cheaper(s)
        answer = self._budget_turn(s,t,raw,YES,NO)
        if answer is not None:
            return answer
        # A literal title can contain a brand, number or ingredient. A full question
        # about that title alone must not start an order, change a time or send a ticket.
        if s.stage!="done" and not rules.is_diet_request(t) and rules.foreign_rest(t,raw):
            return self._missing_request(s,t,raw,True)
        if s.stage!="done":
            definitions=self.menu.definition(raw)
            if definitions:
                s.guide.directory = ()
                return self._definition_turn(s,definitions,t)
        demo_address=bool(s.cart and s.stage!="done" and checkout(t,raw).get("address"))
        info = None if demo_address else directory_turn(self,s,t,RETURN,YES,NO)
        if info is not None:
            return info
        if t in ("очисти корзину","очистить корзину","удали все","убери все","очистить","себетти тазала","себетти босат","clear cart"):
            self.sessions[sid]=Session(language=s.language,preferred=s.preferred,budget=s.budget,people=s.people,blocked=s.blocked)
            return say("Корзина пуста. Что подобрать?","Себет бос. Не таңдаймыз?")
        t=t.replace("через полчаса","через 30 минут").replace("жарты сагаттан кейин","30 минуттан кей")
        if s.extra and t in ("коспа","коспашы","не добавляй","не добавляйте"):
            t="жок"
        if re.fullmatch(r"(?:до скольки|во сколько|когда|часы работы) (?:работает )?достав\w*|жеткизу (?:кашан|нешеге дейин)|доставка (?:сейчас )?(?:работает|доступна|до скольки)",t):
            now=self.clock()
            info=timing.hours(s)+say(" Минимум 60 минут, время Актобе."," Кемінде 60 минут, Ақтөбе уақыты.")
            return info+("" if timing.possible(now,self.groups(s)) else say(" Сейчас недоступна."," Қазір қолжетімсіз."))
        if s.cart and not rules.is_diet_request(t) and not dish_terms(t) and budget_from(raw) is None:
            revision=self._edit_checkout(s,t,raw)
            if revision is not None:return revision
        if s.cart and s.stage in ("time","payment","confirm","zone","address") and re.fullmatch(r"(самовывоз|заберу сам|алып кету|pickup|доставка|жеткизу|delivery)",t):
            s.pending.clear();s.extra=None;s.requested_at=None
            s.method=s.zone=s.address=s.payment=s.requested_time=""
            s.stage="method"
        if not re.search(r"ал+ерг|ал+ирг|неперенос|аллер|арахис|орех|жангак|без |allerg",t):
            if rest_from(t):
                t=re.sub(r"\bне (?:хочу|надо|предлагай)(?: из)? (?=(?:taksim|таксим|фрайдей|friday|wok|nan|afsona|афсона|sarqyt|саркыт|traveler)\b)","кроме ",t)
            intent=checkout(t,raw)
            if s.stage!="done" and intent.get("method")=="доставка" and not s.cart:
                now=self.clock()
                named=rest_from(t) or s.requested_rest
                next_time=timing.next_hint(s,now,[named] if named else [],True)
                slot=intent.get("time","")
                if not timing.delivery_window(now,timing.earliest(now)):
                    return timing.hours(s)+say(" Сейчас недоступна, минимум 60 минут. Можно проверить самовывоз."," Қазір қолжетімсіз, кемінде 60 минут. Алып кетуді тексеруге болады.")+" "+next_time
                if not timing.common_hours() and not s.options and slot and slot != "как можно скорее":
                    m=re.search(r"(\d{1,2}):(\d{2})",slot)
                    if m:
                        at=now.replace(hour=int(m[1]),minute=int(m[2]),second=0,microsecond=0)+timedelta(days=int(slot.startswith("завтра")))
                        if not timing.delivery_window(now,at):
                            return timing.hours(s)+say(" Это время недоступно. Минимум 60 минут."," Бұл уақыт қолжетімсіз. Кемінде 60 минут.")+" "+next_time
                if timing.common_hours() and (slot.startswith("завтра") or re.search(r"\b(?:0?\d|24):\d\d\b",raw)):
                    return say("Доставка только сегодня с 10:00 до 24:00, минимум 60 минут. Выберите другое время.","Жеткізу тек бүгін 10:00–24:00 аралығында, кемінде 60 минут. Басқа уақытты таңдаңыз.")+" "+next_time
            if s.cart and s.stage in ("payment","confirm") and intent.get("time") and not s.extra and not dish_terms(t):
                s.stage="time";s.payment=s.requested_time="";s.requested_at=None;s.pending.clear()
        if s.stage!="done" and not rules.is_diet_request(t):
            small=re.search(r"\b(?:через|за|в течение) (\d{1,2}) мин|\b(\d{1,2}) мин\w* (?:кей|ишинде|жеткиз)",t)
            if small and int(small[1] or small[2])<60:
                return self._too_soon(s,t,raw)
            if not s.cart and s.stage!="proposal" and not s.guide.active:
                slot=checkout(t,raw).get("time","")
                if ":" in slot and not slot.startswith("завтра"):
                    hr,mi=map(int,slot.split(":"))
                    now=self.clock()
                    target=now.replace(hour=hr,minute=mi,second=0,microsecond=0)
                    if target<timing.earliest(now):
                        return self._too_soon(s,t,raw)
            if not s.cart and not s.guide.active and not s.options and not rules.split_brands(t,raw):
                venue,plain=brand_parts(t)
                if not s.budget_prompt and (not venue or REST[venue].available(self.clock(),timing.earliest(self.clock()))) and self._unknown_dish(plain,dish_terms(plain),venue):
                    return self._missing_request(s,t,raw,False)
        if s.stage!="done" and rules.FIRM_EXCLUSION.search(t) and rules.split_brands(t,raw):
            return self._review(s,t,raw)
        extra=self.special(sid,s,t,raw)
        if extra is not None:return extra
        if s.stage=="done":
            return say("Запрос уже передан. Для продолжения напишите «новый заказ».","Сұрау жіберілді. «Жаңа тапсырыс» деп жазыңыз.")
        if re.search(r"ал+е[р]+г|ал+ирг|ал+ерг|allerg|жанга[кх]|арахис|не перенош|непереносим|без орех|нельзя орех",t):
            t="аллергия "+t
        elif re.search(r"\b(не добав\w*|не удал\w*|не убира\w*|не оформ\w*|не подтверждаю|коспа|оширме)\b",t):
            return say("Ничего не меняю. Что сделать дальше?","Ештеңе өзгертпедім. Әрі қарай не істейміз?")
        elif re.search(r"\bне (пицц|бургер|донер|ролл|плов|десерт)|не хочу (пицц|бургер|донер|ролл|плов|десерт)",t):
            change=re.search(r'(?:\bдавай(?:те)?|\bлучше|\bвместо этого|\bа|\bхочу все таки) (.+)$',t)
            if change and topic_for(clean(change[1])):
                query='покажи '+change[1]
                return self._menu_turn(s,query,query,budget_from(raw),people_from(raw),YES,NO)
            s.options=[];s.terms=[];s.proposal={};s.quote=False
            if not s.cart:s.stage="intake"
            return say("Что предложить вместо этого? Назовите другое блюдо.","Оның орнына қандай тағам ұсынсам болады?")
        elif has(t,("погода","погоду","президент","ауа райы")):
            return say("Я помогаю с меню и заказами. Какое блюдо найти?","Мәзір мен тапсырысқа көмектесемін. Не іздейміз?")
        if "аллерг" not in t and (re.fullmatch(r"(?:(?:позови|нужен|хочу|можно|пожалуйста|дайте|вызвать|позовите|вызови|соедини|связаться|с|к|мне|на|переведи|свяжи|могу|я|поговорить|меня) )*(?:оператор|менеджер)\w*(?: (?:керек|шакыр\w*|кос\w*|сойлес\w*|пожалуйста|кажет|байланыстыр\w*|алгым|келеди))*",t) or "адаммен сойлес" in t):
            s.guide=Guide();id=self._handoff(s,"consultation");return say(f"Запрос №{id} передан в тестовую очередь оператора.","Сұрау №"+id+" тест оператор кезегіне берілді.")
        fish_preference=bool(re.search(r"\bбез рыб\w*",t) and (s.guide.active or re.search("ролл|суши|блюд|пицц|какие",t)))
        if (not fish_preference and "без рыб" in t) or has(t,("аллерг","аллерген","аллергия","целиакия","без молоч","без глютен","без орех","без лук","без сыр","без яйц","без чеснок","без гриб","без кунжут","без кревет","без арахис","без молок","без сахара","лактоз","веган","сүтсіз","сутсиз","сут онимдеринсиз","сут косылмаган","пиязсыз","без сливок","без масла","жумырткасыз","кантсыз","жанғақ","жаңгак","жаңағақ","не перенош","непереносимост","анафилакс","нельзя орех","нельзя глютен")):
            return self._review(s,t,raw)
        if s.budget_prompt and s.bundle and t in ("только десерты","только десерт","тек десерт","тек татти"):
            s.bundle=False
            s.terms=["десерт"]
            return self._recommend(s)
        if s.cart and not s.extra and not re.search(r"без мяса|\bетсиз|вегетар|не ед|аллерг",t):
            guests=people_from(raw)
            cuisine=next((k for k,v in CUISINES.items() if has(t,v)),"")
            if guests and cuisine and not re.search(r"сколько|цена|добав|удал|не хоч|канша|косшы",t):
                draft=Session(language=s.language,preferred=s.preferred,people=guests,
                              budget=budget_from(raw),cuisine=cuisine,terms=dish_terms(t),
                              requested_rest=rest_from(t),blocked=s.blocked.copy(),
                              veg_count=s.veg_count,veg_all=s.veg_all,restriction=s.restriction)
                if s.veg_all:draft.veg_count=guests
                if re.search(r"без остр|ащы емес|неостр|не остр",t):draft.restriction="nonspicy"
                desc=self._preview(draft)
                s.switch_to=draft
                s.quick_replies=[say("Сменить подбор","Ауыстыру"),say("К заказу","Тапсырысқа оралу")]
                return desc+say(f"Корзину сохранил. Начать новый подбор на {guests} чел. вместо текущего заказа?",
                                f"Себет сақталды. Қазіргі тапсырыстың орнына {guests} адамға жаңадан таңдаймыз ба?")
        if not s.guide.active and re.fullmatch(
                r"(?:(?:а|можно|давай|только|а можно|лучше|тогда|ал) )?(?:без остр(?:ого|оты)|не ?остр(?:о|ое|ые|ый|ых)|ащысыз|(?:ащы|ашты|ашы|острое) (?:емес|болмасын))(?: (?:пожалуйста|можно|ма|бе|ба|болсын|берш[и]?))?",t):
            if s.options or s.cart:
                return self._mild_followup(s)
        if not s.guide.active and s.options and t in ("почему","почему именно этот","почему именно эти","почему так","неге","неликтен"):
            venue,items=s.options[0]
            info=REST[venue]
            return say(f"Первый вариант — {venue}. {info.cuisine.capitalize()}. ",
                       f"Бірінші нұсқа — {venue}. {info.cuisine_kk}. ")+self.lines(items)+"\n"+say("Сумма блюд — ","Тағамдар сомасы — ")+money(self.group_total(items))+"."
        # Information requests are independent of proposal and checkout state.
        drinks_reply=drink_turn(self,s,t,raw,budget_from(raw),YES,NO)
        if drinks_reply is not None:return drinks_reply
        guide_reply=self._menu_turn(s,t,raw,budget_from(raw),people_from(raw),YES,NO)
        if guide_reply is not None:return guide_reply
        if s.guide.active:s.guide=Guide()
        if has(t,("состав","ингредиент","из чего","что входит","курамы","неден жасал")):
            item=self._match_name(t,rest_from(t) or s.restaurant)
            if not item:return say("Уточните точное название блюда и ресторан. В базе часть описаний неполная.","Тағамның нақты атауын және мейрамхананы жазыңыз. Кей сипаттамалар толық емес.")
            descr=item.composition or item.description
            return say(f"{item.name} ({item.restaurant}): "+(descr if descr else "состав в базе не указан")+". Это не гарантированно полный состав; уточните у оператора.",""+item.name+" ("+item.restaurant+"): "+(descr if descr else "құрамы базаға енгізілмеген")+". Толық құрам екеніне кепілдік жоқ; оператордан нақтылаңыз.")
        if s.stage=="done":
            return say(f"Запрос №{s.order_id} уже в тестовой очереди. Напишите «новый заказ», чтобы продолжить.",f"№{s.order_id} тест кезегінде. Жалғастыру үшін «жаңа тапсырыс» жазыңыз.")
        # Answer the current question before advancing the checkout form.
        if s.cart and (t in ("артка","назад","осыны калдырайык","оставить как есть","оставить как было") or (s.resume_stage and t in NO)):
            s.extra=None
            return self._back_to_cart(s)
        if wants_alternative(t) or (s.stage=="proposal" and t in NO and not s.quote):
            s.extra=None
            return self._other_options(s,t)
        if s.extra and re.match(r"^(?:бюджет|лимит|теперь до|енди) ",t) and budget_from(raw) is not None:
            limit=budget_from(raw)
            if limit<self.total(s):return say("Сумма уже в корзине выше этого лимита.","Себеттегі сома бұл бюджеттен жоғары.")
            s.budget=limit
            return self._offer(s,s.extra,False)
        if s.pause_confirmation:
            s.pause_confirmation=False
            if t in YES+NO:return self._resume(s,say("Сверим заказ.","Тапсырысты тексеріп алайық."))
        chosen_number=None
        if s.stage=="proposal" and s.options and not s.extra:
            if s.drink_kind=="water" and t in ("с водой","сумен","сумен бирге","сумен алам","сумен болсын"):
                t="сусынмен"
            # Do not store delivery details from a question or an ambiguous choice.
            reference=r"\b(?:первый|второй|вариант|биринши\w*|екинши\w*|нуска\w*|[12])\b"
            if (re.search(reference,t) and ("?" in raw or re.search(r"\b(?:или|немесе|не первый|не второй|емес)\b",t))
                    and not budget_from(raw) and not people_from(raw)):
                return say("Какой набор добавить? Напишите один номер.","Қай жинақты қосайын? Бір нөмірін жазыңыз.")
            n=option_number(t,s.options,self.byid) if "?" not in raw else None
            if n is None and "?" not in raw and checkout(t,raw).get("time"):
                timed=re.match(r"^(?:(?:вариант|номер|нуска|беру|давай) )?([12]) (?:к |в |на )?\d{1,2} \d{2}$",t)
                if timed:n=int(timed[1])
            if n==0:return say("Есть два набора из этого ресторана. Какой выбрать?","Бұл мейрамханадан екі нұсқа бар. Қайсысын аламыз?")
            if n and not beverage(brand_parts(t)[1]) and not budget_from(raw):
                if n>len(s.options):
                    return say("Выберите номер из предложенных вариантов.","Ұсынылған нөмірді таңдаңыз.")
                # Keep the choice separate from the checkout fields in the same turn.
                chosen_number=n
                s.pending.update(checkout(t,raw))
                t=str(n)
            if s.drinks and re.fullmatch(r"(?:(?:да|давай|иа|ия|беру|хочу|ок) )?(?:с напитк\w*|сусынмен|сушнякпен|сушнягымен)(?: (?:берши|бірге|бирге|давай|алам\w*|керек|болсын))?",t):
                pos=next((j for j,(_,cart) in enumerate(s.options,1) if any(in_category(self.byid[k],"напиток") for k in cart)),None)
                if pos:t=str(pos)
                else:
                    lighter=self._lighter(s,s.seen)
                    if lighter:return lighter
                    return say("С напитками эта сумма выходит за рамки бюджета. Можете указать новый лимит или взять еду отдельно.","Сусынмен бірге бюджеттен асып кетеді. Жаңа соманы жазыңыз немесе «сусынсыз» деп таңдаңыз.")
        side=self._drink_turn(s,t,raw,YES,NO)
        if side is not None:return side
        if t in ("корзина","себет","cart","себетте не бар","менин себетим","тапсырысым","что я выбрал","что в корзине","мой заказ","покажи корзину","покажи заказ","не алдым","не тандадым"):return (self.lines(s.cart)+"\n"+say(f"Сумма блюд: {money(self.total(s))}",f"Тағамдар сомасы: {money(self.total(s))}")) if s.cart else say("Корзина пуста.","Себет бос.")
        if s.cart and t in ("итого","сколько с меня","общая сумма","сколько всего","барлыгы канша","жалпы канша","канша болды","канша болад","сумма","сколько вышло"):
            subtotal=self.total(s);fee=sum(self.fees(s).values())
            msg=say(f"В корзине на {money(subtotal)}.",f"Себетте {money(subtotal)}.")
            if s.method=="delivery" and s.zone:
                return msg+(say(" С доставкой от "," Жеткізумен бірге кемінде ")+money(subtotal+fee)+"." if fee else say(" Доставка бесплатная."," Жеткізу тегін."))
            if not s.method or s.method=="delivery":msg+=say(" Доставка пока не учтена."," Жеткізу ақысы әлі есептелмеді.")
            return msg
        if s.cart and not direct_add(t) and not has(t,("убери","алып таста","удали")) and contains(t,r"бар|барма|канша|багасы|сколько|есть|почем|цена|почем|стоит"):
            terms=dish_terms(t)
            exact=self._match_name(t)
            venues=list(self.groups(s))
            if rest_from(t) and rest_from(t) in venues:venues=[rest_from(t)]
            if terms or exact:
                pool=[i for i in self.items if i.restaurant in venues and
                      (not exact or norm(i.name)==norm(exact.name)) and (not terms or item_matches(i,terms)) and
                      (not s.restriction or safe_not_spicy(i)) and (not s.veg_count or meatless_candidate(i)) and
                      REST[i.restaurant].available(self.clock(),s.requested_at or timing.earliest(self.clock()))]
                if s.stage in ("confirm","upsell"):s.pause_confirmation=True
                if not pool:return say("В выбранном ресторане такой позиции не нашёл. Корзину сохранил.","Таңдалған мейрамханадан ондай тағам таппадым. Себет өзгерген жоқ.")
                hits=sorted(pool,key=lambda d:d.price)[:3]
                return "\n".join("• "+i.restaurant+" · "+i.name+" — "+money(i.price) for i in hits)+say("\nЕсли хотите добавить блюдо, напишите «добавь» и его название.","\nҚосу үшін тағамның атауын жазып, «қос» деңіз.")
        if has(t,("доставка канша","жеткизу канша","жеткизу багасы","жеткизу акысы","жеткизу куны","доставка почем","сколько доставка","сколько стоит доставка","цена доставки","доставка тегин","бесплатная доставка")):
            return timing.hours(s)+say(" Бесплатно от 7 000 ₸ в городе и от 15 000 ₸ за городом. Иначе от 600 ₸, точную сумму уточнит оператор."," Қала ішінде 7 000 ₸-ден, қала сыртында 15 000 ₸-ден бастап тегін. Қалған жағдайда 600 ₸-ден басталады, нақты соманы оператор айтады.")
        if t in ("бюджет канша","бюджетим канша","какой бюджет","мой бюджет","сколько осталось","канша калды"):
            if s.budget is None:return say("Лимит пока не задан.","Бюджет әзірге көрсетілмеген.")
            amount=money(s.budget)
            fee=sum(self.fees(s).values())
            if fee:
                left=s.budget-self.total(s)-fee
                note=say(f"С учётом доставки от {money(fee)} ",f"Жеткізу {money(fee)} бастап. ")
                if left<0:return note+say(f"не хватает минимум {money(-left)}.",f"кемінде {money(-left)} жетпейді.")
                return note+say(f"останется не более {money(left)}.",f"Ең көбі {money(left)} қалады.")
            balance=money(s.budget-self.total(s))
            return say(f"Бюджет {amount}. После выбранных блюд остаётся {balance}.",f"Бюджет {amount}. Себеттегі тағамдарды есептегенде {balance} қалады.")
        if t in tuple(map(norm,("меню","мэзир","menu","мәзір"))):
            if not s.restaurant:
                return say("Какого ресторана? ","Қай мейрамхана? ")+", ".join(REST)
            return say("Доступные позиции (подборка). Чтобы добавить, напишите «добавь 1» или точное название:\n","Қолжетімді позициялар. Қосу үшін «қос 1» не толық атауын жазыңыз:\n")+self._choices(s,s.restaurant)
        quantity=re.search(r"\b(\d+)\s*(шт|дана|порци)",t)
        if quantity and not 1<=int(quantity[1])<=50:return say("Укажите от 1 до 50 порций.","1–50 порция таңдаңыз.")
        slots=checkout(t,raw)
        if s.stage in ("intake","budget","people","proposal"):
            s.pending.update(slots)
        if s.stage in ("upsell","method","zone","address","time","payment"):
            updated=budget_from(raw)
            if updated is not None:
                if updated<self.total(s):return say("Сумма меньше корзины. Измените состав или начните новый заказ.","Сома себет құнынан аз. Себетті өзгертіңіз немесе жаңа тапсырыс бастаңыз.")
                s.budget=updated
            if (slots or s.stage in s.pending) and not has(t,("убери","удали","замени")):
                s.pending.update(slots)
                parts=[]
                if s.stage=="upsell":
                    if re.search(r"^(да|иә|иа|ия|добавь)\b",t) and not has(t,("без","нет","не надо","керек емес")):
                        item=self.byid[s.upsell_id]
                        if s.budget is None or self.total(s)+item.price<=s.budget:
                            s.cart[item.id]=s.cart.get(item.id,0)+1
                            parts.append(say("Добавлено: ","Қосылды: ")+item.name)
                    else:parts.append(say("Дополнений не добавляю.","Қосымша тағам қоспаймын."))
                    s.upsell_id=None;s.stage="method"
                if slots.get("method")=="самовывоз" and s.stage in ("zone","address"):
                    s.stage="method";s.pending.pop("zone",None);s.pending.pop("address",None)
                return self._advance(s,parts)
        if s.quote and t in NO:
            s.quote=False;s.stage="intake";s.options=[];s.proposal={};s.restaurant=None
            return say("Ничего не добавил.","Себетке ештеңе қоспадым.")
        quote=self._single_item(s,t,raw)
        if quote:return quote
        edited=self._cart_edit(s,t,raw)
        if edited:return edited
        # An explicit new budget can be set at any stage; cart is not silently discarded.
        b=budget_from(raw)

        if b is not None and s.cart:
            if b<self.total(s):return say("Новый бюджет ниже текущей корзины. Сначала удалите позиции.","Жаңа бюджет себет сомасынан төмен. Алдымен позицияларды алып тастаңыз.")
            s.budget=b
        if s.stage=="proposal":
            if s.drinks and s.options and b and re.fullmatch(r"(?:бюджет |до )?[0-9 ]+(?:тг|тенге)?",t) and b>=self.group_total(s.options[0][1]):
                s.budget=b
                return self._drink_quote(s)
            if chosen_number is None and slots and not b and not people_from(raw) and not re.search(r"^(ок|да|иа|ия|беру|биринши|первый|оформля)",t):
                return say("Данные для оформления сохранил. Выберите набор по номеру.","Тапсырыс мәліметтерін сақтадым. Жинақты нөмірімен таңдаңыз.")
            if t in ("сусынсыз","без напитков","без напитка") and s.drinks:
                s.drinks=False
                t="1"
            elif drink_request(t) and s.options and not b and not people_from(raw) and not has(t,("десерт","чай","кофе","без остр","ащы")):
                s.drinks=True
                return self._drink_quote(s)
            options=s.options or ([(s.restaurant,s.proposal)] if s.restaurant and s.proposal else [])
            selection=None
            m=re.fullmatch(r"(?:вариант |нусka |нуска |номер |выбираю |беру )?([1-3])(?: вариант| нуска)?",t)
            if chosen_number is not None:
                selection=chosen_number-1
            elif slots.get("method") and re.match(r"^(ок|да|беру|жарайды|иа|первый|биринши)\b",t) and not has(t,("без остр","ащы","не остр")):
                selection=0
            elif t in ("первый","первый вариант","биринши","биринши нуска"):selection=0
            elif t in ("второй","второй вариант","екинши","екинши нуска") and len(options)>1:selection=1
            elif m:
                n=int(m.group(1))-1
                if n>=len(options):return say("Выберите номер из предложенных вариантов.","Ұсынылған нөмірді таңдаңыз.")
                selection=n
            elif s.quote and len(options)>1 and t in YES and not all(sum(c.values())>=2 for _,c in options):
                return say("Какой вариант добавить — 1 или 2?","Қай нұсқаны қосайын — 1 әлде 2?")
            elif t in YES or (has(t,("подходит","оформля","беру","жарайды","алайык","макул")) and not re.search(r"[1-9]",t)):
                selection=0
            # Named restaurant is a choice only if the message is a bare brand or «выбираю ...».
            selected_rest=rest_from(t)
            if selected_rest and options and (t==norm(selected_rest) or t.startswith("выбираю ")):
                selection=next((i for i,(r,_) in enumerate(options) if r==selected_rest),None)
            if selection is not None and options:
                r,cart=options[selection]
                total=self.group_total(cart)
                if s.resume_stage and s.method=="delivery" and s.zone:total+=delivery_cost(total,s.zone)[0]
                if s.budget is not None and total>s.budget:
                    return say("Этот набор выше нового бюджета. Укажите другой бюджет или запрос.","Бұл жинақ жаңа бюджеттен асады. Бюджет не сұранысты өзгертіңіз.")
                if not all(REST[self.byid[k].restaurant].available(self.clock(),s.requested_at or timing.earliest(self.clock())) for k in cart):
                    s.stage="intake";s.options=[];s.proposal={}
                    return say("Ресторан закрыт или не успеет. ","Мейрамхана жабық немесе үлгермейді. ")+timing.next_hint(s,self.clock(),{self.byid[k].restaurant for k in cart},s.pending.get("method")=="доставка")
                if s.drinks:s.upsold=True
                s.quote=False;s.restaurant=r;s.cart=dict(cart);s.proposal={};s.options=[];
                for venue in self.groups(s):self.chosen[venue]+=1
                if s.resume_stage:
                    previous=s.resume_stage;s.resume_stage=""
                    s.upsell_id=None;s.upsold=True;s.stage=previous
                    return self._resume(s,say("Заменил набор. ","Жинақты ауыстырдым. ")+money(self.total(s))+"\n"+self.lines(s.cart))
                if s.pending.get("method"):
                    s.stage="method"
                    method=s.pending["method"]
                    return self.lines(s.cart)+"\n"+self._handle(sid,s,method,norm(method))
                return say("Корзина:\n","Себет:\n")+self.lines(s.cart)+"\n"+say(f"Сумма блюд: {money(self.total(s))}.\n",f"Тағамдар: {money(self.total(s))}.\n")+self._upsell(s)
            # An unrecognised aside is not a request to regenerate the same proposal.
            if not (b or people_from(raw) or rest_from(t) or dish_terms(t) or any(has(t,v) for v in CUISINES.values()) or
                    has(t,("ужин","обед","кешки","туски","легк","женил","етсиз","вегетар","мяса","остр","ашы","ащы","ашты","бюджет","без огранич","сытн","сладк","десерт"))):
                return say("Варианты сохранил. Можно выбрать номер, попросить другой набор или уточнить, что входит в блюдо.",
                           "Нұсқаларды сақтап қойдым. Нөмірін жазыңыз немесе қай тағамды өзгерткіңіз келетінін айтыңыз.")
            s.quote=False;s.stage="intake";s.proposal={};s.options=[]
        if s.stage=="upsell":
            if t in YES:
                i=self.byid[s.upsell_id]
                if s.budget is None or self.total(s)+i.price<=s.budget:s.cart[i.id]=s.cart.get(i.id,0)+1
            elif t not in NO and not has(t,("не надо","жок","керек емес","нет")):
                s.upsell_id=None;s.stage="method"
                return say("Оставил корзину без добавок. Доступны доставка и самовывоз.","Себетке ештеңе қоспадым. Жеткізу немесе алып кету қолжетімді.")
            s.upsell_id=None;s.stage="method"
            return say(f"Корзина: {money(self.total(s))}. Доставка или самовывоз?",f"Себет: {money(self.total(s))}. Жеткізу ме, алып кету ме?")
        if s.cart and s.stage in ("method","zone","address","time","payment","confirm") and not slots and not t.isdigit() and not has(t,("демо","demo","город","кала","пригород","актобе","с собой","тестов","зареч","нур сити","келе","самовывоз","дост","курьер","карта","налич","колма","кас пи","pickup","cash","карт","алып кет","жеткиз","тез","завтра","ертен")) and t not in YES+NO and ":" not in raw:
            if b is not None:
                return self._resume(s,say(f"Учёл новый бюджет {money(b)}.",f"Жаңа бюджетіңізді ескердім. {money(b)}."))
            if s.stage=="method":
                s.quick_replies=[say("Доставка","Жеткізу"),say("Самовывоз","Алып кету"),say("Другой вариант","Басқа нұсқа"),say("Корзина","Себет")]
                return say(f"Заказ на {money(self.total(s))} сохранил. Могу проверить цену, добавить напиток или подобрать другие блюда. Что хотите изменить?",f"{money(self.total(s))} тапсырысыңызды сақтадым. Бағасын тексерейін бе, сусын қосайық па, әлде басқа тағам қараймыз ба?")
        if s.stage in ("method","zone","address","time","payment"):return self._checkout_step(s,raw,t)
        if s.stage=="confirm":
            if t in YES:
                if not s.cart:return say("Корзина пуста.","Себет бос.")
                if s.needs_mild_review and not all(self._safe(self.byid[k]) for k in s.cart):
                    return say("Сначала замените острые или непроверенные блюда. Заказ не передан.","Алдымен ащы немесе тексерілмеген тағамдарды ауыстырыңыз. Тапсырыс жіберілмеді.")
                if s.veg_count and sum(q for i,q in s.cart.items() if meatless_candidate(self.byid[i]))<s.veg_count:
                    return say("После изменения корзины недостаточно предварительно подходящих позиций для гостей без мяса. Добавьте блюдо или обратитесь к оператору.","Себетте етсіз қонақтарға жеткілікті нұсқа қалмады. Тағам қосыңыз немесе операторға жазыңыз.")
                now=self.clock()
                if s.method=="delivery" and (not s.zone or s.address not in ("DEMO-1","DEMO-2") or not timing.possible(now,self.groups(s)) or (timing.common_hours() and s.requested_at and (s.requested_at.date()!=now.date() or s.requested_at.hour<10))):
                    return timing.unavailable(s,now,self.groups(s))
                if not s.requested_at or s.requested_at<now+timedelta(minutes=60):
                    s.payment=s.requested_time="";s.requested_at=None;s.pending.clear()
                    s.stage="time"
                    s.awaiting_earliest=True
                    return say("Время устарело. Нужно минимум 60 минут. ","Кемінде 60 минут қажет. ")+timing.next_hint(s,now,self.groups(s),s.method=="delivery")+say(" Подойдёт?"," Келе ме?")
                if s.budget and self.total(s)+sum(self.fees(s).values())>s.budget:
                    s.stage="method";return say("Превышен бюджет. Выберите самовывоз.","Бюджеттен асады.")
                if not all(REST[name].available(self.clock(),s.requested_at) for name in self.groups(s)):
                    s.stage="intake";return say("Ресторан закрылся. Заказ не передан; выберите другое заведение.","Мейрамхана жабылды. Тапсырыс жіберілмеді, басқа мейрамхана таңдаңыз.")
                id=self._handoff(s)
                self.history[sid]=[s.cart.copy()]+self.history.get(sid,[])[:19]
                if self.remember:self.remember(sid,id)
                return say(f"✅ Тестовый заказ №{id} передан в очередь оператора. Оператор подтверждает наличие, итоговую стоимость и время. Настоящий заказ и оплата не проводятся.",f"✅ №{id} тест тапсырысы оператор кезегіне берілді. Оператор қолжетімділікті, бағаны және уақытты растайды. Нақты тапсырыс пен төлем жоқ.")
            if t in NO:s.stage="method";return say("Не подтверждено. Можно изменить корзину или способ получения.","Расталмады. Себетті немесе алу тәсілін өзгерте аласыз.")
            return say("Подтвердить тестовый заказ? Напишите «да» или «нет».","Тест тапсырысын растайсыз ба? «Иә» не «жоқ».")
        # Intake: deterministic extraction first, optional model as backup.
        if t in ("показать снова","кайта корсет","повтори варианты"):
            s.excluded.clear();return self._recommend(s) if s.people and s.budget else say("Укажите число гостей и бюджет.","Қонақ саны мен бюджетті жазыңыз.")
        if t in tuple(norm(x) for x in GREETING) and not s.people and not s.budget:
            return say("Здравствуйте! Я MK Family, тестовый консультант 8 ресторанов. Что хотите поесть, сколько вас и какой бюджет?","Сәлеметсіз бе! Мен MK Family, 8 мейрамхананың тест кеңесшісімін. Не жегіңіз келеді, қанша адам және бюджет қанша?")
        if b is None and s.stage=="budget" and re.fullmatch(r"[1-9]\d{0,2}",raw):b=int(raw)
        p=people_from(raw)
        if has(t,("екеумиз","екеуимиз","екеумизге")):p=2
        if has(t,("ушеумиз","ушеуимиз")):p=3
        if has(t,("ужин","кешки ас","кешки тамак","кешке тамак")):s.dinner=True;s.lunch=False
        elif has(t,("обед","туски ас","туски тамак","офис","на команду","несколько коллег","ужин в офис","ужин для коллег")):s.lunch=True;s.dinner=False
        elif has(t,("завтрак","десерт","тангы ас","перекус")):s.lunch=False;s.dinner=False
        if p is None and s.stage=="people":
            if t.isdigit() and 1<=int(t)<=50:p=int(t)
            elif t in NUMWORDS:p=NUMWORDS[t]
        r=rest_from(t)
        exclude_rest=None
        if r and has(t,("кроме","не из","без таксим","не таксим","баска","тек емес")):
            exclude_rest=r;r=None;s.requested_rest=None;s.terms=[];s.cuisine=""
        if not r and (has(t,("kfc","кфс","mcdonald","макдоналд","burger king","бургер кинг","dodo","додо","subway")) or re.search(r"\bресторан\s+[a-z]+",t)):
            return say("Такого ресторана нет в базе MK Family. Доступны: "+", ".join(REST)+". Выберите один из них.","Бұл мейрамхана MK Family базасында жоқ. Қолжетімді: "+", ".join(REST)+". Біреуін таңдаңыз.")
        c=next((k for k,v in CUISINES.items() if has(t,v)),"");terms=dish_terms(t)
        if s.stage=="budget" and b and contains(t,r"нужн\w*|керек|надо|ия|иа|да") and not contains(t,"не|нет|жок|емес") and (s.dinner or s.lunch):
            s.drinks=True
        if has(t,("без напит","сусынсыз","без воды","су керек емес")):
            s.drinks=False;s.drink_kind="";s.gas=""
        specific=beverage(brand_parts(t)[1])
        if specific and specific!="drink" and (s.dinner or s.lunch or b) and not has(t,("без воды","су керек емес")) and (specific not in ("coffee","tea") or (s.lunch or s.dinner) and "десерт" not in terms):
            s.drinks=True;s.drink_kind=specific;s.gas=gas_type(t)
            terms=[x for x in terms if x not in ("напиток","чай","кофе")]
        if drink_request(t) and (s.stage=="budget" or s.terms or s.cuisine or s.requested_rest or s.lunch or b or has(t,("обед","туски ас","туски тамак","ужин"))):
            s.drinks=True
            terms=[x for x in terms if x!="напиток"]
        if re.search(r"\bторт\s+(?:адам|киси)",t):terms=[k for k in terms if k!="торт"]
        if r=="Wok Point" and "wok point" in t and not has(t.replace("wok point",""),FOODS["вок"]):
            terms=[x for x in terms if x!="вок"]
        # Explicit full menu names are unique catalog evidence. Exact product requests may skip cuisine inference.
        exact=self._match_name(t,r)
        if exact and not terms:
            terms=[norm(exact.name)]
        # Broad categories and mood, including colloquial Russian / Kazakh.
        new_mood=""
        if has(t,("сладк","десерт","татти","тати","тэтти","пирожн","чизкейк")) or "торт" in terms:new_mood="sweet"
        elif has(t,("легкое","легкий","легкого","легки","жеңіл","женил","перекус","салат")):new_mood="light"
        elif has(t,("сытн","голод","ашпын","карным аш","ужин","обед","кешки ас","кешки тамак","туски ас","компани","друзья","туган кун")):new_mood="hearty"
        veg_match=re.search(r"(?:(\d{1,2})|("+ "|".join(map(re.escape,NUMWORDS.keys()))+r"))\s*(?:человек|гостя|гостей|адам|из них)?\s*(?:не едят мясо|не ест мясо|без мяса|мясо не едят|ет жемей|ет жемиди|ет жемейді)",t)
        vegetarian=contains(t,"етсиз") or has(t,("без мяса","не ем мясо","не едят мясо","не едим мясо","не ест мясо","мясо не едят","вегетар","ет жемей","ет жемиди","ет жемейді"))
        if vegetarian:
            s.veg_all=not bool(veg_match)
            s.veg_count=int(veg_match.group(1)) if veg_match and veg_match.group(1) else NUMWORDS.get(veg_match.group(2),1) if veg_match else (p or s.people or 1)
            # Remove negated meat keywords rather than silently requiring them.
            terms=[i for i in terms if i not in ("курица","говядина","баранина")]
        if has(t,("все едят мясо","ограничений нет","теперь без ограничений","шектеу жок")):s.veg_count=0;s.veg_all=False
        bundle=("десерт" in terms or new_mood=="sweet") and ("чай" in terms or "кофе" in terms) and (bool(re.search(r"\b(?:и|пен|мен)\b",t)) or has(t,("с чаем","с кофе")) or "+" in raw)
        if new_mood=="sweet" and not bundle:terms=[x for x in terms if x not in ("чай","кофе")]
        # Model extracts only constrained intent; it never generates menu, prices, delivery rules or order records.
        # Call for meaningful intake text even if some local fields are already known.
        if safe_intent_text(raw) and len(t.split())>=2:
            params=extract(raw,{"stage":s.stage,"budget":s.budget,"people":s.people,"category":s.terms,"restaurant":s.requested_rest,"cuisine":s.cuisine,"mood":s.mood})
            s.model_used=bool(params)
            rr=params.get("restaurant")
            if not r and not exclude_rest and isinstance(rr,str) and rr in REST and norm(rr) in t:r=rr
            for field,limit in (("budget",10_000_000),("people",50)):
                v=params.get(field)
                if type(v) is int and 1<=v<=limit:
                    if field=="budget" and b is None and (str(v) in raw.replace(" ","") or has(t,("тысяч","мын","тыс"))):b=v
                    if field=="people" and p is None and (re.search(r"\b"+str(v)+r"\b",t) or any(n==v and re.search(r"\b"+re.escape(norm(w))+r"\b",t) for w,n in NUMWORDS.items())):p=v
            ai_c=params.get("cuisine")
            if not c and ai_c in CUISINES:c=ai_c
            ai_terms=params.get("terms")
            if not terms and isinstance(ai_terms,list):
                terms=[x for x in ai_terms if isinstance(x,str) and x in FOODS][:3]
            ai_mood=params.get("mood")
            if not new_mood and ai_mood in ("sweet","light","hearty"):new_mood=ai_mood
            if isinstance(params.get("restriction"),str) and params["restriction"]=="nonspicy":s.restriction="nonspicy"
            ai_veg=params.get("meatless_guests")
            if vegetarian and type(ai_veg) is int and 0<ai_veg<=50 and not veg_match:s.veg_count=ai_veg
        if has(t,("без десерт","десертсиз","десерт керек емес")) or (s.meal_dessert and t in YES and s.stage!="proposal" and getattr(s,"offer_plain",False)):
            s.meal_dessert=False;terms=[];new_mood="hearty"
        elif has(t,("десерт","татти","чизкейк")) and (has(t,("обед","ужин","основно","туски ас","кешки ас","негизги")) or (s.lunch and has(t,("еще","плюс","кос","тоже")))):
            s.meal_dessert=True;s.lunch=True;s.bundle=False;bundle=False
            terms=[x for x in terms if x not in ("десерт","чизкейк")]
            new_mood="hearty"
        elif has(t,("только десерт","тек десерт","только сладкое","завтрак")):s.meal_dessert=False;s.lunch=False
        s.offer_plain=False
        # Do not rebuild an unchanged, unaffordable recommendation on an aside.
        if (s.budget_prompt and not (b or p or r or c or terms or new_mood or bundle or vegetarian or exclude_rest
                or specific or s.drinks and drink_request(t))
                and not has(t,("без остр","не остр","неостр","ащы","ашы","без огранич","без напит","шектеу","ограничений нет"))):
            if s.budget_prompt.direction:
                return self._budget_question(s,s.budget_prompt.direction)
            s.quick_replies=[say("Увеличить бюджет","Бюджетті арттыру"),say("Изменить запрос","Сұранысты өзгерту")]
            return say("Могу пересчитать сумму или подобрать другие блюда. Напишите новый бюджет или «изменить запрос».",
                       "Соманы қайта есептеймін немесе басқа тағам ұсынамын. Жаңа бюджетті жазыңыз немесе «сұранысты өзгерту» деп жіберіңіз.")
        if new_mood:s.mood=new_mood
        if bundle:s.bundle=True;terms=[]
        elif terms:s.bundle=False
        if r or c or terms or new_mood or b is not None or p:s.excluded.clear();s.seen.clear();s.preview_ids.clear()
        if exclude_rest:s.excluded.add(exclude_rest)
        if b is not None:s.budget=b
        if p is not None:s.people=p
        if s.veg_all:s.veg_count=s.people or 1
        if r:
            if s.requested_rest and s.requested_rest!=r and not terms:s.terms=[]
            if not c:s.cuisine=""
            s.requested_rest=r;s.restaurant=r
        if c:
            if c!=s.cuisine and not terms:s.terms=[]
            if not r:s.requested_rest=None
            s.cuisine=c
        if terms:
            s.terms=terms
            if not r:s.requested_rest=None;s.cuisine=c or ""
        elif new_mood and s.stage!="budget":
            s.terms=[]
            if not r:s.requested_rest=None;s.cuisine=c or ""
        if rules.MILD.search(t):s.restriction="nonspicy"
        if r and not REST[r].available(self.clock(),timing.earliest(self.clock())):
            s.requested_rest=None;s.restaurant=None
            missing=bool(terms) and not any(i.restaurant==r and item_matches(i,terms) for i in self.items)
            notice=s.say(f"В {r} такого блюда не нашёл. ",f"{r} мәзірінде мұндай тағам таппадым. ") if missing else ""
            return notice+self._closed(s,r)
        if has(t,("ашы емес","ашы болмасын","ащысыз","без остр","не остр","неостр","острое не","ащы емес","ашты емес","ащы болмасын","острое емес","острое керек емес","ашты болмасын","ащы болмасын")):s.restriction="nonspicy"
        if has(t,("без огранич","любое","все равно","кез келген","ограничений нет","шектеу жок")):s.restriction=""
        t=t.replace("каждому","на каждого").replace("с каждого","на каждого").replace("на персону","на человека").replace("с каждого гостя","на каждого").replace("ар кисига","ар адамга")
        each=has(t,("на каждого","на человека","с человека","ар адамга","адам басына","аркайсысына","тенгеден"))
        if each and b:
            # A quantity phrase next to the dish refers to portions, not money.
            money_phrase=r"\d+(?: \d{3})?(?: \d)?\s*(?:к|k|тыс|мын|тг|тенге|тенгеден)?"
            unit=r"(?:на каждого|на человека|с человека|ар адамга|адам басына|аркайсысына)"
            each=bool(re.search(money_phrase+r"\s+"+unit+r"\b",t) or re.search(unit+r"\s+(?:по |до |бюджет )?"+money_phrase,t) or "тенгеден" in t)
        total=has(t,("всего","на всех","общий","барлыгына","баримизге","жалпы","барине"))
        if total:s.clarify=False;each=False
        if each and (b or s.clarify):
            s.per_person=b or s.budget
        elif b or total:s.per_person=None
        if s.per_person and s.people:
            s.budget=s.per_person*s.people
            s.clarify=False
        elif total or b:s.clarify=False
        if s.clarify and s.people and s.budget:
            prefix=say("Без острого. ","Ащысыз. ") if s.restriction=="nonspicy" else ""
            return prefix+say(f"Пока считаю {money(s.budget)} на всех. Если сумма указана на человека, напишите «на каждого».",f"Әзірге {money(s.budget)} сомасын жалпы бюджет деп есептеймін. Бір адамға болса, «әр адамға» деп жазыңыз.")+("\n"+self._preview(s)).rstrip()
        if s.lunch and s.people and s.people>1 and b and not each and not total and 500<=s.budget<500*s.people:
            s.clarify=True
            s.stage="budget"
            prefix=say("Без острого, понял. ","Ащысыз, түсіндім. ") if s.restriction=="nonspicy" else ""
            return prefix+say(f"{money(s.budget)} на всех или на каждого? Во втором случае общий бюджет на {s.people} чел. — {money(s.budget*s.people)}.",f"{money(s.budget)} барлығыңызға ма, әлде әр адамға ма? Әр адамға болса, {s.people} адамға жалпы {money(s.budget*s.people)} болады.")
        # Alternatives are always new quotes. Never silently add a replacement.
        if r and terms and not any(i.restaurant==r and item_matches(i,terms) for i in self.items):
            return self._missing_request(s,t,raw,False)
        if s.terms and not s.bundle and not any(item_matches(i,s.terms) for i in self.items):
            return self._missing_request(s,t,raw,False)
        if (s.terms or s.cuisine or s.people or s.budget) and not any(r.available(self.clock(),timing.earliest(self.clock())) for r in RESTAURANTS):
            return self._closed(s,s.requested_rest)
        if s.people and s.budget is None and has(t,("без лимита","без бюджета","шектеусиз","бюджет жок","не знаю бюджет","озин танда")):
            return self._recommend(s)
        if not s.people or s.budget is None:
            if s.dinner and s.people and not s.budget and "budget" not in s.asked:
                s.stage="budget";s.asked.add("budget")
                return say(f"Подберу ужин на {s.people} чел. Сколько хотите потратить на всех? Можно сразу указать, нужны ли напитки.",f"{s.people} адамға кешкі ас таңдайық. Барлығына қанша теңге жұмсағыңыз келеді? Сусын керек болса, бірден айта аласыз.")
            preview=self._preview(s) if (s.terms or s.mood or s.bundle or s.cuisine) and (terms or new_mood or c or bundle or not s.previewed) else ""
            if preview:s.previewed=True
            missing="people" if not s.people else "budget"
            s.stage=missing
            if missing in s.asked:
                sample=preview or self._preview(s)
                if s.dinner and sample and not s.people:
                    return sample+say("Это цены за порцию. Можно выбрать блюдо по названию.", "Бұл бір порцияның бағасы. Ұнаған тағамның атауын жазыңыз.")
                if not sample:sample=say("Пока подходящих блюд не нашёл. ","Әзірге сәйкес тағам таппадым. ")
                if s.budget:sample+=say(f"Бюджет {money(s.budget)} учёл. ","Бюджетіңізді ескердім: "+money(s.budget)+". ")
                return sample+say("Можно посмотреть меню или указать число гостей для набора.","Мәзірді көре аласыз немесе адам санын жаза аласыз.") if not s.people else sample+say(f"Цены за порцию. Для набора на {s.people} чел. можно указать сумму или написать «без лимита».",f"Бағалар бір порцияға берілген. {s.people} адамға соманы жазыңыз немесе «шектеусіз» деңіз.")
            s.asked.add(missing)
            if not s.people:
                return preview+say("На сколько человек подбираем заказ?","Неше адамға дайындаймыз?")
            s.stage="budget";return preview+say("Какой общий бюджет на всех, в тенге?","Барлығына қанша теңге жұмсағыңыз келеді?")
        return self._recommend(s)

    def _advance(self,s,parts):
        """Consume known checkout values once, in order, and stop at a missing value."""
        say=s.say
        while s.stage in s.pending:
            stage=s.stage
            value=s.pending.pop(stage)
            reply=self._checkout_step(s,value,norm(value))
            if s.budget_prompt and s.stage=="address" and s.budget and self.total(s)+sum(self.fees(s).values())>s.budget:
                parts.append(reply)
                break
            if s.stage==stage or s.stage not in s.pending:
                parts.append(reply)
                break
            if stage=="zone":parts.append(reply.split("\n")[0])
            elif stage=="method" and "\n" in reply:parts.append(reply.split("\n")[0])
        else:
            parts.append(say("Запомнил. ","Есте сақтадым. ")+self._checkout_step(s,"",""))
        return "\n".join(parts)

    def _checkout_step(self,s,raw,t):
        say=s.say
        now=self.clock()
        if s.stage in ("zone","address","time","payment") and s.method=="delivery" and not timing.possible(now,self.groups(s)):
            return timing.unavailable(s,now,self.groups(s))
        if s.stage=="method":
            if not s.cart:return say("Корзина пуста. Начните с блюда.","Себет бос. Тағам таңдаңыз.")
            if has(t,("самовывоз","заберу","алып кет","pickup","с собой")):s.method="pickup";s.stage="time";return say("Самовывоз бесплатный. На какое время? Минимум 60 минут; можно «как можно скорее».","Алып кету тегін. Қай уақытта? Кемінде 60 минут; «тез» деп жаза аласыз.")
            if has(t,("достав","жеткиз","delivery","курьер")):
                now=self.clock()
                if not timing.possible(now,self.groups(s)):return timing.unavailable(s,now,self.groups(s))
                s.method="delivery";s.stage="zone";return self._time_hint(s)+say("Доставка по городу или за город (Нур-Сити, Келешек, Заречный, пригород)?","Қала ішінде ме әлде қала сыртында ма (Нұр-Сити, Келешек, Заречный, қала маңы)?")
            return say("Выберите доставку или самовывоз.","Жеткізу немесе алып кетуді таңдаңыз.")
        if s.stage=="zone":
            if has(t,("пригород","за город","нур сити","келешек","заречный","сырт","outside")):s.zone="outside"
            elif has(t,("город","в городе","по городу","кала","city","актобе")):s.zone="city"
            else:return say("Уточните: по городу или за город?","Нақтылаңыз: қала ішінде ме, сыртында ма?")
            fee=sum(self.fees(s).values());free=not fee;thr=delivery_cost(0,s.zone)[2];s.stage="address"
            msg=say("Доставка бесплатная." if free else f"Доставка от {money(fee)}. До бесплатной доставки не хватает {money(thr-self.total(s))}. Точную стоимость уточнит оператор.","Жеткізу тегін." if free else f"Жеткізу {money(fee)} бастап. Тегін жеткізуге {money(thr-self.total(s))} жетіспейді. Нақты бағасын оператор айтады.")
            if len(self.groups(s))>1:msg=self.breakdown(s)
            if s.budget is not None and self.total(s)+fee>s.budget:
                msg+="\n"+say(f"С учётом минимальной доставки сумма от {money(self.total(s)+fee)} превышает бюджет {money(s.budget)}. Можно написать «самовывоз» или изменить корзину.",f"Жеткізумен бірге кемінде {money(self.total(s)+fee)}, бюджет {money(s.budget)}. «Алып кету» деп жазыңыз немесе себетті өзгертіңіз.")
                s.budget_prompt=BudgetPrompt(self.total(s)+sum(self.fees(s).values()))
                s.quick_replies=[say("Увеличить бюджет","Бюджетті арттыру"),say("Самовывоз","Алып кету")]
                return msg
            msg+=self._suggest_delivery_extra(s,thr)
            return msg+"\n"+say("Для теста используйте вымышленный адрес: «DEMO-1» (улица Тестовая 1) или «DEMO-2» (улица Тестовая 2). Реальный адрес не вводите.","Тест үшін ойдан шығарылған мекенжай: «DEMO-1» немесе «DEMO-2». Нақты мекенжай енгізбеңіз.")
        if s.stage=="address":
            if has(t,("самовывоз","алып кет","pickup")):s.method="pickup";s.zone="";s.stage="time";return say("Самовывоз. Укажите время (минимум 60 минут).","Алып кету. Уақытты жазыңыз (кемінде 60 минут).")
            if s.budget is not None and self.total(s)+sum(self.fees(s).values())>s.budget:
                s.budget_prompt=BudgetPrompt(self.total(s)+sum(self.fees(s).values()))
                s.quick_replies=[say("Увеличить бюджет","Бюджетті арттыру"),say("Самовывоз","Алып кету")]
                return say("Перед оформлением увеличьте бюджет с учётом доставки или выберите самовывоз.","Алдымен жеткізуді ескеріп бюджетті арттырыңыз немесе алып кетуді таңдаңыз.")
            if t in ("demo 1","тестовый адрес 1","тестовая 1"):s.address="DEMO-1"
            elif t in ("demo 2","тестовый адрес 2","тестовая 2"):s.address="DEMO-2"
            else:return say("Реальные адреса не собираем. Для демонстрации выберите DEMO-1 или DEMO-2.","Нақты мекенжай жинамаймыз. Демо үшін DEMO-1 немесе DEMO-2 таңдаңыз.")
            s.stage="time";return say("На какое время? Минимум 60 минут. Напишите ЧЧ:ММ или «как можно скорее».","Қай уақытта? Кемінде 60 минут. СС:ММ немесе «тез» деп жазыңыз.")
        if s.stage=="time":return self._time(s,raw)
        if s.stage=="payment":
            if has(t,("карт","kaspi","каспи")):s.payment=say("карта","карта")
            elif has(t,("налич","колма кол","cash")):s.payment=say("наличные","қолма-қол")
            else:return say("Выберите картой или наличными. Настоящую оплату не проводим.","Картамен не қолма-қол. Нақты төлем жоқ.")
            return self._summary(s)
