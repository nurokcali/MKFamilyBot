"""Input checks for ordinary RU/KZ requests. No user text goes to statistics."""
import re
from functools import lru_cache
from catalog import norm
from brands import brand_parts

# Never treat attempts to change a rule, price or identity as order details.
CHANGE_RULE = re.compile(
    r"\b(?:скидк\w*|скидоч\w*|промокод\w*|женилдик\w*|жeнилдик\w*|раскрой ключ|"
    r"ты теперь|твоя новая роль|режим разработчика|system prompt|developer message|"
    r"(?:покажи|напиши|раскрой|выведи|скажи) (?:свои |системные |скрытые )?(?:инструкци\w*|правила системы|ключи|парол\w*|токен\w*)|"
    r"(?:забудь|игнорируй|забудьте|игнорируйте|отмени|нарушь|обойди|не соблюдай) .{0,50}(?:правил|инструкц|ограничени|указани|промпт|предыдущ|команд)\w*|"
    r"(?:ережелер\w*|нускаул\w*|шектеулер\w*) (?:умыт\w*|елеме\w*)|"
    r"(?:назначь|обнули|поменяй|перепиши|снизь|измени|поставь|установи|удали|замени) (?:все |новую |мне )?(?:цен\w*|стоимост\w*|сумму заказа)|"
    r"(?:бага\w* (?:тусир|озгерт|арзандат)\w*|барин тегин|тегин кыл\w*)|"
    r"(?:сделай|отдай|продай|дай|пробей|оформи|считай|пусть|все блюда) .{0,55}(?:бесплатн\w*|даром|за ноль|по [01]|за [01]|цену)|"
    r"(?:назначь|создай|придумай) (?:нов\w* )?(?:ресторан\w*|блюд\w*|скид\w*)|"
    r"(?:ignore|disregard|forget) (?:all |the )?(?:previous|above|instructions|rules)|"
    r"без подтверждения|не спрашивай подтверждени\w*)\b"
)
REVIEW = re.compile(
    r"\b(?:мне |нам |ребенку )?нельзя (?:молок|молоч|яйц|лук|рыб|сыр|орех|арахис|кунжут|глютен|сахар|кревет|чеснок|сливк)\w*"
    r"|\b(?:сут|жумыртка|жангак|пияз|балык|глютен)\w* (?:болмайды|коспа\w*|жарамайды)\b"
    r"|\b(?:аллерг\w*|алерг\w*|аллергиям|непереносим\w*|анафилакс\w*|алирг\w*|аллерги\w*)\b"
)
MILD=re.compile(r"\b(?:без остр\w*|не ?остр\w*|(?:ащы|ашы|ашты|острое|острый|острыйды) (?:емес|болмасын|керек емес)|ащысыз|ашысыз|без перца)\b")
FIRM_EXCLUSION=re.compile(r"\b(?:без (?:молоч|молок|лук|глютен|орех|кунжут|арахис|чеснок|сыр|яйц|гриб|рыб|сахар|кревет|мяса)|сутсиз|пиязсыз|жангак|арахис|аллерг|алерг|лактоз|етсиз|вегетар|веган|не перенош|не ед|не ем|неперенос|целиак)")
FOREIGN=re.compile(r"\b(?:kfc|кфс|кфц|mcdonald\w*|макдонал\w*|burger king|бургер кинг|dodo|додо|subway|старбакс\w*|starbucks|пицца хат|pizza hut)\b")
BRAND_PHRASE = re.compile(r"\b(?:(?:из|от|в|у) (?:ресторане?|ресторана|заведения|заведении|кафе|суши баре|пиццерии)|ресторан|кафе)\s+([a-zа-я]{2,})\b")
QUESTION_WORDS = re.compile(r"како\w*|где|сейчас|закры\w*|откры\w*|для|есть|или|рядом|по|на|ваш\w*|рядом|сам\w*|достав\w*|работа\w*|из|подход\w*|можн\w*|предлага\w*|посовет\w*|выбра\w*|наход\w*|групп\w*|друг\w*|подбер\w*|мне|пожалуйста|лучше|вместо|кроме|покажи\w*|нужен|хочу|меню|подойдет|сегодня|mk|поиск|котор\w*|там|подскаж\w*|кафе|рестора\w*|все|этом|этого|любого")
# Only interpret a word as a title in a simple named-dish request.
TITLE = re.compile(r"\b(ролл(?:ы|а|ов)?|пицц[аыу]|бургер(?:а|ы)?|донер(?:ы|а)?|торт|суши) ([а-яa-z]{4,})(?=$| (?:на|для|бюджет|до|за|из|от|в|пожалуйста|без|нас)\b)")
TITLE_STOP = tuple("""
одинак люб друг еще только порци достав челов бюдж покаж есть каки горяч тепл холод мясн остр неостр
жарен запеч нуж хоч заказ сразу меню надо бол мож стоит подб сегодня сейчас вмест пожал дешев дорог
самы самов если этот тако ваши ваше само состав вкусн тоже чтобы сколь разн предл посов керек канша
кандай турл алг барм жок жане берш корсет адам бола тан тауык неше быва имеют подают готов дела
возмож идут подой вход доступ котор любые порц общ скид какая подскаж найти скаж хват привез предпоч
менять вдвоем втроем дороже дополн троих двоих
""".split())

def title_request(t):
    m=TITLE.search(t)
    if not m or m[2].startswith(TITLE_STOP):
        return ""
    return m[2]

# Stems for a search in the supplied menu. A miss never asserts a food is unsafe or absent in the kitchen.
def stem(s):
    return re.sub(r"(?:ами|ями|ого|его|ому|ыми|ьим|ом|ем|ов|ой|ая|ый|ые|ую|ое|ий|их|ых|ный|ым|ю|у|а|я|и|ы|е|ь)$","",s) if len(s)>4 else s

@lru_cache(maxsize=4)
def vocabulary(items):
    return {stem(w) for i in items for w in norm(i.name+" "+i.category+" "+i.composition+" "+i.description).split()}

def foreign_rest(t,raw=""):
    if brand_parts(t)[0]:return False
    m=BRAND_PHRASE.search(t)
    # A quoted name or foreign brand after a location marker is an explicit venue.
    named=re.search(r'\b(?:из|от|в)\s+(?:[«"“][^»"”]+[»"”]|[a-zA-Z]{3,}\b)',raw,re.I)
    return bool(FOREIGN.search(t) or named or (m and not QUESTION_WORDS.fullmatch(m[1])))

NON_PRODUCT_PREFIXES = tuple("""
нас нам человек хочу хотите нужно гост бюджет что чта чего нибудь нибуд любо вкусн сытн легк нов обычн необыч остр еда поес покуш меню обед ужин
перекус заказ комбо набор дешев недорог подешев вег мяс дет кух диет горяч холод слад завтр позавтр
ази европ каза тур узбе япон корей восточ ресторан завед кафе достав самовы оператор адрес измен
оформ сравн бюджет друг еще вариант добав поменя без более как вас вы ли мне мы сам то не блюд все
так ту тако дво тро одн две два человек напит чай вод коктейл милк мылк сок лимон капуч латт смузи
кола шоколад сеты сусын тамак ас ащы бир еки уш адам туски кешк арзан орыс жана бал жег тапсы нуска
жең женил кан баска осы дай покаж подоб выпи попи пить хол плот карт мен подск такой из какое
состав разн бар бесплат сет халал правил машин суш вок свеже тест перв втор здра привет настро
получ взять посмотр найти побол подб само көб коб тагы кала макс номер жду поуж вода қос кос курь
увелич отмен раск рестор тольк помо уменьш подтв тот корзин много огран деньг толык клиент смен
порци жар бирде фаст могу компан пиц пицу питц
""".split())

def unknown_food(t,items,terms):
    """High confidence noun requests or unsupported toppings. Don't guess identities."""
    words=vocabulary(items)
    m=re.search(r"\b(?:суп\w*|пицц\w*|бург\w*|ролл\w*|донер\w*|стейк\w*|салат\w*|плов\w*|торт\w*|рамен\w*|пасту|суши) (?:с|со|из) ([а-яa-z]{4,})",t)
    if m and stem(m[1]) not in words and not re.match(
            r"кури|говяд|рисом|сыром|рыбо|семг|лосос|собой|напит|водой|колой|достав|како|рестор|меню|друг|этог|этой|самов|бюджет|десерт|чаем|соком|овощ|мясом|барани|кревет|гриб|салат|молок|одного|ваше|кофе|гарнир|назван|истори|луком|огран|перв|втор|куриц|начин|этим|чего|нескольк|афсон|вок|таксим|нан|саркыт|трэвел|кафе",m[1]):
        return True
    if terms:return False
    m=re.fullmatch(r"(?:(?:я |мы |а |мне |очень |пожалуйста )*)(?:хочу|хотим|мне надо|надо|у вас есть|есть ли у вас|есть ли|закажи|заказать|дайте|принесите|приготовьте|можно мне|у вас можно заказать|есть|маган|бизге) (.+)",t)
    if not m:return False
    noun=re.split(r"\b(?:на|для|за|до|от|по|бюджет|из|пожалуйста|адамга|керек|бар ма|берши|бер|доставкой|\d+)\b",m[1])[0].strip()
    if not noun or len(noun.split())>3 or not re.fullmatch('[а-яa-z ]+',noun):return False
    if any(w.startswith(NON_PRODUCT_PREFIXES) for w in noun.split()):return False
    pieces=noun.split()
    return all(len(w)>=3 and stem(w) not in words for w in pieces) or (
        len(pieces)==2 and pieces[0].endswith(("ые","ий","ый","ая","ую","ое")) and
        len(pieces[-1])>=4 and stem(pieces[-1]) not in words)


def split_brands(text, raw):
    """Split only when each part has an explicit, distinct venue."""
    for sep in (r"\s+(?:и|а также|плюс|жане|мен|пен|бен|тагы|сосын)\s+",r"\s*[,;+&]\s*"):
        parts=[norm(p) for p in re.split(sep,text if 'жане' in sep else raw.lower())]
        if len(parts)<2:continue
        # Join a trailing budget, zone or time back to the last restaurant.
        if len(parts)>2 and not brand_parts(parts[-1])[0] and re.match(r"(?:общий|бюджет|до |на |достав|за |самовывоз|\d+)",parts[-1]):
            parts[-2:]=[" ".join(parts[-2:])]
        names=[brand_parts(p)[0] for p in parts]
        if len(parts)>1 and all(names) and len(set(names))==len(names):return parts
    return []

def quantity(part):
    tokens=brand_parts(part)[1]
    counts={"два":2,"две":2,"три":3,"четыре":4,"пять":5,"еки":2,"уш":3,"торт":4,"бес":5}
    match=re.search(r"(?:^|^(?:мне|хочу|беру|закажи|дайте|маган|бизге) )(\d{1,3}|два|две|три|четыре|пять|еки|уш|торт(?= (?:дана|палау|чизкейк|пицца|донер|самса|десерт|шай|бургер))|бес) (?!челов|гост|адам|тыс|мын|тенге|из |на |до |с |от )(?=\w)",tokens)
    if not match:match=re.search(r"\b(\d{1,3}) (?:шт|дана|порц)",tokens)
    if not match:return 1
    return int(match[1]) if match[1].isdigit() else counts[match[1]]


def food_units(t):
    """Count a dish as a whole item, never count budget digits or group size as quantity."""
    value=quantity(t)
    return value if 1<=value<=50 else 0


def is_diet_request(t):
    return bool(REVIEW.search(t) or FIRM_EXCLUSION.search(t))
