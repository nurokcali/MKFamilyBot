"""Order control and read-only restaurant questions, shared by web and WhatsApp."""
from __future__ import annotations

import re

from brands import brand_parts
from catalog import REST, norm
from menu_index import clean, topic_for, word
import schedule_rules as timing


def _one_edit(a, b):
    """Allow one inserted, dropped, replaced or transposed character."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = next((i for i in range(len(a)) if a[i] != b[i]), len(a))
    if len(a) < len(b):
        return a[i:] == b[i+1:]
    return (a[i+1:] == b[i+1:] or
            (a[i:i+2] == b[i:i+2][::-1] and a[i+2:] == b[i+2:]))


# Destructive commands have a small, separate grammar. Never fuzzy-match a
# lone verb, a confirmation, a number or any part of a product name.
START = {
    'сброс', 'сбросить', 'сбросить заказ', 'отмена', 'reset', 'бас тарту',
    'начать заново', 'начни заново', 'начнем заново', 'заново', 'начнем сначала',
    'начать сначала', 'начни сначала', 'все сначала', 'кайта бастау',
    'кайта бастайык', 'басынан бастайык', 'жанадан бастайык', 'new order',
}
PREFIX = {'давай','давайте','хочу','я','начни','начните','начать','начнем',
          'создай','создайте','создать','сделать','сделай','оформить','оформи',
          'оформим','можно','мне','пожалуйста','теперь','а','да','ок','ну',
          'привет','здравствуйте','маган','бизге','енди','салем'}
SUFFIX = {'пожалуйста','начать','создать','оформить','жасау','жасайык','беру',
          'берейин','бастау','бастайык','басташы','керек','бастап','берш','берши','бастаныз','бастанызшы'}


def _pair(a, b):
    new = a in ('нов', 'новы', 'новый', 'новыйй', 'новыи', 'новий', 'жана', 'жанаа')
    order = b in ('заказ', 'тапсырыс')
    return ((new and order) or
            (order and ((a.startswith('но') and _one_edit(a,'новый')) or
                        (a.startswith('жа') and len(a)>=4 and _one_edit(a,'жана')))) or
            (new and ((b.startswith('за') and _one_edit(b,'заказ')) or
                      (b.startswith('тап') and _one_edit(b,'тапсырыс')))))


def _start_match(t):
    parts = t.split()
    for i, part in enumerate(parts):
        if part in ('новыйзаказ', 'новййзаказ', 'жанатапсырыс'):
            return i, i+1
        if i+1 < len(parts) and _pair(part, parts[i+1]):
            return i, i+2
    return None


def new_order(raw, t):
    """Return (action, optional fresh request), without ever mutating a session."""
    if t in ('не начинай заново','не надо заново','не сбрасывай заказ','не отменяй заказ','не сбрасывай','не отменяй','кайта бастама'):
        return 'keep',''
    simple = re.sub(r'^(?:(?:давай|давайте|пожалуйста) )+', '', t).removesuffix(' пожалуйста')
    if simple in START:
        return ('help','') if '?' in raw else ('reset', '')
    match = _start_match(t)
    if not match:
        return '', ''
    i, end = match
    parts = t.split()
    if word(t, r'не|нет|керек емес|емес|бастама\w*|жок|калды\w*|отмени\w*'):
        return 'keep', ''
    if not set(parts[:i]) <= PREFIX:
        return 'help', ''
    if set(parts[end:]) <= SUFFIX and '?' not in raw:
        return 'reset', ''
    # A colon or comma separates a deliberate restart and a new meal request.
    for sep in re.finditer(r'[,;:—\n]', raw):
        head, tail = norm(raw[:sep.start()]), raw[sep.end():].strip()
        if head == ' '.join(parts[:end]) and tail and '?' not in raw[:sep.start()]:
            if word(norm(tail),r'отмен\w*|сохрани\w*|остав\w*|подожд\w*|стоп|не надо|погоди\w*'):
                return 'keep', ''
            return 'reset', tail
    return 'help', ''


VENUE_WORDS = ('заведение заведения заведений заведениях заведении заведению '
               'ресторан рестораны ресторанов ресторанах ресторана ресторане '
               'филиал филиалы филиалов филиалах магазин магазины магазинов кафе кафешки '
               'мейрамхана мейрамханалар мейрамханалары дамхана дамханалар '
               'ресторандар орындар точки точек точках заведениям ресторанчики ресторанам кофейни restaurants').split()
ADDRESS_WORDS = 'адрес адреса адресам адресов адресу локация локации мекенжай мекенжайлар'.split()


def _label(w):
    if w.startswith(('мекенжай', 'адрес')) or w in ADDRESS_WORDS:
        return 'address'
    if w.startswith(('мейрамхан', 'мейрамкан', 'дамхана', 'ресторандар', 'кафелер',
                     'заведени', 'филиалдар', 'дукендер', 'орындар')) or w in VENUE_WORDS:
        return 'venue'
    if 4 <= len(w) <= 16 and w.isalpha():
        for kind, words in (('address', ADDRESS_WORDS), ('venue', VENUE_WORDS)):
            if any(len(ref) >= 5 and w[:1] == ref[:1] and _one_edit(w, ref) for ref in words):
                return kind
    return ''


ORDINAL = ('перв|биринш','втор|екинш','трет|ушинш','четверт|тортинш',
           'пят|бесинш','шест|алтынш','седьм|жетинш','восьм|сегизинш')


def _number(t):
    if re.fullmatch(r'(?:а )?(?:у |про |номер |у номера )?[1-9](?: го| й| ши| шi)?', t):
        return int(re.search('[1-9]', t)[0])
    for i, stems in enumerate(ORDINAL, 1):
        if word(t, '(?:'+stems+r')\w*'):
            return i
    return None


def _clock(m):
    return f'{m // 60:02d}:{m % 60:02d}'


def _context(bot, s):
    g = s.guide
    ids = (g.focus,) if g.focus else g.rows or bot._base_items(s)
    names = tuple(dict.fromkeys(bot.byid[k].restaurant for k in ids))
    if names:
        return names
    name = g.venue or s.restaurant or s.requested_rest
    return (name,) if name in REST else ()


def _buttons(s, kind):
    say = s.say
    buttons = []
    if len(s.guide.directory[1]) == 1 and s.stage != 'done':
        name = s.guide.directory[1][0]
        buttons.append(say('Меню '+name, name+' мәзірі'))
    if kind != 'list':
        buttons.append(say('Все заведения','Барлық мейрамханалар'))
    if kind == 'list':
        buttons.append(say('Адреса','Мекенжайлар'))
        buttons.append(say('Часы работы','Жұмыс уақыты'))
    if kind in ('open','closed') and not s.guide.directory[1]:
        buttons.append(say('Часы работы','Жұмыс уақыты'))
    if kind != 'open':
        buttons.append(say('Что открыто сейчас?','Қазір не ашық?'))
    if s.stage != 'done' and (s.cart or s.options or s.stage != 'intake'):
        buttons.append(say('К заказу','Тапсырысқа оралу'))
    elif s.stage == 'done':
        buttons.append(say('Новый заказ','Жаңа тапсырыс'))
    else:
        buttons.append(say('Какие есть роллы?','Қандай роллдар бар?'))
    s.quick_replies = buttons


def _display(s, now, names, kind, keruen=False):
    say = s.say
    ready = timing.earliest(now)
    lines = []
    if kind == 'list':
        count = sum(len(REST[n].locations) for n in names)
        if len(names) == len(REST):
            lines.append(say(f'В MK Family {len(names)} заведений. Всего {count} точек в Актобе.',
                             f'Ақтөбеде MK Family желісінің {len(names)} мейрамханасы мен кафесі бар. Барлығы {count} филиал.'))
        else:
            lines.append(say('Заведения в Keruen City' if keruen else 'Вот что есть в нашей сети.',
                             'Keruen City орталығында' if keruen else 'Біздің желіде'))
    elif kind == 'closed':
        if not names:
            return say('Сейчас все заведения открыты.', 'Қазір барлық мейрамхана ашық.')
        lines.append(say(f'В Актобе {now:%H:%M}. Сейчас закрыты',f'Ақтөбеде қазір {now:%H:%M}. Жабық орындар'))
    elif kind == 'open':
        if not names:
            return say('Сейчас все заведения закрыты. Могу показать часы работы.',
                       'Қазір барлық мейрамхана жабық. Жұмыс кестесін көрсете аламын.')
        lines.append(say(f'Сейчас в Актобе {now:%H:%M}. Открыты',f'Ақтөбеде қазір {now:%H:%M}. Ашық орындар'))
    elif len(names) > 1:
        lines.append(say('Адреса и часы работы в Актобе','Ақтөбедегі мекенжайлар мен жұмыс уақыты'))
    for j, name in enumerate(names, 1):
        r = REST[name]
        label = f'{j}. {name}' if len(names) > 1 or kind == 'list' else name
        opened = r.available(now)
        status = say('открыто','ашық') if opened else say('закрыто','жабық')
        if opened and not r.available(now, ready):
            status = say('открыто, заказ до закрытия не успеет', 'ашық, бірақ тапсырыс жабылғанша дайын болмайды')
        if kind == 'list':
            lines.append(label+' — '+say(r.cuisine, r.cuisine_kk)+' · '+status)
        else:
            if len(r.locations) == 1:
                lines.append(label+' · '+status)
            else:
                lines.append(label)
            for loc, a, b in r.locations:
                line = f'{loc} · {_clock(a)}–{_clock(b)}'
                if len(r.locations) > 1:
                    branch = r.branch_status((loc,a,b), now, ready)
                    if not branch[0]:
                        line += say(' · закрыто',' · жабық')
                    elif not branch[1]:
                        line += say(' · открыто, заказ до закрытия не успеет',' · ашық, тапсырысқа уақыт жетпейді')
                    else:
                        line += say(' · открыто',' · ашық')
                lines.append(line)
    if kind == 'list':
        lines.append(say('Напишите название или номер, чтобы узнать адрес и часы работы.',
                         'Мекенжайы мен жұмыс уақытын білу үшін атауын немесе нөмірін жазыңыз.'))
    return '\n'.join(lines)


def directory_turn(bot, s, t, back, yes, no):
    """Handle a directory turn before checkout. Fall through for meal and delivery requests."""
    g, say = s.guide, s.say
    prev, shown, index = g.directory or ('', (), ())
    g.directory = ()
    if prev and t in back:
        return bot._guide_return(s)
    if prev and t in yes + no:
        # A bare 'yes' after an information page cannot confirm a pending payment.
        if s.stage != 'done' and (s.cart or s.options or s.stage != 'intake'):
            return bot._guide_return(s)
        if t in yes and not shown:
            t = 'все заведения'
        elif t in yes and prev == 'list':
            t = 'адреса'
        else:
            s.quick_replies = [say('Все заведения','Барлық мейрамханалар'),say('Новый заказ','Жаңа тапсырыс')]
            return say('Могу показать адрес по названию или помочь с выбором блюда.',
                       'Атауы бойынша мекенжайын көрсетемін немесе тағам таңдауға көмектесемін.')
    if word(t, r'достав\w*|жеткиз\w*|курьер\w*|demo|мой адрес|на адрес|менин мекенжай\w*|улица|ул|квартира|кв|дом|подъезд|аллер\w*'):
        return None
    if word(t,r'по адресу') and not word(t,r'вас|вы|ваш\w*|ресторан\w*|заведени\w*'):
        return None
    brand, rest = brand_parts(t)
    q = re.sub(r'\s+', ' ', rest.replace('мекен жай', 'мекенжай')).strip()
    # Resolve "а что там есть?" against a single visible restaurant. Avoid
    # changing the restaurant of an order that is already being assembled.
    menu_request = re.fullmatch(
        r'(?:а |ал )?(?:(?:покажи\w* |можно |пришли\w* |скинь\w* )?(?:меню|маз[иы]р\w*)(?: ресторана| кафе| заведения| у| в| корсет\w*)?|'
        r'что (?:там |у них |у вас |в )?есть(?: в| у| там)?|что там|какие (?:там |есть )?блюда(?: там| есть| в ресторане| в)?|'
        r'что (?:там )?посовет\w*|онда не бар|не бар|кандай тагамдар бар)', q)
    if s.stage != 'done' and menu_request and (brand or prev or
            (not g.active and q in ('что у вас есть','какие блюда есть','какие блюда в ресторане','какие блюда есть в ресторане'))):
        focus = brand or (shown[0] if len(shown) == 1 else None)
        if focus:
            return bot._browse_venue(s, focus)
        t = q = 'все заведения'
    labels = {_label(w) for w in q.split()}
    cuisines = word(q, r'какие (?:у вас )?(?:есть )?кухни|какая (?:у вас )?кухня|кухни какие|кандай асхана\w*|кандай ас уй\w*|кухня какая')
    venue = ('venue' in labels or cuisines or
             word(q,r'куда (?:можно )?сходить|где (?:можно )?поесть|какие места|список мест|рестики|кандай жерлер\w*|кай жерлер\w*|какие у вас (?:есть )?бренды') or
             (brand and (re.fullmatch(r'(?:а )?(?:расскажи\w* (?:про|о)|что за|что такое|деген не)',q) or q in ('у вас есть','есть ли у вас','есть','бар ма'))))
    address = ('address' in labels or
               word(q,r'где (?:же )?(?:это |вы |вы все |он[аи]? |они |у вас )?(?:наход\w*|распол\w*|забрать|самовывоз|стоите)|как (?:вас |туда |до вас |к вам |мне до вас |мне к вам )?(?:найти|проехать|доехать|добраться)|кайда (?:орналас\w*|турсыз\w*)|кайдан алып кет\w*|кай жердес\w*|на какой улице|скиньте гео|геолокаци\w*|локаци\w*|местоположени\w*') or
               q in ('где вы','вы где','где это','а где это','вы где находитесь','где вас искать','где забрать заказ','кайда','ол кайда','кай жерде','сиздер кайда','сиздер кай жердесиздер') or
               ((brand or venue) and word(q,r'где|кайда|кай жерде|находится|орналас\w*')))
    hours = word(q, r'до скольки|со скольки|когда (?:вы )?работа\w*|график\w*|режим работ\w*|час[ыа] работ\w*|расписани\w*|во сколько (?:вы )?(?:открыт\w*|закрыт\w*)|открывае\w*|закрывае\w*|жумыс (?:уакыт\w*|кесте\w*)|нешеге дейин|нешеден|каншага дейин|ашыла\w*|жабыла\w*|кашан (?:ашыл|жабыл)\w*')
    closed = word(q,r'закрыт(?:о|ы|а|ые|ый)?|жабык\w*|не работа(?:ют|ет)|не открыт\w*')
    live = (closed or word(q,r'открыт(?:о|ы|а|ые|ый)?|ашык\w*|жабык\w*|сейчас что работает|что доступно сейчас') or
            (word(q, r'работа(?:ет|ют|ете)|истей\w*') and
             (brand or venue or prev or word(q,r'сейчас|сегодня|вы|кто|что|казир'))))
    keruen = word(q,r'керуен\w*|керуэн\w*|keruen')
    if keruen and (venue or word(q, r'какие|что|кандай|не бар|а в|кто') or len(q.split()) <= 3):
        venue = True
    if not (address or hours or live) and word(q, r'друг\w*|баска\w*|озге\w*|кроме|во всех|в других'):
        return None
    if not (address or hours or live or keruen) and word(q, r'меню|маз[иы]р\w*|закаж\w*|хочу заказать|подбери\w*|ужин\w*|обед\w*|бюджет\w*|добав\w*|курам\w*|состав\w*|какие блюда|что есть в|что у вас есть в|не из'):
        return None
    # The visible restaurant indices are independent of the saved basket/dish indices.
    number = None
    if prev and index and not brand:
        if (address or hours or re.fullmatch(r'(?:а )?(?:у |про |номер )?(?:[0-9]\w*|(?:'+
                    '|'.join(ORDINAL)+r')\w*)(?: го| й| ши| ше)?',q)):
            number = _number(q)
            if number is None and re.fullmatch(r'\d', q):
                number = int(q)
            if number is None and (address or hours):
                ref = re.search(r'\b(\d)\b',q)
                if ref:
                    number = int(ref[1])
    if number is not None:
        if not 1 <= number <= len(index):
            g.directory = (prev, shown, index)
            _buttons(s, prev)
            return say(f'Уточните номер от 1 до {len(index)} или напишите название.',
                       f'1 мен {len(index)} арасындағы нөмірді немесе атауын жазыңыз.')
        brand, address = index[number-1], True
    if prev and brand and not cuisines and (q in ('а','а у','а в','а как у','у','ше','ал','ал ше','про') or
                            (not q and (prev == 'list' or not (s.cart or s.options)))):
        address = True
    if not (address or venue or live or hours):
        return None
    if not (address or hours or live or cuisines) and brand and not word(q, r'есть ли|есть у вас|у вас есть|есть|бар ма|расскажи\w*|про|что за|что такое|деген не'):
        return None

    topic = topic_for(clean(q))
    if topic and not (address or hours or live or cuisines):
        # "Какие роллы в ресторане?" is a menu question. "В каких ресторанах
        # есть роллы?" asks for the venues that carry that category.
        if not (venue and word(q,r'в каких|в каком|кай|кайсы|какие рестораны|какие заведения')) or word(q,r'без|со?|кроме|не|подешевле|дешевле|цен\w*|\d+\w*'):
            return None

    now = bot.clock()
    all_names = tuple(REST)
    general = word(q, r'все|всех|ваш\w*|у вас|барлык|барлыгы|сиздер\w*|по городу|в актобе|актобеде')
    many = word(q, r'заведени[яй]|заведениях|ресторан(?:ы|ов|ах)|филиал(?:ы|ов|ах)|точки|мейрамханалар\w*|ресторандар\w*')
    kind = 'hours' if hours else 'address' if address else 'open' if live and not brand else 'list'
    if kind == 'open' and closed:
        kind = 'closed'
    if brand and (live or address or hours):
        kind = 'hours' if hours or live else 'address'
    if brand:
        names = (brand,)
    elif cuisines and shown and not general:
        names = shown
    elif kind in ('list','open','closed') or general or many or keruen:
        names = all_names
    else:
        names = shown or _context(bot,s) or all_names
    if keruen:
        names = tuple(n for n in names if any('keruen' in norm(a) for a,_,_ in REST[n].locations))
    if topic and venue and not (hours or address or cuisines):
        allowed = {i.restaurant for i in bot.menu.tags.get(topic, ())}
        names = tuple(n for n in names if n in allowed)
    if kind == 'closed':
        names = tuple(n for n in names if not REST[n].available(now))
    if kind == 'open':
        names = tuple(n for n in names if REST[n].available(now))
    if not names and (keruen or topic):
        g.directory = (kind, (), ())
        _buttons(s, 'address')
        return say('В этом месте подходящих заведений по запросу не нашёл. Показать весь список?',
                   'Бұл сұрауға сай орын табылмады. Толық тізімді көрсетейін бе?')
    if len(names) > 1 or kind in ('list', 'open', 'closed'):
        index = names
    g.directory = (kind, names, index)
    _buttons(s, kind)
    return _display(s,now,names,kind,keruen)
