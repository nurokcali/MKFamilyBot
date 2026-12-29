"""Drink browsing and mixed food + beverage questions, without consuming checkout answers."""
from collections import defaultdict, deque
import re

from brands import brand_parts
from catalog import money, norm
from conversation import alternative, gas_type, fits_drink, qty_for
from drink_types import FAMILIES, RULES, SPECIAL, drink_type
from guide import Guide, DETAIL, RETURN, TASTE, COMPARE, LOW, references
from menu_index import card, clean, topic_for, word, portion

LIST = r'т[иы]з[иы]м\w*|турлер\w*|кандай|корсет\w*|спис\w*|меню|маз[иы]р\w*|виды|выбор|ассортимент|покаж\w*|каки\w*|перечисл\w*|барлык|все'
MORE = r'баска(?:ша)?(?: вариант\w*| нуска\w*| сусын\w*)?|озге\w*|друг\w* (?:вариант\w*|напит\w*)|ещ[её]|тагы|дальше|остальные'
ANYWHERE = r'кайда бар|кай жер\w*|кайсы жерде|кай мейрамхана\w*|где (?:есть|можно|найти)|везде|во всех ресторанах|барлык мейрамханалар\w*'
ELSEWHERE = r'(?:баска|озге) (?:жер|мейрамхан|ресторан|заведен)\w*|друг\w* (?:мест|ресторан|заведен|кафе)\w*|еще где|где еще'
MEAL = r'ужин\w*|обед\w*|завтрак\w*|тамак\w*|туски|кешки|сытн\w*|набор|подбери ужин|десерт\w*|сушня[кг]пен|сушня[кг]ымен'
ACTION = r'берш\w*|берин\w*|кос(?:шы|ыныз|айык)?|алам(?:ын)?|добав\w*|положи\w*|беру|возьму|дайте|закажу'
DECLINE = r'не надо|не добав\w*|не хочу|не бери|не нужно|кажет емес|керек емес|коспа\w*|алмаймын|убер\w*|удал\w*|алып таста\w*|сусынсыз|без напит\w*|без воды'
FLAVORS = {
    r'орео\w*|oreo':r'орео|oreo', r'сникерс\w*|snickers':r'сникерс|snickers',
    r'единорог\w*':r'единорог',r'карамел\w*':r'карамел', r'ягод\w*|жидек\w*':r'ягод|клубник|малин|смородин',
    r'шоколад\w*':r'шоколад',r'клубнич\w*|клубник\w*|кулпынай\w*':r'клубни',
    r'ванил\w*':r'ванил',r'банан\w*':r'банан',r'манго':r'манго',r'мят\w*|жалбыз\w*':r'мят',
    r'апельсин\w*':r'апельсин',r'ябло\w*|алма\w*':r'ябло',r'персик\w*|шабдалы\w*':r'персик',
    r'вишн\w*|шие\w*':r'вишн', r'ананас\w*':r'ананас', r'малин\w*|танкурай\w*':r'малин',
    r'фисташ\w*|писте':r'фисташ',r'арбуз\w*|карбыз\w*':r'арбуз',
    r'латте\w*':r'латте',r'капуч+ин\w*':r'капучино',r'американо':r'американо',
}


def _varied(items, topic):
    """Interleave subcategories so a low-price water brand cannot fill the page."""
    groups = defaultdict(deque)
    for i in sorted(items, key=lambda i:(i.price,i.id)):
        groups[drink_type(norm(i.name)) or i.category].append(i)
    priority = ('cocktail','milkshake','smoothie','lemonade','juice','tea','coffee','ayran','mors','water')
    order = [key for key in priority if key in groups]+[k for k in groups if k not in priority]
    if topic=='cocktail':
        return [i for key in order for i in groups[key]]
    return [groups[k].popleft() for _ in range(max(map(len,groups.values()),default=0))
            for k in order if groups[k]]


def _label(s, topic):
    return s.say(*FAMILIES[topic][1:])


def _page(bot,s,notice=''):
    g, say = s.guide, s.say
    count = 6 if g.topic=='drinks' else 5
    rows = [bot.byid[k] for k in g.pool[g.offset:] if g.readonly or bot._guide_available(s,bot.byid[k])][:count]
    if not rows:
        bot._guide_buttons(s,say('Все напитки','Барлық сусындар'),say('Сначала','Басынан'))
        return say('Других вариантов по этому запросу сейчас нет. Могу показать все напитки.',
                   'Осы сұрауға сай басқа нұсқа қалмады. Барлық сусынды көрсете аламын.')
    g.prior, g.rows, g.focus = g.rows, tuple(i.id for i in rows), ''
    if len(rows)==1:
        g.focus=rows[0].id
    g.offset = g.pool.index(rows[-1].id)+1
    g.last_mode = 'list'
    title = _label(s,g.topic)
    if g.venue:
        title += ' · '+g.venue
    if g.readonly:
        title += say('. Сейчас заказать нельзя, показываю для справки.','. Қазір тапсырыс беру мүмкін емес. Бағалары танысу үшін көрсетілген.')
    lines = [notice,title]
    previous=''
    for n,i in enumerate(rows,1):
        family=drink_type(norm(i.name))
        if g.topic=='cocktail' and family=='milkshake' and previous!='milkshake':
            lines.append(say('Молочные коктейли','Сүтті коктейльдер'))
        previous=family
        name = i.name if g.venue else i.name+' · '+i.restaurant
        size = (' · '+portion(i)) if i.portion else ''
        lines.append(f'{n}. {name}{size} — {money(i.price)}')
    chips = []
    if g.offset<len(g.pool):
        chips.append(say('Покажи ещё','Тағы көрсет'))
    if g.topic=='drinks':
        kinds={tag for k in g.pool for tag in bot.menu.kind[k]}
        examples=[_label(s,key) for key in ('cocktail','milkshake','smoothie','lemonade','tea','coffee','juice','ayran','water') if key in kinds]
        if g.missing_drink:
            chips.append(say('В другом заведении','Басқа жерден'))
        chips.extend(examples[:3])
        if examples:
            lines.append(say('Можно выбрать категорию или номер, чтобы узнать состав.','Санатты таңдаңыз немесе құрамын білу үшін нөмірін жазыңыз.'))
    else:
        if len(rows)>1:
            chips.append(say('Что вкуснее?','Қайсысы дәмдірек?'))
        chips.append(say('Все напитки','Барлық сусындар'))
    chips.append(say('Подробнее 1','Толығырақ 1'))
    bot._guide_buttons(s,*chips)
    return '\n'.join(x for x in lines if x)


def _local_budget(bot,s,limit):
    caps=[b for b in (limit,s.budget) if b is not None]
    return min(caps)-bot.total(s) if caps else None


def _missing(bot,s,topic,venue,pool,limit,filtered=False):
    """Separate a local alternative from a matching drink at another venue."""
    g,say=s.guide,s.say
    label=_label(s,topic).lower()
    g.missing_drink=topic
    g.last_mode='drink_miss'
    bot.missing[label]+=1
    if filtered or not venue:
        msg=say(f'По этому запросу в меню не нашёл подходящих вариантов ({label}).',
                f'Мәзірден сұрауыңызға сай сусын таппадым ({label}).')
    else:
        msg=say(f'В меню {venue} не нашёл такую позицию ({label}).',
                f'{venue} мәзірінде «{_label(s,topic)}» санатындағы сусын жоқ.')
        if topic=='milkshake':
            msg=say(f'В меню {venue} нет милкшейков.',f'{venue} мәзірінде милкшейк жоқ.')
    chips=[]
    elsewhere=sorted([i for i in pool if i.restaurant!=venue and bot._guide_available(s,i) and (limit is None or i.price<=limit)],key=lambda i:i.price)
    if elsewhere and venue:
        i=elsewhere[0]
        msg+='\n'+say(f'В {i.restaurant} есть {i.name} за {money(i.price)}.',
                      f'{i.restaurant} мәзірінде {i.name} бар, бағасы {money(i.price)}.')
        if s.cart:
            msg+=say(' Это другой ресторан. Напиток не добавлял.',' Ол басқа мейрамханада, себетке қоспадым.')
        chips.append(say('В другом заведении','Басқа жерден'))
    if venue and topic!='drinks':
        candidates=bot._matching(s,g,bot.menu.tags['drinks'],'drinks',venue)
        local=[i for i in candidates if bot._guide_available(s,i) and (limit is None or i.price<=limit)]
        if local:
            preferred=('ayran','mors','juice') if topic in ('milkshake','cocktail','smoothie') else ('mors','lemonade','juice')
            alt=min(local,key=lambda i:(next((n for n,k in enumerate(preferred) if k in bot.menu.kind[i.id]),99),i.price))
            g.rows=(alt.id,)
            g.focus=alt.id
            g.topic='drinks'
            msg+='\n'+say(f'Из {venue} могу предложить {alt.name} за {money(alt.price)}.',
                          f'{venue} мәзірінен «{alt.name}» ұсынамын — {money(alt.price)}.')
            if s.cart and venue in bot.groups(s):
                total=money(bot.total(s)+alt.price)
                msg+=say(f' С ним сумма блюд составит {total}. Добавить?',f' Барлығы {total} болады. Қосайын ба?')
                chips.insert(0,say('Добавь','Қос'))
            chips.append(say('Другие напитки','Басқа сусындар'))
    if not chips and filtered and topic!='drinks':
        chips=[_label(s,topic),say('Все напитки','Барлық сусындар')]
    if not chips:
        chips=[say('Все напитки','Барлық сусындар')]
    bot._guide_buttons(s,*chips)
    return msg


def _plain_clause(bot,item,head):
    """Reject unrecognized modifiers, even if the base name matches a substring."""
    title=bot.menu.names[item.id]
    short=re.sub(r'^(?:ролл|пицца|салат|суп|торт|пирожное) ','',title)
    rest=re.sub(r'\b(?:'+re.escape(title)+'|'+re.escape(short)+r')\b',' ',clean(head),count=1)
    allowed=ACTION+r'|из|у|в|а|и|а из|мне|маган|пожалуйста|жане|сосын|ал|еще|плюс|бир|еки|уш|один|одну|два|две|три|порци\w*|дана|\d{1,2}(?:еу|ау|шт)?'
    return not re.sub(r'\b(?:'+allowed+r')\b','',rest).strip()


def _single_food(bot,s,brand,q,raw):
    if not brand or not word(q,ACTION) or '?' in raw:
        return None
    matches=[i for i in bot.menu.exact(q,brand=brand) if 'drinks' not in bot.menu.kind[i.id]]
    if len(matches)==1 and _plain_clause(bot,matches[0],q):
        return bot._guide_add(s,matches[0],qty_for(q,s.people),q,raw)
    return None


def _food_part(bot,s,brand,q,topic,raw,budget):
    """Only an explicit, unambiguous food clause can change the basket."""
    starts=[m.start() for key in {topic,'drinks'} if (m:=RULES[key].search(q))]
    if not starts:
        return '', q
    head,tail=q[:min(starts)].strip(),q[min(starts):]
    if not head:
        return '',q
    items=[i for i in bot.menu.exact(head,brand=brand) if 'drinks' not in bot.menu.kind[i.id]]
    if not items:
        return '',q
    if len(items)!=1:
        return '',q
    item=items[0]
    verb=word(head,ACTION)
    if not (verb or word(head,r'цезарь|салат|сосын|жане|плюс|и|а')):
        return '',q
    possible=[i for i in bot.items if (not brand or i.restaurant==brand) and word(norm(i.name),'цезарь')]
    if word(head,'цезарь') and not word(head,'салат|пицца|ролл|креветками|курицей') and len(possible)>1:
        return s.say('Есть несколько вариантов «Цезаря». Уточните ресторан или вид блюда.',
                     '«Цезарь» атауымен бірнеше тағам бар. Мейрамхананы немесе тағам түрін нақтылаңыз.'),tail
    if not bot._guide_available(s,item):
        return card(item)+s.say('. К нужному времени приготовить не успеют. Не добавлял.',
                                 '. Қажетті уақытқа дайындап үлгермейді. Себетке қоспадым.'),tail
    if not verb or word(head,r'не|без|жок|емес|бар ма|есть ли|канша|сколько|цена|стоит|багасы|кроме|алмаймын') or re.search(r'\?.+\w',raw):
        return card(item)+'.',tail
    if not _plain_clause(bot,item,head):
        return s.say('Не удалось точно определить блюдо. В меню есть ','Тағамды дәл анықтай алмадым. Мәзірде ')+card(item)+s.say('. В корзину не добавлял.',' бар. Себетке қоспадым.'),tail
    if budget is not None:
        s.guide.limit=min((x for x in (s.guide.limit,budget) if x is not None))
    n=qty_for(head,s.people)
    return bot._guide_add(s,item,n,head,head,continue_drinks=True),tail


def drink_turn(bot,s,t,raw,budget,yes,no):
    """None delegates meal planning, checkout, or ordinary menu references."""
    g, say=s.guide,s.say
    brand,body=brand_parts(t)
    q=norm(body)
    active=g.active and g.topic in FAMILIES
    if t in RETURN or word(q,DECLINE) or word(q,r'доставка|жеткизу|самовывоз|алып кету|подтверждаю|растаймын'):
        return None
    if active and g.focus and re.fullmatch(r'ишинде не бар|курамы\w*|неден жасалган|что внутри|что в составе|состав',q):
        return bot._guide_detail(s,bot.byid[g.focus],composition=True)
    if active and g.missing_drink and g.focus and s.cart and t in yes and g.last_mode=='drink_miss':
        i=bot.byid[g.focus]
        if i.restaurant in bot.groups(s):
            return bot._guide_add(s,i,1,t,raw)
    if t in yes+no:
        return None
    topic=drink_type(q)
    search_all=word(q,ANYWHERE)
    other=word(q,ELSEWHERE)
    more=alternative(q) or word(q,MORE)
    if active and not topic and not brand and g.pool and re.fullmatch(r'(?:а |ал )?(?:ен арзан\w*|сам\w* дешев\w*)(?: (?:кайсы\w*|какой|берши|корсет|покажи|дайте))?',q):
        available=[bot.byid[k] for k in g.pool if bot._guide_available(s,bot.byid[k])]
        if available:
            item=min(available,key=lambda i:(i.price,i.id))
            if word(q,ACTION) and '?' not in raw:
                return bot._guide_add(s,item,1,t,raw)
            return bot._guide_detail(s,item,price_only=True)
    if active and search_all and not topic and not topic_for(clean(q)):
        topic=g.missing_drink or g.topic
    if active and more and g.pool and g.topic==topic=='drinks' and not brand and not other and not budget:
        return _page(bot,s)
    if active and other and not topic:
        if not g.missing_drink:
            return None
        topic=g.missing_drink
        search_all=True
    if active and not topic and brand and q in ('','а','а в','ше','ал','ал ше','бар ма','там','в'):
        topic=g.missing_drink or g.topic
    if active and not topic and more and not brand and not topic_for(clean(q)) and not word(q,MEAL):
        if g.pool and g.last_mode=='list':
            return _page(bot,s)
        if g.missing_drink:
            topic='drinks'
    if active and not topic and q in ('сначала','басынан') and g.pool:
        g.offset=0
        return _page(bot,s)
    flavors=[expr for pat,expr in FLAVORS.items() if word(q,pat)]
    if active and not topic and flavors and topic_for(clean(q)) in ('','chocolate') and not word(q,MEAL):
        if word(q,r'орео\w*|oreo|единорог\w*'):
            topic='cocktail'
        elif word(q,r'сникерс\w*|snickers|карамелька|ягодный твист'):
            topic='milkshake'
        else:
            topic=g.topic
    if not topic:
        return _single_food(bot,s,brand,q,raw)
    browse=word(q,LIST)
    # Keep the existing plan and single-water quote paths, including their budget checks.
    if word(q,MEAL) or (topic=='drinks' and word(q,r'с напитк\w*|сусынмен\w*|сушня\w*|адамга|на двоих|на троих') and not browse):
        return None
    if topic=='drinks' and not browse and not active and ((budget and s.stage=='budget') or word(q,r'нужен|керек|добавь|кос|ишким|сушня\w*')):
        return None
    if not active and not browse and topic in ('water','cola','juice','tea','coffee','ayran','lemonade') and (s.cart or s.options or topic=='water') and not word(q,'цезарь|сосын'):
        return None
    if word(q,r'без молок\w*|без сахар\w*|сутсиз|кантсыз|орех\w*|жангак\w*|аллерг\w*'):
        return None
    if topic in ('tea','coffee') and word(q,r'сладости|торт\w*|десерт\w*|к чаю|к кофе'):
        return None
    if active and references(q) and not browse and not budget and not brand and word(q,r'подробнее|толыгырак|сравни\w*|салыстыр\w*'):
        return None
    venue=brand
    groups=list(bot.groups(s))
    if not venue and not (search_all or other):
        if active and g.venue:
            venue=g.venue
        elif len(groups)==1:
            venue=groups[0]
        elif s.requested_rest:
            venue=s.requested_rest
        elif s.quote and len(s.options)==1:
            venue=s.options[0][0]
    # A food name before a drink is resolved against the selected restaurant.
    food,query=_food_part(bot,s,venue,q,topic,raw,budget)
    if not food and topic_for(clean(q)) not in ('','drinks','tea','coffee','lemonade','chocolate') and not (topic in SPECIAL and word(q,r'цезарь')):
        return None
    if food:
        venue=venue or s.restaurant
        flavors=[expr for pat,expr in FLAVORS.items() if word(query,pat)]
    wanted=word(query,ACTION) and not word(query,LIST+r'|бар ма|барма|есть ли|како\w*|сколько|канша|багасы') and '?' not in raw
    cap=budget or (g.limit if active else None)
    if word(q,r'\d+ *(?:мл|гр|литр\w*)') and not word(q,r'бюджет|до|тг|тенге'):
        cap=g.limit if active else None
    new=Guide(active=True,topic=topic,venue=venue or '',limit=cap)
    if word(query,r'без остр\w*|ащы емес'):
        new.attrs=('mild',)
    pool=bot._matching(s,new,bot.menu.tags.get(topic,()),topic)
    gas=gas_type(query)
    if gas and topic=='water':
        pool=[i for i in pool if fits_drink(i,'water',gas)]
    if flavors:
        pool=[i for i in pool if all(re.search(p,bot.menu.text[i.id]) for p in flavors)]
    known=[i for i in pool if not venue or i.restaurant==venue]
    if other and active and g.venue and not brand:
        known=[i for i in known if i.restaurant!=g.venue]
    if more and active and g.missing_drink and topic=='drinks' and not other and venue==g.venue:
        new.missing_drink=g.missing_drink
        if g.focus:
            known=[i for i in known if i.id!=g.focus]
    bot.popular[_label(s,topic)]+=1
    limit=_local_budget(bot,s,cap)
    notice=food
    s.guide=new
    if not known:
        msg=_missing(bot,s,topic,venue,pool,limit,bool(flavors))
        return '\n'.join(filter(None,[notice,msg]))
    now=[i for i in known if bot._guide_available(s,i)]
    new.readonly=not now
    rows=now or known
    if limit is not None:
        affordable=[i for i in rows if i.price<=limit]
        if not affordable:
            lowest=min(rows,key=lambda i:i.price)
            bot._guide_buttons(s,say('Все напитки','Барлық сусындар'))
            msg=say('В пределах бюджета подходящих напитков нет. Самый доступный вариант — ',
                    'Бюджетке сай сусын табылмады. Ең арзан нұсқа — ')+card(lowest)+'.'
            return '\n'.join(filter(None,[notice,msg]))
        rows=affordable
    if s.cart and all(i.restaurant not in bot.groups(s) for i in rows):
        notice+='\n'+say('Это меню другого заведения. Ваша корзина сохранена.',
                          'Бұл басқа мейрамхананың мәзірі. Себетіңіз өзгерген жоқ.')
    if not food and len(rows)==1 and word(query,DETAIL):
        return bot._guide_detail(s,rows[0],composition=True)
    if wanted and len(rows)==1 and not food and (not active or not references(q)):
        return bot._guide_add(s,rows[0],qty_for(query,s.people),t,raw)
    if word(query,LOW):
        rows=sorted(rows,key=lambda i:(i.price,i.id))
    else:
        rows=_varied(rows,topic)
    new.pool=tuple(i.id for i in rows)
    if word(query,TASTE+'|'+COMPARE) and not browse and not food and len(rows)>1:
        return bot._guide_compare(s,rows)
    return _page(bot,s,notice.strip())
