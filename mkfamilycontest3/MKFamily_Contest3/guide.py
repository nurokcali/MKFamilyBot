"""Menu conversation, independent of intake and checkout.

An informational turn changes only Guide, quick replies and aggregate counters.
A numbered dish in this view is not a numbered dinner in Session.options.
"""
from __future__ import annotations
from dataclasses import dataclass
import re
from brands import brand_parts
from catalog import REST, norm, money, delivery_cost
from menu_index import (MenuIndex, word, clean, topic_for, preferences, card, conflict,
                        is_mild, TOPIC_RE, ATTRS, MILD, HOT)
from recommendation import meatless_candidate
from dialogue import checkout
import schedule_rules as timing


@dataclass
class Guide:
    active:bool=False
    directory:tuple=()  # Last directory page. Never reuse dish numbers here.
    topic:str=''
    venue:str=''
    attrs:tuple=()
    limit:int|None=None
    people:int|None=None
    # Index numbers refer to the last customer-visible list. No raw messages are stored.
    rows:tuple=()
    focus:str=''
    prior:tuple=()
    pool:tuple=()
    offset:int=0
    unusual:bool=False
    readonly:bool=False
    skip_fish:bool=False
    check_elsewhere:bool=False
    venues_seen:tuple=()
    exhausted:int=0
    unclear:int=0
    pending_open:bool=False
    last_mode:str=''
    missing_drink:str=''  # Requested family when offering a local alternative


VARIETY=(r'вид\w*|разновидност\w*|ассортимент\w*|каки[ехм]\w*|какие нибудь|какой (?:выбор|ассортимент)'
         r'|что (?:у вас |там )?(?:есть|бывает|заказать|по|из)|покаж\w*|перечисл\w*|список|меню|быва[ею]\w*'
         r'|тур(?:и|лер|лери|лерин|леринын|лериныз|леры|ы|л[еи]р\w*)|кандай\w*|нелер|не бар|корсет\w*|маз[иы]р\w*')
EXISTS=r'есть|имеется|имеются|найдется|готовите|делаете|продаете|можно ли|бывают|бар(?:ма)?|бола ма|жасайсыз\w*'
TASTE=(r'како\w* (?:из них )?(?:выбер\w*|взят\w*|выбрат\w*|брать)|како\w* бы (?:ты|вы) (?:взя\w*|выбра\w*)|что брать|что взять|вкусн\w*|вкус|повкуснее|лучш\w*|что (?:брать|взять|выбрать|выберешь|нравится)|(?:по)?совету\w*|(?:по)?советуй\w*'
       r'|порекоменду\w*|рекоменду\w*|посовет\w*|топ|популярн\w*|хит\w*|мне понравится|любим\w*|что бы (?:ты|вы)\w*'
       r'|дамд[иы]\w*|кайсы\w*|не аласын|не алган|усын\w*|кенес\w*|жаксы\w*|тандайсын|тандайсыз')
COMPARE=r'сравн\w*|разниц\w*|отлич\w*|отличие|лучше|вкуснее|салыстыр\w*|айырмаш\w*|дамдирек|кашан да'
DETAIL=(r'что (?:такое|это|за|там|внутри|входит|в нем|в ней|у него|в составе|в этом|туда|из себя)|расскаж\w*|объясни\w*'
        r'|описани\w*|начинк\w*|состав\w*|содерж\w*|внутри|из чего|с чем|ингредиент\w*|подробн\w*|что за блюдо|почему|как (?:его |ее )?готов\w*'
        r'|деген (?:не|кандай)|ол не|не ол|бұл не|бул не|курамы\w*|неден\w*|не кiредi|не киреди|не кос\w*|ишинде\w*|айтып бер\w*|толыг\w*|толык\w*|неге|сипатта\w*')
ODD=r'неординарн\w*|необыч\w*|нестандарт\w*|особенн\w*|интересн\w*|удиви\w*|оригинальн\w*|экзот\w*|ерекше\w*|кызык\w*|озгеше\w*|тангалдыр\w*'
MORE=r'еще\w*|други[ех]\w*|другой|остальные|дальше|следующ\w*|альтернатив\w*|тагы|баска\w*|озге\w*|келеси\w*'
LOW=r'не дорог\w*|дешев\w*|подешев\w*|недорог\w*|бюджетн\w*|экономн\w*|арзан\w*|выгодн\w*'
PRICE=r'стоит|стоят|стоимость|цена|почем|сколько|за сколько|по чем|канша\w*|багасы\w*|неше тенге|по цене|дороже|самый дорогой'
WEIGHT=r'грамм\w*|порция|размер|вес\w*|сколько штук|шт|салмаг\w*|грам\w*|дана'
ADD=r'добав\w*|возьм\w*|беру|положи\w*|давай(?:те)?|закажу|выбираю|в корзину|заверни\w*|кос(?:шы|ыныз|ып|айык)?|себетке\w*|алам\w*|алай\w*|тандаймын|берши'
FISHFREE=r'без рыб\w*|не хочу рыб\w*|рыбу не (?:хочу|люблю|ем)|не люблю рыб\w*|балыксыз|балык жемей\w*'
CHECKOUT=r'доставка|доставки|доставить|курьер\w*|самовывоз\w*|заберу|жеткиз\w*|алып кет\w*|оплат\w*|толе\w*|demo|картамен|картой|налич\w*'
RETURN=('назад','вернись','к заказу','назад к заказу','к подборке','верни подборку','верни варианты',
        'верни заказ','обратно','продолжить заказ','артка','тапсырыска','тапсырыска оралу','кайта оралу')
NUMBER_WORDS=(r'перв\w*|биринш\w*',r'втор\w*|екинш\w*',r'трет\w*|ушинш\w*',
              r'четверт\w*|тортинш\w*',r'пят\w*|бесинш\w*',r'шест\w*|алтынш\w*')
# Display priority is for variety, never a claim about popularity. Prices are live catalog fields.
DISTINCTIVE=('MK182','MK480','MK298','MK569','MK077','MK549','MK679','MK524','MK301',
             'MK144','MK479','MK354','MK604','MK188','MK547','MK066','MK032','MK256','MK012')
PRIORITIES={
    'sushi': ('MK090','MK086','MK480','MK091','MK481','MK483','MK479','MK485','MK482'),
    'roll': ('MK090','MK086','MK480','MK483','MK671','MK481','MK479','MK085','MK092'),
    'doner': ('MK023','MK007','MK012','MK013','MK022'),
    'wrap': ('MK671','MK079','MK082','MK421'),
    'plov': ('MK301','MK302','MK445'),
    '':('MK086','MK301','MK671','MK298','MK033','MK445','MK479','MK679'),
}
LABELS={'roll':('Роллы','Роллдар'),'sushi':('Японские роллы','Жапон роллдары'),
        'doner':('Донеры','Дөнерлер'),'wrap':('Роллы из раздела закусок','Тіскебасар роллдар'),
        'pizza':('Пиццы и пиццеты','Пиццалар мен пиццеталар'),'burger':('Бургеры','Бургерлер'),
        'dessert':('Десерты','Десерттер'),'plov':('Плов','Палау'),'soup':('Супы','Сорпалар'),
        'salad':('Салаты','Салаттар'),'set':('Сеты роллов','Ролл жинақтары')}


def unique(seq):
    return list(dict.fromkeys(seq))


def references(t):
    refs=[]
    for n,pat in enumerate(NUMBER_WORDS,1):
        if word(t,pat):refs.append(n)
    # Numbers with a unit refer to a quantity, not to the index of a dish.
    for m in re.finditer(r'\b(\d{1,2})(?:\s*(?:й|ш[иы]\w*))?\b(?!\s*(?:шт|порц|грам|дана|адам|чел|к\b|тенге|тг|киси))',t):
        refs.append(int(m[1]))
    return unique(refs)


def count_for_order(t):
    m=re.search(r'\b(\d+)\s*(?:порц\w*|шт\w*|дана\w*)\b',t)
    if m:return int(m[1])
    if word(t,r'две|два|еки|екеу\w*'):return 2
    if word(t,r'три|уш|ушеу\w*'):return 3
    return 1


def no_such_detail(s):
    return s.say('Не нашёл в меню точного совпадения. Как блюдо написано в меню?',
                 'Мәзірден дәл осындай тағам таппадым. Атауы қалай жазылады?')


def ingredient_problem(s,i):
    issue=conflict(i)
    if not issue:return ''
    if issue=='pasta':
        return s.say('В названии указано «Кефте», но описание относится к «Альфредо». Состав нужно уточнить у оператора.', 'Атауы «Кефте», сипаттамасы «Альфредо» туралы. Құрамын оператордан нақтылау керек.')
    if issue=='beef':
        return s.say('В названии — курица, а в описании — говядина. Какое мясо внутри, нужно уточнить у оператора.',
                     'Атауында тауық, ал сипаттамасында сиыр еті жазылған. Қай ет екенін оператордан нақтылау керек.')
    return s.say('В названии есть «Чикен», а описание перечисляет краб-крем, огурец и соус. Состав нужно уточнить у оператора.',
                 'Атауында «Чикен» деп жазылған, ал сипаттамада краб-крем, қияр және тұздық бар. Құрамын оператордан нақтылау керек.')


def warning(s,i,explicit=False):
    if norm(i.spicy)=='острое':return s.say('По меню острое.','Мәзірде ащы деп көрсетілген.')
    if re.search('перец|перц|перч',norm(i.spicy_note)):
        return s.say('К блюду подают острый перец.','Жанына ащы бұрыш беріледі.')
    if not is_mild(i):
        return s.say('Остроту лучше уточнить у кухни.','Ащылығын асханадан нақтылаған дұрыс.')
    if explicit:return s.say('По описанию неострое. Кухня это отдельно не подтверждала.',
                             'Мәзірде ащы емес деп көрсетілген. Асхана мұны бөлек растаған жоқ.')
    return ''


class MenuGuide:
    """A side conversation. Checkout fields are touched only by an explicit choice."""

    def _browse_venue(self, s, venue):
        """The guest explicitly asked for this venue's menu, not a meal plan."""
        old = s.guide
        g = Guide(active=True, venue=venue, limit=old.limit, skip_fish=old.skip_fish,
                  attrs=tuple(a for a in old.attrs if a == 'mild'))
        pool = self._matching(s, g, self.items, '', venue)
        cap = min((b for b in (g.limit, s.budget) if b is not None), default=None)
        if cap is not None:
            pool = [i for i in pool if i.price <= cap]
        if not pool:
            return self._guide_miss(s, '', s.say(
                f'В {venue} с вашими условиями ничего не нашёл. Показать другие заведения?',
                f'{venue} мәзірінен шарттарыңызға сай тағам табылмады. Басқа орындарды көрсетейін бе?'))
        s.guide = g
        g.readonly = not self._guide_available(s, pool[0])
        ranked = self._rank_guide(s, pool)
        # Present a few different categories before showing the full list.
        first = {}
        for item in ranked:
            if not item.accessory and item.category not in ('Соусы','Гарнир','Гарниры','Хлеб'):
                first.setdefault(item.category, item)
        lead = list(first.values())
        used = {i.id for i in lead}
        return self._guide_list(s, lead + [i for i in ranked if i.id not in used])

    def _guide_available(self,s,i):
        now=self.clock()
        ready=timing.earliest(now)
        at=max(ready,s.requested_at) if s.requested_at else ready
        if s.method=='delivery' or s.pending.get('method')=='доставка':
            return timing.delivery_window(now,at,[i.restaurant])
        return bool(REST[i.restaurant].available(now,at))

    def _base_items(self,s):
        if s.cart:return list(s.cart)
        if s.options:return unique(k for _,basket in s.options for k in basket if 'drinks' not in self.menu.kind[k])
        return sorted(s.preview_ids)

    def _guide_return(self,s):
        s.guide=Guide()
        if s.options and s.stage=='proposal':
            lines=[s.say('Вот сохранённые варианты.','Алдыңғы нұсқалар осында.')]
            for j,(venue,basket) in enumerate(s.options,1):
                lines.append(f'{j}. {venue} · {money(self.group_total(basket))}\n'+self.lines(basket))
            return '\n\n'.join(lines)
        if s.cart:
            msg=self.lines(s.cart)+'\n'+s.say('Сумма блюд — ','Тағамдар сомасы — ')+money(self.total(s))+'.'
            if s.extra:return msg+'\n'+self._offer(s,s.extra,False)
            if s.stage=='upsell' and s.upsell_id:
                return msg+'\n'+s.say('Добавить ', 'Себетке қосайын ба? ')+card(self.byid[s.upsell_id])+'?'
            return self._resume(s,msg) if s.stage!='confirm' else self._summary(s)
        if s.stage=='budget' and s.people:
            return s.say(f'Возвращаемся к заказу на {s.people} чел. Можете назвать сумму или сразу выбрать блюдо.',
                         f'{s.people} адамға тапсырысқа оралдық. Соманы немесе қалаған тағамыңызды жаза аласыз.')
        return s.say('Что подобрать? Можно просто назвать блюдо.','Не таңдаймыз? Тағамның атын жазсаңыз болады.')

    def _guide_buttons(self,s,*labels):
        g=s.guide
        g.active=True
        chips=list(labels)
        if s.cart or s.options:chips.append(s.say('К заказу','Тапсырысқа оралу'))
        s.quick_replies=unique(chips) or [s.say('Что посоветуешь?','Не ұсынасың?')]

    def _guide_miss(self,s,topic,reason='',name=''):
        limit=s.guide.limit
        key=topic or 'Свободный вопрос'
        self.missing[key]+=1
        s.guide=Guide(active=True,topic=topic,last_mode='missing',limit=limit,skip_fish=s.guide.skip_fish,
                      attrs=tuple(a for a in s.guide.attrs if a=='mild'))
        self._guide_buttons(s,s.say('Покажи виды','Түрлерін көрсет') if topic else s.say('Что необычного?','Ерекше не бар?'))
        where=' '+name if name else ''
        text=reason or s.say('В меню'+where+' такого не нашёл.', 'Мәзірден мұндай тағам таппадым.')
        if not topic or s.veg_count or s.guide.skip_fish or s.cart:return text
        cap=min((b for b in (limit,s.budget) if b is not None),default=None)
        pool=self._matching(s,s.guide,self.menu.tags.get(topic,()),topic)
        choices=[i for i in pool if self._guide_available(s,i) and (cap is None or i.price<=cap) and i.restaurant not in s.excluded]
        if choices:
            best=min(choices,key=lambda i:(i.restaurant!=name,i.price,i.id))
            text=text.split(" Могу показать")[0].split(" Басқа түрлерін")[0]
            text+="\n"+s.say("Другой вариант — ","Басқа нұсқа — ")+card(best)
            s.guide.rows=(best.id,)
        return text

    def _definition_turn(self,s,items,t):
        """Preserve the original basket. Show the size as well as the price of each variant."""
        g=s.guide
        previous=list(g.rows) if g.active else self._base_items(s)
        allowed=[i for i in items if i.restaurant not in s.blocked]
        if not allowed:
            return self._guide_miss(s,'',s.say('Этот ресторан вы исключили из поиска.','Бұл мейрамхананы іздеуден алып тастадыңыз.'))
        matched=[i for i in allowed if i.id in previous]
        if len(matched)==1 and len({i.restaurant for i in allowed})>1:allowed=matched
        allowed.sort(key=lambda i:(not self._guide_available(s,i),i.price))
        kind=self.menu.kind[allowed[0].id]
        topic=g.topic if g.topic in kind else next((k for k in ('wrap','sushi','doner','pizza','burger','plov','dessert','soup','salad','drinks') if k in kind),next(iter(sorted(kind)),''))
        if topic!=g.topic:g.venues_seen=();g.exhausted=0;g.attrs=();g.venue='';g.pool=();g.skip_fish=False
        g.topic=topic
        self.popular[allowed[0].name[:80]]+=1
        if len(allowed)==1:
            return self._guide_detail(s,allowed[0],composition=word(t,r'состав\w*|курамы\w*|что внутри|что входит'))
        g.rows=tuple(i.id for i in allowed[:5]);g.focus='';g.last_mode='list'
        g.readonly=not any(self._guide_available(s,i) for i in allowed)
        g.pool=tuple(i.id for i in allowed);g.offset=len(g.rows)
        lines=[s.say('Под этим названием есть несколько позиций.','Мәзірде осы атаумен бірнеше нұсқа бар.')]
        for j,i in enumerate(allowed[:5],1):
            detail=ingredient_problem(s,i) or self.menu.note(i,s.language)+'.'
            if not self._guide_available(s,i):
                detail+=s.say(' Сейчас недоступно для заказа.',' Қазір тапсырыс беру мүмкін емес.')
            lines.append(f'{j}. {card(i,True)}\n{detail}')
        labels=[s.say('Подробнее 1','Толығырақ 1'),s.say('Подробнее 2','Толығырақ 2')]
        if g.offset<len(g.pool):labels.append(s.say('Покажи ещё','Тағы көрсет'))
        self._guide_buttons(s,*labels)
        return '\n\n'.join(lines)

    def _guide_detail(self,s,i,spice=False,composition=False,price_only=False):
        g=s.guide
        prior=g.rows or tuple(self._base_items(s))
        if i.id not in prior:
            g.prior=prior
            g.rows=(i.id,)
        if not g.rows:g.rows=(i.id,)
        g.focus=i.id;g.last_mode='detail'
        g.readonly=not self._guide_available(s,i)
        info=[card(i,True)]
        issue=ingredient_problem(s,i)
        if issue:
            info.append(issue)
            self._guide_buttons(s,s.say('Другие виды','Басқа түрлері'),s.say('Оператор','Оператор'))
            return '\n'.join(info)
        if not price_only:
            desc=self.menu.note(i,s.language,long=True)
            if composition:
                original=' '.join((i.composition or i.description).split())
                if original and s.language=='ru':
                    desc=re.sub(r'\s*,\s*',', ',original).rstrip('.')
                if original and s.language=='kk' and i.id in self.menu.notes and i.id not in ('MK671','MK036') and 'drinks' not in self.menu.kind[i.id]:
                    desc+='. Мәзірдегі толық мәтін — «'+original.rstrip('.')+'»'
            info.append(desc.rstrip('.')+'.')
            if i.id=='MK671' and i.id in self.menu.notes and not composition:
                info.append(s.say('В меню это блюдо находится в разделе «Закуски».',
                                  'Мәзірде бұл тағам «Закуски» бөлімінде тұр.'))
            note=warning(s,i,spice)
            if note:info.append(note)
            if composition:
                info.append(s.say('Это описание из меню. Полный состав и аллергены уточняет оператор.',
                                  'Бұл мәзірдегі сипаттама. Толық құрамы мен аллергендерді оператор нақтылайды.'))
        if g.readonly:
            info.append(s.say('Сейчас этот ресторан закрыт или не успеет за 60 минут. Цена для справки.',
                              'Мейрамхана қазір жабық немесе 60 минутта дайындап үлгермейді. Баға тек анықтама үшін.'))
        elif (g.people or s.people or 1)>1 and (not s.cart or price_only):
            n=g.people or s.people
            cost=n*i.price
            msg=s.say(f'{n} порц. — {money(cost)}.',f'{n} порция — {money(cost)}.')
            cap=min((b for b in (s.budget,g.limit) if b is not None),default=None)
            if cap is not None and cost>cap:
                msg+=s.say(f' Выше бюджета на {money(cost-cap)}.',f' Бюджеттен {money(cost-cap)} асып кетеді.')
            info.append(msg)
        chips=[] if g.readonly else [s.say('Добавь одну порцию','Бір порция қос')]
        if i.id=='MK671':chips.append(s.say('Японские роллы','Жапон роллдары'))
        if not composition:chips.append(s.say('Что внутри?','Ішінде не бар?'))
        chips.append(s.say('Какой вкуснее?','Қайсысы дәмдірек?'))
        self._guide_buttons(s,*chips)
        return '\n'.join(info)

    def _guide_add(self,s,i,n,t,raw,*,continue_drinks=False):
        say=s.say
        if not 1<=n<=50:return say('Выберите от 1 до 50 порций.','1-ден 50-ге дейін порция таңдаңыз.')
        reason=ingredient_problem(s,i)
        if reason:return reason
        if i.restaurant in s.blocked or not self._guide_available(s,i):
            return say('Сейчас эту позицию добавить не получится. Заказ сохранён.',
                       'Бұл тағамды қазір қосу мүмкін емес. Тапсырыс сақталды.')
        if (s.restriction=='nonspicy' and not is_mild(i)) or (s.veg_count and not meatless_candidate(i)):
            return say('С учётом ваших ограничений состав нужно уточнить. Корзину не менял.',
                       'Шектеулеріңізді ескерсек, құрамын нақтылау керек. Себет өзгерген жоқ.')
        groups=self.groups(s)
        if groups and i.restaurant not in groups:
            return say(f'Это блюдо из {i.restaurant}. Для другого ресторана доставка считается отдельно. Корзину оставил без изменений.',
                       f'Бұл тағам {i.restaurant} мәзірінен. Басқа мейрамханадан жеткізу бөлек есептеледі. Себетті өзгертпедім.')
        groups[i.restaurant]+=n*i.price
        details=checkout(t,raw)
        method=details.get('method') or s.pending.get('method') or s.method
        zone={'за город':'outside','город':'city'}.get(details.get('zone') or s.pending.get('zone'),s.zone)
        fee=sum(delivery_cost(v,zone)[0] for v in groups.values()) if method in ('delivery','доставка') and zone else 0
        total=sum(groups.values())+fee
        # A price limit mentioned in the guide must never raise the existing order budget.
        cap=min((b for b in (s.budget,s.guide.limit) if b is not None),default=None)
        if cap is not None and total>cap:
            self._guide_buttons(s,say('Что подешевле?','Арзанырақ бар ма?'))
            cost=money(total)
            if fee:cost=say('от '+cost,'кемінде '+cost)
            return say(f'Получится {cost}. Это на {money(total-cap)} выше бюджета. Ничего не добавил.',
                       f'Барлығы {cost} болады. Бюджеттен {money(total-cap)} артық. Қоспадым.')
        if s.budget is None and not s.cart:s.budget=cap
        was_cart=bool(s.cart)
        s.guide=Guide();s.extra=None;s.pause_confirmation=False
        s.cart[i.id]=s.cart.get(i.id,0)+n
        s.restaurant=s.restaurant if was_cart else i.restaurant
        s.proposal={};s.options=[];s.quote=False;s.choices=[]
        if s.resume_stage:s.stage=s.resume_stage;s.resume_stage=''
        s.pending.update(details)
        msg=say(f'Добавил {i.name} × {n} из {i.restaurant}. Сумма блюд — {money(self.total(s))}.',
                f'{i.restaurant} мәзірінен {i.name} × {n} қостым. Тағамдар сомасы — {money(self.total(s))}.')
        if continue_drinks:
            msg=say(f'Добавил в корзину {i.name} × {n} за {money(i.price*n)}.',
                    f'Себетке {i.name} × {n} қостым — {money(i.price*n)}.')
            if not was_cart or s.stage=='upsell':
                s.stage='method'
            s.upsell_id=None
            s.upsold=True
            return msg
        if not was_cart:
            if s.pending.get('method'):
                s.stage='method'
                return self._advance(s,[msg])
            return msg+'\n'+self._upsell(s)
        if s.stage in s.pending:return self._advance(s,[msg])
        return self._resume(s,msg)


    def _rank_guide(self,s,items,cheap=False,prefer=()):
        g=s.guide
        priorities=DISTINCTIVE if g.unusual else PRIORITIES.get(g.topic,())
        ranks={k:n for n,k in enumerate(unique([*prefer,*priorities]))}
        def score(i):
            within=not s.budget or i.price*(g.people or s.people or 1)<=s.budget
            rank=ranks.get(i.id,1000)
            if g.unusual and rank==1000:
                # Use actual combinations in descriptions, never a generated speciality.
                text=self.menu.text[i.id]
                rank-=min(6,len(re.findall(r'манго|ткемали|сацебели|кадаи|медов|фисташ|карамел|трюф|тыкв|шубат|капсул|юдзу|кокос|айв|ананас|чили|унаги|груш|дорблю|шпинат|омлет|темпур|карри|кунжут|краб|булгур|изюм|кимчи|орех|хруст|танд[ыи]р|чернослив',text)))
            return (not within, i.price if cheap else rank, not bool(i.description or i.composition),
                    i.id not in self.menu.notes, i.price, i.id)
        ranked=sorted(items,key=score)
        if cheap:return ranked
        # A different price for the same name is useful, but avoid five copies on page 1.
        seen=set(); primary=[];rest=[]
        for i in ranked:
            name=re.sub('^ролл ','',self.menu.names[i.id])
            (rest if name in seen else primary).append(i)
            seen.add(name)
        return primary+rest

    def _guide_list(self,s,items,*,exists=False,more=False,tasty=False,cheap=False,notice=''):
        g=s.guide;say=s.say
        if not more:
            g.pool=tuple(i.id for i in items);g.offset=0
        if more and g.offset>=len(g.pool):
            self._guide_buttons(s,say('Сначала','Басынан'),say('Что вкуснее?','Қайсысы дәмдірек?'))
            return say('Вы уже видели все варианты по этому запросу. Могу сравнить их или показать другую категорию.',
                       'Осы сұрауға сай нұсқалардың бәрін көрдіңіз. Қаласаңыз, салыстырайық немесе басқа тағам қарайық.')
        page_size=3 if g.unusual or exists else 5
        rows=[self.byid[k] for k in g.pool[g.offset:] if self._guide_available(s,self.byid[k]) or g.readonly][:page_size]
        if not rows:return self._guide_miss(s,g.topic,say('Сейчас эти рестораны уже не успеют выполнить заказ.','Мейрамханалар қазір тапсырысты дайындап үлгермейді.'))
        if more and rows:g.offset=g.pool.index(rows[-1].id)+1
        else:g.offset=len(rows)
        g.prior=g.rows;g.rows=tuple(i.id for i in rows);g.focus='';g.last_mode='list';g.unclear=0
        label=say(*LABELS.get(g.topic,('Варианты из меню','Мәзірдегі нұсқалар')))
        if g.unusual:
            heading=say('Если хочется попробовать что-то необычное, я бы начал с этих сочетаний.',
                        'Ерекше дәм іздесеңіз, мына үйлесімдерді ұсынамын.')
        elif more:heading=say('Ещё несколько вариантов','Тағы бірнеше нұсқа')
        elif g.topic=='sushi' and exists:
            heading=say('В меню есть японские роллы. Отдельной позиции с названием «Суши» я не нашёл.',
                        'Мәзірде жапон роллдары бар. «Суши» деген жеке тағам таппадым.')
        elif cheap:heading=say('Сначала самые доступные варианты','Алдымен ең арзан нұсқалар')
        elif g.topic=='doner' and not g.attrs and len(rows)>2:
            heading=say('Вот какие донеры есть в меню. Обратите внимание на начинку и подачу.',
                        'Мәзірдегі дөнерлердің салмасы мен берілуі әртүрлі.')
        elif g.topic=='roll' and not g.attrs and {'sushi','wrap'}<=set().union(*(self.menu.kind[i.id] for i in rows)):
            heading=say('Есть японские роллы и отдельные роллы-закуски. Цены за порцию.',
                        'Жапон роллдары мен орама тіскебасарлар бар. Бағасы бір порцияға көрсетілген.')
        else:heading=label+say('. Цены за одну позицию.','. Баға бір данаға көрсетілген.')
        if g.readonly:heading=say('Сейчас эти позиции недоступны для заказа. Для справки — ','Қазір тапсырыс беру мүмкін емес. Анықтама үшін — ')+label
        parts=[notice,heading]
        for j,i in enumerate(rows,1):
            brief=self.menu.note(i,s.language)
            tag=warning(s,i)
            group=say('Закуска. ','Тіскебасар. ') if g.topic=='roll' and 'wrap' in self.menu.kind[i.id] else ''
            parts.append(f'{j}. {card(i)}\n{group}{brief}.'+(' '+tag if tag else ''))
        if tasty and not g.readonly:
            parts.append(self._pick_reason(s,rows[0]))
        if g.skip_fish:
            parts.append(say('В описаниях нет упоминания рыбы. Полный состав, включая соусы, нужно уточнить у кухни.',
                             'Сипаттамада балық аталмайды. Тұздықтар мен толық құрамын асханадан нақтылау керек.'))
        if 'mild' in g.attrs or s.restriction=='nonspicy':
            parts.append(say('По меню неострые. Кухня остроту отдельно не подтверждала.',
                             'Мәзір бойынша ащы емес. Асхана мұны бөлек растаған жоқ.'))
        if g.venue and not any(i.restaurant==g.venue for i in rows):g.venue=''
        chips=[]
        if g.offset<len(g.pool):
            chips.append(say('Покажи ещё','Тағы көрсет'))
            if not more and not tasty:
                parts.append(say('Могу показать ещё или сравнить любые два блюда.', 'Тағы бірнешеуін көрсетейін бе, әлде екеуін салыстырайын ба?'))
        if len(rows)>1:chips.append(say('Что вкуснее?','Қайсысы дәмдірек?'))
        chips.append(say('Подробнее 1','Толығырақ 1'))
        if g.topic and not g.readonly:chips.append(say('Другое заведение','Басқа мейрамхана'))
        self._guide_buttons(s,*chips)
        return '\n\n'.join(p for p in parts if p)

    def _pick_reason(self,s,i):
        text=self.menu.text[i.id];say=s.say
        evidence=[
            (r'ванильном мороженом.*карамельн', 'если любите ваниль с карамелью','ваниль мен карамель үйлеседі'),
            (r'ванильном мороженом.*малинов', 'за сочетание ванили и малины','ваниль мен таңқурай үйлеседі'),
            (r'шоколадном мороженом.*арахисов', 'если любите шоколад с арахисом','шоколад пен жержаңғақ үйлеседі'),
            (r'клубничном мороженом', 'если любите клубничное мороженое','құлпынай балмұздағы қосылған'),
            (r'(?=.*груш)(?=.*дорблю)', 'за сочетание груши и сыра дорблю','алмұрт пен дорблю ірімшігі үйлеседі'),
            (r'(?=.*(?:куриц|курин|цыпл))(?=.*медово горчич)', 'за сочетание курицы и медово-горчичного соуса','тауық етіне бал мен қыша тұздығы жарасады'),
            (r'остро сладк','за контраст сладкого и острого','тәтті мен ащы дәм үйлеседі'),
            (r'(?=.*лосос)(?=.*омлет)(?=.*краб крем)', 'за необычное сочетание лосося, омлета и краб-крема','албыртқа омлет пен краб-крем қосылған'),
            (r'паниров|хрустящ\w* (?:золотист\w* )?короч', 'ради хрустящей корочки','сырты қытырлақ'),
            (r'сливочн\w* сыр|сыр\w* сливочн', 'если хочется мягкого сливочного вкуса','кілегейлі ірімшігі жұмсақ дәм береді'),
            (r'куриц.*говядин|говядин.*куриц', 'если хочется попробовать два вида мяса','етінің екі түрін бірден көресіз'),
            (r'сырн\w* соус','если вам нравится сырный соус','ірімшік тұздығымен беріледі'),
            (r'изюм','если любите лёгкую сладость изюма','мейіз сәл тәтті дәм береді'),
            (r'тыкв','если любите тыкву','асқабақ қосылған'),
            (r'специ|прян','если любите пряные блюда','дәмдеуіштері хош иіс береді'),
            (r'лосос|семг','если любите рыбу','балық қосылған'),
            (r'говядин','если любите говядину','сиыр етінен жасалған'),
            (r'куриц|цыплен|курин','если хочется курицы','тауық еті қосылған'),
            (r'карамел|медов','если любите сладкие нотки','тәтті дәмі бар'),
        ]
        reason=next(((ru,kk) for pat,ru,kk in evidence if re.search(pat,text)),None)
        title=i.name if '«' in i.name else '«'+i.name+'»'
        if not reason:return say('Мой выбор — '+title+'.','Менің таңдауым — '+title+'.')
        ru,kk=reason
        if ru.startswith('если'):
            return say(ru.capitalize()+', мой выбор — '+title+'.','Менің таңдауым — '+title+'. '+kk.capitalize()+'.')
        return say('Мой выбор — '+title+' '+ru+'.','Менің таңдауым — '+title+'. '+kk.capitalize()+'.')

    def _guide_compare(self,s,items,stats=False,explicit=False):
        g=s.guide;say=s.say
        goal=unique(i.id for i in items if not conflict(i))
        if not goal:return self._guide_miss(s,g.topic)
        first=self.byid[goal[0]]
        if not explicit and len(goal)>2:
            # Prefer contrasting textures when the guest hasn't named two positions.
            def crispy(k):
                return bool(re.search('паниров|корочк|хрустящ.*стрипс|темпур',self.menu.text[k]))
            b=next((k for k in goal[1:] if crispy(k)!=crispy(first.id)),goal[1])
            goal=[first.id,b]
        chosen=[self.byid[k] for k in goal[:2]]
        pair=tuple(i.id for i in chosen)
        repeated=g.last_mode=='compare' and pair==g.rows and not explicit and not stats
        g.prior=g.rows;g.rows=pair;g.focus=first.id;g.last_mode='compare'
        parts=[]
        if stats:parts.append(say('Данных о продажах и рейтингах нет. По описаниям я бы сравнил так.',
                                  'Сатылым мен рейтинг туралы дерек жоқ. Мәзірдегі сипаттамаға сүйеніп салыстырайын.'))
        if not g.readonly:parts.append(self._pick_reason(s,first))
        else:parts.append(say('Сейчас заказать их нельзя. По описанию разница такая.','Қазір тапсырыс беру мүмкін емес. Сипаттамадағы айырмашылығы мынадай.'))
        if repeated and len(chosen)>1 and not g.readonly:
            other=chosen[1]
            parts.append(say('Если хочется другой начинки, второй вариант — ','Басқа дәм қаласаңыз, екіншісі — ')+card(other)+'. '+self.menu.note(other,s.language)+'.')
            self._guide_buttons(s,say('Состав первого','Біріншісінің құрамы'),say('Состав второго','Екіншісінің құрамы'))
            return '\n'.join(parts)
        for j,i in enumerate(chosen,1):
            note=warning(s,i)
            parts.append(f'{j}. {card(i,True)}\n{self.menu.note(i,s.language)}.'+(' '+note if note else ''))
        if g.skip_fish:
            parts.append(say('Рыба не указана в описании. Полный состав и соусы нужно проверить у кухни.',
                             'Сипаттамада балық аталмаған. Толық құрамын асханадан нақтылаған дұрыс.'))
        if len(chosen)==2:
            gap=first.price-chosen[1].price
            if gap:
                index=2 if gap>0 else 1
                parts.append(say(f'Вариант {index} дешевле на {money(abs(gap))}.',
                                 f'{index}-нұсқа {money(abs(gap))} арзан.'))
        chips=[say(f'Подробнее {j}',f'Толығырақ {j}') for j in range(1,len(chosen)+1)]
        if not g.readonly:chips.append(say('Добавь первый','Біріншісін қос'))
        self._guide_buttons(s,*chips)
        return '\n\n'.join(parts)


    def _matching(self,s,g,pool,topic,venue='',by_question=False):
        known=[]
        seen=set()
        for i in pool:
            if i.id in seen or i.restaurant in s.blocked:continue
            if venue and i.restaurant!=venue:continue
            if conflict(i):continue
            if s.restriction=='nonspicy' and not is_mild(i):continue
            if s.veg_count and not meatless_candidate(i):continue
            if g.skip_fish and re.search('рыб|лосос|семг|тунец|кревет|краб|угорь|угря|сурими|морепродукт|икра|тунец|унаги',self.menu.text[i.id]):continue
            if not by_question and not self.menu.matches(i,g.attrs):continue
            if not by_question and topic in ('roll','sushi','wrap') and 'warm' in g.attrs:
                # Fried chicken in a tortilla does not make it a fried sushi roll.
                if not re.search(r'темпур|паниров|(?:тепл|горяч|жарен)\w* ролл|^жарен|^ролл .*жарен', self.menu.names[i.id]) and not re.search(r'темпур|паниров|(?:тепл|горяч|жарен)\w* ролл', self.menu.text[i.id]):continue
            seen.add(i.id);known.append(i)
        return known

    def _follow_up(self,s,q,brand,budget,people,raw):
        """Answer service questions without consuming a checkout answer or a menu number."""
        g=s.guide
        say=s.say
        now=self.clock()
        ready=timing.earliest(now)
        if g.pending_open:
            g.pending_open=False
            if q in ('да','ага','конечно','покажи','давай','ия','иа','иэ','корсет','жарайды'):q='что сейчас открыто'
        if g.active and g.rows and not g.focus and word(q,r'сколько|стоимость|цена|канша|почем') and word(q,r'порци\w*|на двоих|на троих|адамга|дана') and not topic_for(q) and not word(q,r'достав\w*|жеткиз\w*|перв\w*|втор\w*|трет\w*'):
            n=people or count_for_order(q)
            if 1<=n<=50:
                g.people=n
                self._guide_buttons(s,say('Другое заведение','Басқа мейрамхана'),say('Что дешевле?','Қайсысы арзан?'))
                lines=[say(f'За {n} порц. каждого блюда отдельно',f'Әр тағамнан {n} порция алсаңыз')]
                for j,key in enumerate(g.rows,1):
                    i=self.byid[key]
                    lines.append(f'{j}. {i.name} · {i.restaurant} — {money(i.price)} × {n} = {money(i.price*n)}')
                return '\n'.join(lines)
        other=word(q,r'друг\w* (?:из )?(?:заведени|ресторан|кафе|мест|точк|магазин|рестик|заведен|сет)\w*|(?:ресторан|заведени|кафе|место)\w* друг\w*|где (?:нибудь )?еще|еще где|у других|в другом|из другого|с другого|не отсюда|не оттуда|кроме этого|(?:баска|озге)(?: бир)? (?:жер|орын|мейрамхана|мейрамкана|ресторан|кафе|заведени|магазин|дукен)\w*|тагы кайда|баскадан')
        address=word(q,r'где (?:это |он[аи]? |вы )?(?:наход\w*|располож\w*|забрать|самовывоз)|как доехать|адрес\w* (?:ресторана|кафе|заведения|самовывоза)|кайда орналас\w*|мекенжайы\w*|кайдан алып кет\w*') or q in ('адрес','где это','а где это','адрес какой','какой адрес','а адрес','ол кайда','кай жерде','кайда','где вы')
        opened=word(q,r'(?:что|кто|какие рестораны|какие заведения) (?:сейчас |еще )?(?:открыт\w*|работа\w*)|что доступно сейчас|сейчас что открыто|не ашык|кай\w* (?:мейрамхана|ресторан)\w* (?:казир )?ашык|казир кайсы ашык')
        hours=word(q,r'до скольки|когда закрыва\w*|часы работы|график|кашан жабыл\w*|нешеге дейин|ашык па|сейчас открыт\w*')
        if not other and (address or opened or hours) and not word(q,r'достав\w*|жеткиз\w*|demo'):
            names=[brand] if brand else unique(self.byid[k].restaurant for k in ((g.focus,) if g.focus else g.rows or self._base_items(s)))
            if opened:
                names=[n for n,r in REST.items() if n not in s.blocked and r.available(now,ready)]
                if not names:return say('Сейчас ни одно заведение не успеет приготовить заказ за 60 минут.', 'Қазір 60 минутта дайындап үлгеретін мейрамхана жоқ.')
                return say('Сейчас можно забрать заказ через час в следующих заведениях. ','Бір сағаттан кейін тапсырысты мына жерлерден алуға болады. ')+', '.join(names)+'. '+timing.hours(s)
            if not names:return say('Напишите название ресторана, и я покажу адрес и часы работы.', 'Мейрамхананың атауын жазсаңыз, мекенжайы мен жұмыс уақытын көрсетемін.')
            lines=[]
            for n in names:
                r=REST[n]
                lines.append(n+' · '+say('открыт' if r.available(now) else 'закрыт','ашық' if r.available(now) else 'жабық'))
                lines.extend(f'{loc} · {a//60:02d}:{a%60:02d}–{b//60:02d}:{b%60:02d}' for loc,a,b in r.locations)
                if r.available(now) and not r.available(now,ready):lines.append(say('До закрытия заказ уже не успеет.','Жабылғанша дайындап үлгермейді.'))
            return '\n'.join(lines)
        if g.active and word(q,r'достав\w*|жеткиз\w*|курьер\w*') and (word(q,r'почем|сколько|стоит|бесплатн\w*|цен\w*|есть|канша|тегин\w*|бар|болама|бола ма|можно|условия|платн\w*|работа\w*|до скольки|нешеге дейин') or q in ('а доставка','а с доставкой','жеткизу ше')):
            available=timing.possible(now,self.groups(s) or ([self.byid[g.focus].restaurant] if g.focus else []))
            result=timing.hours(s)+say(' На заказ нужен минимум час.',' Кемінде бір сағат қажет.')
            if not available:result+=say(' Сейчас доставка недоступна.',' Қазір жеткізу мүмкін емес.')
            return result+say(' По городу бесплатно от 7 000 ₸, за городом от 15 000 ₸. Ниже порога от 600 ₸, точную цену уточнит оператор.',
                              ' Қала ішінде 7 000 ₸-ден, қала сыртында 15 000 ₸-ден бастап тегін. Одан аз болса, 600 ₸-ден басталады. Нақты бағасын оператор айтады.')
        if g.active and word(q,r'сколько осталось|мой бюджет|какой бюджет|бюджет канша|канша калды|сколько у меня осталось'):
            cap=s.budget if s.budget is not None else g.limit
            if cap is None:return say('Бюджет пока не задан.','Бюджет әлі белгіленбеген.')
            left=cap-self.total(s)-sum(self.fees(s).values())
            return say(f'Бюджет {money(cap)}. По текущей корзине остаётся {money(left)}.',f'Бюджет {money(cap)}. Себетті есептегенде {money(left)} қалады.')
        if g.active and g.rows and not other and word(q,r'дорого|дороговато|слишком дорого|кымбат|подешевле|арзанырак') and not topic_for(q) and not brand:
            price=self.byid[g.focus].price if g.focus else min(self.byid[k].price for k in g.rows)
            return self._elsewhere(s,q,budget,people,cheaper=price)
        if (not other and g.active and g.topic and (budget or people) and not topic_for(q)
                and not word(q,ADD+'|'+CHECKOUT+'|'+DETAIL)
                and not word(q,r'бюджет|лимит|ужин|обед|завтрак|набор|заказ|тапсырыс|кешки ас|туски ас')
                and word(q,r'если|на двоих|на троих|для двоих|на \d+|нас|адам\w*|киси\w*|до \d+|жетед\w*|болама|бола ма')):
            return self._portion_plan(s,budget,people,q)
        if not other:return None
        if g.active and word(q,r'во всех ресторанах|в других ресторанах|барлык мейрамханалар\w*') and g.check_elsewhere:return None
        if not g.active and (s.cart or s.options) and not s.quote and not topic_for(q):
            return self._other_options(s,'другой ресторан')
        if not g.active and not topic_for(q) and not self._base_items(s):
            return say('Что поискать в другом заведении? Например, роллы или ужин на двоих.', 'Басқа жерден қандай тағам іздейін? Мысалы, ролл немесе екі адамға кешкі ас.')
        return self._elsewhere(s,q,budget,people)

    def _portion_plan(self,s,budget,people,q):
        from copy import copy
        g=copy(s.guide)
        n=people or g.people or s.people or 1
        if not 1<=n<=50:return s.say('Выберите от 1 до 50 порций.','1–50 порция таңдаңыз.')
        cap=budget or g.limit
        if s.budget is not None:cap=min(cap,s.budget) if cap else s.budget
        rows=self._matching(s,g,self.menu.tags[g.topic],g.topic,g.venue)
        rows=[i for i in rows if self._guide_available(s,i)]
        if not rows:return s.say('По этим условиям сейчас нет доступных блюд. Выбор сохранил.', 'Қазір осы шарттарға сай тағам жоқ. Таңдауыңыз сақталды.')
        fits=[i for i in rows if cap is None or n*i.price<=cap]
        if not fits:
            i=min(rows,key=lambda i:i.price)
            return s.say(f'В {money(cap)} не укладываемся. Самый доступный вариант на {n} чел. — ',
                         f'{money(cap)} жетпейді. {n} адамға ең арзан нұсқа — ')+f'{card(i)} × {n} = {money(i.price*n)}.'
        g.limit=cap;g.people=n;g.readonly=False;g.exhausted=0
        s.guide=g
        ranked=self._rank_guide(s,fits,word(q,LOW))
        heading=s.say(f'По одной порции на каждого. За {n} порц. первого варианта получится ',
                      f'Әр адамға бір порциядан. Бірінші нұсқаның {n} порциясы ')+money(n*ranked[0].price)+'.'
        return self._guide_list(s,ranked,notice=heading)

    def _elsewhere(self,s,q,budget,people,cheaper=None):
        from copy import copy
        old=s.guide
        g=copy(old)
        say=s.say
        refs=list(g.rows or self._base_items(s))
        visible=unique(self.byid[k].restaurant for k in refs)
        current=self.byid[g.focus].restaurant if g.focus else g.venue or (visible[0] if visible else s.requested_rest)
        topic=topic_for(q) or g.topic
        if not topic and not g.unusual and refs:
            shared=set.intersection(*(self.menu.kind[k] for k in refs))
            topic=next((k for k in ('sushi','roll','doner','pizza','plov','dessert','burger','salad','soup') if k in shared),next(iter(sorted(shared)),''))
        if not topic and not g.unusual and not refs:
            return say('Что именно поискать в других заведениях?', 'Басқа жерден қандай тағам іздейін?')
        if topic!=g.topic and g.topic:
            g.attrs=();g.venues_seen=();g.skip_fish=False
        g.topic=topic
        if budget:g.limit=budget
        if people:g.people=people
        extra=preferences(q)
        if extra:
            replace={'chicken','beef','salmon','fish','lamb','prawn','crab','eel'} if set(extra)&{'chicken','beef','salmon','fish','lamb','prawn','crab','eel'} else set()
            if set(extra)&{'mild','spicy'}:replace.update(('mild','spicy'))
            g.attrs=tuple(unique([a for a in g.attrs if a not in replace]+list(extra)))
        if word(q,FISHFREE):
            g.attrs=tuple(a for a in g.attrs if a!='fish');g.skip_fish=True
        pool=self.menu.tags[topic] if topic else [i for i in self.items if not i.accessory]
        matched=self._matching(s,g,pool,topic)
        skip=set(g.venues_seen) if cheaper is None else set()
        if current and cheaper is None:skip.add(current)
        fresh=[i for i in matched if i.restaurant not in skip]
        live=[i for i in fresh if self._guide_available(s,i)]
        cap=min((v for v in (s.budget,g.limit) if v is not None),default=None)
        count=g.people or s.people or 1
        fits=[i for i in live if (cap is None or i.price*count<=cap) and (cheaper is None or i.price<cheaper)]
        if not fits:
            old.exhausted+=1
            chips=[say('Что открыто сейчас?','Қазір не ашық?'),say('Покажи ещё','Тағы көрсет') if old.pool and old.offset<len(old.pool) else say('Что вкуснее?','Қайсысы дәмдірек?')]
            self._guide_buttons(s,*chips)
            if old.exhausted>=3:
                old.exhausted=0
                self._guide_buttons(s,say('Виды донеров','Дөнер түрлері'),say('Какие есть роллы?','Қандай роллдар бар?'),say('Что открыто сейчас?','Қазір не ашық?'))
                return self._follow_up(s,'что сейчас открыто',None,None,None,'')
            if old.exhausted>1:
                choices=unique(i.restaurant for i in matched if self._guide_available(s,i))
                if choices:
                    return say('Сейчас по вашему запросу успевают только ','Қазір сұрауыңыз бойынша дайындап үлгеретіндер — ')+', '.join(choices)+say('. Могу сравнить цены или поискать другое блюдо.','. Бағаларын салыстырайын ба, әлде басқа тағам іздейін бе?')
                return say('Можно посмотреть меню для справки или вернуться к заказу позже.', 'Мәзірді қазір қарап, кейін тапсырыс беруге болады.')
            if cheaper is not None:return say(f'Дешевле {money(cheaper)} по этим условиям сейчас не нашёл. Можно сменить блюдо.',f'Осы шарттармен {money(cheaper)} сомасынан арзанын таппадым. Басқа тағам көрейік пе?')
            if live:
                minimum=min(i.price for i in live)*count
                return say(f'В другом заведении на {count} чел. нужно минимум {money(minimum)}. Ваш лимит {money(cap)}. Выбор сохранил.',
                           f'Басқа жерде {count} адамға кемінде {money(minimum)} керек. Бюджетіңіз {money(cap)}. Таңдауыңыз сақталды.')
            if fresh:
                old.pending_open=True
                available=unique(i.restaurant for i in matched if self._guide_available(s,i))
                only=(say('Сейчас заказ успеют приготовить в ','Қазір тапсырысты дайындап үлгеретін жер — ')+', '.join(available)+'. ') if available else ''
                return only+say('В других заведениях такие блюда есть, но сейчас заказ недоступен. На приготовление нужен минимум час. Показать, что ещё открыто?',
                           'Басқа жерде мұндай тағам бар, бірақ қазір тапсырыс беру мүмкін емес. Кемінде бір сағат қажет. Қазір ашық жерлерді көрсетейін бе?')
            if not fresh and len({i.restaurant for i in matched})==1:
                name=matched[0].restaurant
                return say(f'По этим условиям в базе есть только {name}. Можно поменять блюдо или сравнить цены здесь.',
                           f'Осы шарттармен тек {name} табылды. Басқа тағамды қарауға немесе бағаны салыстыруға болады.')
            return say('Других заведений с таким выбором в базе не нашёл. Можем посмотреть другую категорию.', 'Осы шарттарға сай басқа мейрамхана табылмады. Басқа тағам көрейік пе?')
        ranked=self._rank_guide(s,fits,cheap=bool(cheaper or word(q,LOW)))
        if cheaper is None and not word(q,LOW):ranked.sort(key=lambda i:i.restaurant in visible)
        venue=ranked[0].restaurant
        g.venue=venue;g.venues_seen=tuple(sorted(skip|{venue}));g.exhausted=0
        g.readonly=False;g.check_elsewhere=False
        s.guide=g
        lead=say(f'В {venue} есть такие варианты.',f'{venue} мәзірінен мына нұсқаларды таптым.')
        if cheaper:lead=say(f'Нашёл дешевле {money(cheaper)}.',f'{money(cheaper)} сомасынан арзан нұсқалар бар.')
        if count>1:lead+=say(f' Если взять по порции первого блюда на каждого, за {count} получится {money(ranked[0].price*count)}.',f'Алғашқы тағамнан бір-бірден алсаңыз, {count} адамға {money(ranked[0].price*count)} болады.')
        return self._guide_list(s,[i for i in ranked if i.restaurant==venue],notice=lead)


    def _menu_turn(self,s,t,raw,budget,people,yes,no):
        """Resolve a question before parsing checkout form values or a proposal number."""
        say=s.say
        g=s.guide
        brand,body=brand_parts(t)
        q=clean(body)
        follow=self._follow_up(s,q,brand,budget,people,raw)
        if follow is not None:return follow
        if word(q,r'кала иш\w*|за город\w*|кала сырт\w*|по городу|в городе|келешек|заречн\w*|нур сити|сагаттан кейин|через час') and not word(t,ADD):
            return None
        if not s.guide.active and word(q,r'ен арзан\w*|где дешев\w*') and self.menu.exact(q) and not word(q,DETAIL):return None
        if re.fullmatch(r'(?:ну |а )?(?:как дела|как ты|как у вас дела|калайсын|калын калай|не жаналык|что ты умеешь|что вы умеете|не истей аласын)',q):
            self._guide_buttons(s,say('Какие есть роллы?','Қандай роллдар бар?'),say('Что необычного?','Ерекше не бар?'))
            return say('Могу подсказать, что внутри блюда, сравнить цены или подобрать что-то по вкусу. Что вы любите?',
                       'Тағамның құрамын айтып, бағаларды салыстырып, талғамыңызға сай ас ұсына аламын. Нені ұнатасыз?')
        if q in ('спасибо','спасибо большое','благодарю','рахмет','ракмет','коп рахмет','большое спасибо'):
            if g.active:
                self._guide_buttons(s,say('Что необычного?','Ерекше не бар?'),say('Ещё варианты','Тағы көрсет'))
            return say('Пожалуйста! Если захотите, сравню ещё пару блюд.','Оқасы жоқ! Қаласаңыз, тағы бірнеше тағамды салыстырып беремін.')
        if re.sub(r'^(?:а |ну |тогда )+','',q) in ('не бар','что есть','что у вас есть','что у вас есть из еды','что можно заказать','что у вас в меню','кандай тамак бар','кандай тагамдар бар','какое у вас меню') and (not g.active or q.startswith('а что у вас') or not g.topic):
            s.guide=Guide(active=True,last_mode='topics')
            self._guide_buttons(s,say('Какие есть роллы?','Қандай роллдар бар?'),say('Виды донеров','Дөнер түрлері'),say('Что необычного?','Ерекше не бар?'))
            return say('В меню есть роллы, донеры, пицца, плов, супы, салаты, десерты и напитки. Что из этого показать подробнее?',
                       'Мәзірде ролл, дөнер, пицца, палау, сорпа, салат, десерт және сусындар бар. Қайсысын көрсетейін?')
        topic=topic_for(q)
        kinds=word(q,VARIETY)
        exists=word(q,EXISTS)
        taste=word(q,TASTE)
        stats=word(q,r'популярн\w*|хит\w*|топ|рейтинг\w*|чаще|танымал\w*|жи[иі]')
        compare=word(q,COMPARE)
        detail=word(q,DETAIL)
        composition=word(q,r'состав\w*|начинк\w*|ингредиент\w*|что входит|внутри|что (?:в нем|в ней|в этом)|из чего|курам\w*|ишинде\w*|неден\w*')
        cheap=word(q,LOW)
        odd=word(q,ODD)
        more=g.active and word(q,MORE)
        price=word(q,PRICE)
        weight=word(q,WEIGHT)
        spice=word(q,HOT) and ('?' in raw or word(q,r'ли|ма|ба|па|он|она|ол|насколько|очень|сильно'))
        attrs=preferences(q)
        refs=references(q)
        base=self._base_items(s)
        short_choice=bool(re.fullmatch(r'(?:я )?(?:хочу|мне) (?:эт\w+|его|ее|его же|вот этот|втор\w+|перв\w+|трет\w+|четверт\w+|пят\w+)',q))
        explicit_add=(word(q,ADD) or short_choice) and not (detail or compare or kinds or taste or odd or more or exists or price or '?' in raw)
        if g.active and (t in RETURN or t in no):
            return self._guide_return(s)
        if g.active and t in ('сначала','басынан'):
            g.offset=0
            return self._guide_list(s,[self.byid[k] for k in g.pool]) if g.pool else self._guide_return(s)
        if g.active and g.check_elsewhere and t in yes:
            g.check_elsewhere=False
            return self._menu_turn(s,'во всех ресторанах','во всех ресторанах',None,None,yes,no)
        if g.active and t in yes and not explicit_add:
            self._guide_buttons(s,say('Добавь одну порцию','Бір порция қос') if g.focus else say('Подробнее 1','Толығырақ 1'))
            return say('Пока ничего не менял. Напишите «добавь» и название или номер блюда. К прежнему выбору можно вернуться словом «назад».',
                       'Әзірге ештеңе өзгертпедім. Атауын не нөмірін жазып, «қос» деңіз. Алдыңғы таңдауға оралу үшін «артқа» деп жазыңыз.')
        if word(q,r'убери\w*|удали\w*|алып таста\w*|очисти\w*|сброс|тек себет|замени\w*|забудь|прошл\w*|повтори заказ'):
            return None
        if word(q,CHECKOUT) and not (g.active and explicit_add):return None
        if t in ('корзина','себет','мой заказ','меню','мазiр','мазыр','мазір','мазир','рестораны','мейрамханалар','что в корзине','себетте не бар'):return None
        if not topic and word(q,r'су|суы|вод[аыу]|сока?|кола|айран|сушняк\w*|газсыз|воду|бон[ао]ква'):return None
        if topic in ('tea','coffee','drinks','lemonade') and not (kinds or taste or odd or detail or compare) and not (g.active and topic==g.topic):
            return None
        if word(q,r'не добав\w*|не беру|не хочу|алмаймын|коспа\w*|керек емес') and not word(q,FISHFREE):return None
        # Orders containing a group and budget still go through the basket planner.
        if (topic=='kids' and people and budget and not (detail or exists or compare or taste or '?' in raw)
                and not word(q,r'покажи\w*|список|виды|корсет\w*|тизим\w*')):
            return None
        if (people or budget) and word(q,r'хочу|хотим|подбер\w*|собер\w*|закаж\w*|дай|керек') and not (kinds or detail or exists or compare or taste or '?' in raw):
            return None
        if not g.active and not topic and not (detail or taste or compare or odd or stats or kinds or exists or cheap or spice or weight):
            return None
        if not g.active and price and not (detail or kinds or taste or compare or cheap or stats or exists or weight or spice):
            return None  # direct price quotes have a dedicated path with quantity support
        if not g.active and not (kinds or exists or odd or taste or compare or detail or stats or cheap or spice or weight or ('?' in raw and topic)):
            return None
        if not g.active and not topic and not (base or odd or taste or compare or detail or stats or cheap or kinds or exists):
            return None
        if not g.active and word(q,r'подбор\w*|другие варианты|баска нуска|баска вариант|тагы не бар|другой вариант|как можно скорее') and not topic:
            return None
        if not g.active and not topic and not (detail or taste or compare or odd or stats or cheap or spice) and not self.menu.exact(q):
            return None
        if g.active and t in ('покажи виды','турлерин корсет'):
            g.attrs=();g.venue='';g.skip_fish=False
        if g.active and word(q,r'подбери|собери|закажи|подбор|набор на|кешки ас|ужин|обед|туски ас|нас|биз') and not (kinds or detail or odd or taste or exists or compare or explicit_add):
            return None
        if g.active and q.isdigit() and len(q)>2:return None
        followup=bool(g.active or base)
        ref_ids=list(g.rows if g.active else base)
        # Before browsing, "second option" is a whole proposed meal, not the second
        # ingredient or the second line in the first meal.
        if s.options and s.stage=='proposal' and not g.active and not topic and not brand and (
                (refs and (detail or weight or spice or price)) or (compare or taste) and not (odd or attrs)):
            indices=[k-1 for k in refs if 1<=k<=len(s.options)]
            if refs and not indices:return say('Такой подборки нет. Могу рассказать о первом варианте.',
                                               'Ондай нұсқа жоқ. Бірінші нұсқа туралы айта аламын.')
            if not indices:indices=list(range(min(2,len(s.options))))
            selected=[s.options[j][1] for j in indices]
            g.active=True;g.last_mode='bundle'
            g.rows=tuple(unique(k for group in selected for k in group))
            g.focus=g.rows[0] if len(g.rows)==1 else ''
            lines=[]
            for ix,basket in zip(indices,selected):
                title=str(ix+1)+'. '+s.options[ix][0]+' · '+money(self.group_total(basket))
                items=[]
                for key,n in basket.items():
                    i=self.byid[key]
                    note=ingredient_problem(s,i) or self.menu.note(i,s.language)+'.'
                    items.append(f'• {i.name} × {n} — {money(n*i.price)}. '+note+(' '+warning(s,i,spice) if warning(s,i,spice) else ''))
                lines.append(title+'\n'+'\n'.join(items))
            if taste and g.rows:
                i=self.byid[g.rows[0]]
                if not conflict(i) and self._guide_available(s,i):lines.insert(0,self._pick_reason(s,i))
            if composition:lines.append(say('Здесь только то, что указано в меню. Полный состав уточняет кухня.',
                                            'Мұнда мәзірдегі сипаттама ғана берілген. Толық құрамын асханадан нақтылау керек.'))
            self._guide_buttons(s)
            return '\n\n'.join(lines)
        # When a quote or cart contains one dish, 'он острый?' refers to that dish.
        focused=g.focus if g.active else (base[0] if len(base)==1 else '')
        # A question about a component of this dish is distinct from filtering all dishes.
        ingredient_q=word(q,r'там|в нем|в ней|у него|у нее|внутри|он с|она с|в этом|туда|ишинде\w*|онда|онын|курамында\w*')
        sauce_q=word(q,r'соус(?:ом|а)?|тузды[кг]\w*') and not word(q,r'соус(?:ы|ов)|виды|какие|турл\w*|отдельно|болек')
        pieces_q=word(q,r'сколько (?:там |в нем |в порции )?(?:кусоч\w*|шт\w*)|неше дана|канша дана|по сколько штук')
        if focused and not (explicit_add or refs or compare or brand or more or taste) and (
                (sauce_q and topic in ('sauce','')) or (not topic and (pieces_q or ingredient_q and (attrs or exists)))):
            i=self.byid[focused]
            if conflict(i):return self._guide_detail(s,i)
            g.rows=g.rows or (i.id,);g.focus=i.id;g.last_mode='detail'
            g.readonly=not self._guide_available(s,i)
            chips=[say('Что внутри?','Ішінде не бар?')]
            if not g.readonly:chips.append(say('Добавь одну порцию','Бір порция қос'))
            self._guide_buttons(s,*chips)
            source=self.menu.text[i.id]
            if pieces_q:
                count=re.search(r'\b(?:\d+|два|три|четыре|шесть|восемь|десять|двенадцать)\s*(?:шт\w*|кусоч\w*|дана)\b',norm(i.portion)+' '+source)
                if count:
                    return card(i,True)+'\n'+say('В меню указано «','Мәзірде «')+count[0]+say('».','» деп көрсетілген.')
                return card(i,True)+'\n'+say('Количество штук в порции не указано. Могу уточнить у оператора.',
                                           'Бір порцияда қанша дана бар екені жазылмаған. Оператордан нақтылауға болады.')
            wanted=tuple(a for a in attrs if a in ATTRS)
            if sauce_q:
                found=bool(re.search('соус|сацебели|ткемали|терияки',source))
            else:found=bool(wanted and self.menu.matches(i,wanted))
            if not found:
                return i.name+say(' — по описанию точно сказать не могу. Полный состав нужно уточнить у кухни.',
                                  ' — сипаттамадан нақты айта алмаймын. Толық құрамын асханадан нақтылау керек.')
            text=self.menu.note(i,s.language,long=True)
            if sauce_q and not re.search('соус|тұзды|сацебели|ткемали|терияки',text.lower()) or (
                    wanted and s.language=='ru' and not all(re.search(ATTRS[a][1],norm(text)) for a in wanted)):
                text=(i.composition or i.description).strip().rstrip('.')
                if s.language=='kk':text='Мәзірде «'+text+'» деп жазылған'
            if sauce_q:
                sauces=[
                    ('медово горчич','Здесь медово-горчичный соус.','Бұған бал мен қыша қосылған тұздық беріледі.'),
                    ('соусом унаги|соус унаги','Здесь соус унаги.','Унаги тұздығы қосылады.'),
                    ('сырн\\w* соус','Здесь сырный соус.','Ірімшік тұздығы қосылады.'),
                    ('соусом карри|соус карри','Здесь соус карри.','Карри тұздығы қосылады.'),
                ]
                for pattern,ru,kk in sauces:
                    if re.search(pattern,source):return say(ru,kk)+' '+i.name+' · '+i.restaurant+'.'
            return i.name+' · '+i.restaurant+'\n'+say('Да. ','Иә. ')+text+'.'
        if focused and re.fullmatch(r'(?:а )?(?:это|он|ол|бул|осы) (?:точно |тоже )?(?:суши|японский ролл|жапон ролл)(?: ма| ме| ба| бе)?',q):
            i=self.byid[focused]
            if 'wrap' in self.menu.kind[focused]:
                answer=say('Это ролл-закуска. ','Бұл орама тіскебасар. ')
            elif 'sushi' in self.menu.kind[focused]:
                answer=say('Да, это японский ролл. ','Иә, бұл жапон роллы. ')
            else:answer=say('В меню это другая категория. ','Мәзірде бұл басқа санатқа жатады. ')
            return answer+self._guide_detail(s,i)
        if g.active and focused and word(q,r'почему|неге|какой он на вкус|какой на вкус|кандай дам|за что|чем хорош|ол дамди ме|он вкусный|она вкусная') and not self.menu.exact(q):
            i=self.byid[focused]
            if conflict(i) or not self._guide_available(s,i):return self._guide_detail(s,i)
            self._guide_buttons(s,say('Что внутри?','Ішінде не бар?'),say('Добавь одну порцию','Бір порция қос'))
            return self._pick_reason(s,i)+'\n'+self.menu.note(i,s.language)+'.'
        if word(q,r'во всех ресторанах|других ресторанах|барлык мейрамханалар\w*'):kinds=True
        if g.active and q in ('не нравится','не то','не хочу это','не подходит','унамады','баскасын берши','что то другое','давай другое') and g.pool:
            if g.offset<len(g.pool):return self._guide_list(s,[],more=True)
            return self._elsewhere(s,q,budget,people)
        if g.active and not (kinds or exists or taste or compare or detail or stats or odd or cheap or more or price or weight or spice or topic or attrs or refs or explicit_add or brand):
            if '?' in raw and not self.menu.exact(q) and not re.match(r'^(?:а )?(?:с|со|из) (?!этим|тем|ним|ней)',q) and not word(q,r'бюджет|канша калды|сколько осталось'):
                g.unclear+=1
                self._guide_buttons(s,say('Другое заведение','Басқа мейрамхана'),say('Что вкуснее?','Қайсысы дәмдірек?'))
                if g.unclear==1:
                    return say('Не совсем понял вопрос. Вы хотите узнать о блюде, другом заведении или доставке?',
                               'Сұрағыңызды толық түсінбедім. Тағам, басқа мейрамхана немесе жеткізу туралы сұрадыңыз ба?')
                return say('Ваш выбор сохранил. Попробуйте «где дешевле?», «что внутри первого?» или «сколько стоит доставка?».',
                           'Таңдауыңыз сақталды. «Қайда арзан?», «біріншісінің құрамы» немесе «жеткізу қанша?» деп жазып көріңіз.')
            if g.topic and re.match(r'^(?:а )?(?:с|со|из) ',q) and self._unknown_modifier(re.sub(r'^а ','',q),g.topic):
                return self._guide_miss(s,g.topic)
            if '?' not in raw and not self.menu.exact(q):return None

        venue=brand or (g.venue if g.active and (not topic or topic==g.topic) else '')
        if not venue and s.cart and len(self.groups(s))==1:venue=next(iter(self.groups(s)))
        if not venue and not s.cart and s.requested_rest and (not g.active or not g.venue):venue=s.requested_rest
        if word(q,r'везде|всех ресторанах|других ресторанах|барлык мейрамханалар\w*'):venue=''
        named=self.menu.exact(q,topic,brand)
        if named and not topic and g.active and attrs and not detail and not compare and all(g.topic not in self.menu.kind[i.id] for i in named):
            named=[]
        if not named and topic in ('roll','sushi') and not word(q,r'суши'):
            named=self.menu.exact(q,'roll',brand)
        if named and topic and not detail and (kinds or exists or taste or odd) and all(TOPIC_RE[topic].fullmatch(self.menu.names[i.id]) for i in named):
            named=[]
        if named and not topic and (g.topic or base):
            related=[i for i in named if g.topic in self.menu.kind[i.id] or i.id in ref_ids]
            if related:named=related
        if g.active and ref_ids and not brand and not (kinds or compare or attrs) and (not topic or topic==g.topic):
            # Resolve a short name like «Цезарь» against what was actually just shown.
            nick=re.sub(r'^(?:(?:а|и|этот|эта|что|такое|ролл|про|расскажи|добавь|беру|подробнее|хочу|есть|ли|у|вас) )+','',q).strip()
            if len(nick)>3:
                recent=[self.byid[k] for k in ref_ids if ' '+nick+' ' in ' '+self.menu.names[k]+' ']
                if len(recent)==1 and (named or not explicit_add):named=recent
        if venue:
            same=[i for i in named if i.restaurant==venue]
            if same:named=same
            elif named and not brand and (detail or compare or taste):venue=''
        if named:named.sort(key=lambda i:(not self._guide_available(s,i),i.price))
        if any(i.id in ref_ids for i in named):
            named.sort(key=lambda i:ref_ids.index(i.id) if i.id in ref_ids else 999)
        if not named and not topic and not followup and (exists or kinds) and not (odd or taste or detail or stats or cheap):
            return None

        indices=[n-1 for n in refs if 1<=n<=len(ref_ids)]
        by_ref=[self.byid[ref_ids[n]] for n in indices]
        ref_request=bool(refs) and not budget and not (word(q,r'порци\w*|человек\w*|адам\w*|штук\w*|дана') and not indices)
        if g.active and explicit_add:
            if word(q,r'обе|оба|все|барин|екеуин') and len(g.rows)>1:
                return say('Добавляйте по одной позиции, чтобы я проверил сумму. С какой начать?',
                           'Соманы тексеру үшін бір-бірден қосайық. Алдымен қайсысын аламыз?')
            target=named[:1] or by_ref
            if not target and not refs and focused and not topic and not attrs:
                if re.fullmatch(r'(?:(?:да|ну|тогда|все|иа|ия|жаксы|ок|жарайды|мен|давай|добавь|добавить|хочу|беру|возьму|его|ее|этот|эту|это|такой|такую|тот|по|один|одну|две|два|три|себетке|соны|оны|осыны|мынаны|мынау|осы|сол|бир|екеу\w*|еки|уш|порци\w*|дана|штук\w*|шт|выбираю|кос\w*|алам\w*|берши|закажу|в|корзину|[0-9]+)\s*)+',q):
                    target=[self.byid[focused]]
            if not target and not refs and len(g.rows)==1 and not topic and q in ('добавь','беру','давай','кос','аламын'):
                target=[self.byid[g.rows[0]]]
            if len(target)==1:
                n=count_for_order(q)
                return self._guide_add(s,target[0],n,t,raw)
            if not topic or ref_request:
                self._guide_buttons(s,say('Подробнее 1','Толығырақ 1'))
                return say('Какое именно блюдо добавить? Напишите его название или номер из списка.',
                           'Қай тағамды қосайын? Атауын немесе тізімдегі нөмірін жазыңыз.')
            return None
        if g.active and ref_request and not by_ref and not named:
            self._guide_buttons(s,say('Подробнее 1','Толығырақ 1'))
            return say('Такого номера в списке нет. Можете написать название блюда.',
                       'Тізімде ондай нөмір жоқ. Атауын жаза аласыз.')
        if more and g.pool and not (topic and topic!=g.topic) and not (attrs or named or odd or cheap or brand or compare):
            return self._guide_list(s,[],more=True)
        if g.active and not (kinds or exists or detail or taste or compare or stats or odd or cheap or price or weight or spice or more or ref_request or attrs or brand):
            if not named and not topic:
                self._guide_buttons(s,say('Сравни 1 и 2','1 мен 2 салыстыр') if len(g.rows)>1 else say('Что внутри?','Ішінде не бар?'))
                return no_such_detail(s)
            if word(q,r'хочу|на двоих|подберите|керек') and (people or budget):return None

        # Compare references, two named dishes or the most recent item and its alternative.
        if named and (compare or taste) and word(q,r'или|и|между|немесе|мен|жане|пен|салыстыр\w*|сравн\w*'):
            if not topic:
                available_topics=set().union(*(self.menu.kind[i.id] for i in named))
                if 'roll' in available_topics:
                    named=[i for i in named if 'roll' in self.menu.kind[i.id]]
            named.sort(key=lambda i:q.find(re.sub('^ролл ','',self.menu.names[i.id])))
        exact_choice=named or (by_ref if ref_request else [])
        if compare and focused and len(exact_choice)==1 and focused!=exact_choice[0].id and not word(q,r'или|либо|немесе'):
            exact_choice=[self.byid[focused],exact_choice[0]]
        if focused and not topic and not named and word(q,r'сколько|цена|стоимость|канша\w*') and word(q,r'порци\w*|шт\w*|дана\w*|тенге\w*|человек\w*|адам\w*|двоих|троих'):
            n=people or count_for_order(q)
            if 1<=n<=50:g.people=n
        if not exact_choice and not topic and focused and (detail or price or weight or (spice and not (word(q,MILD) or exists or kinds or word(q,'острые|поострее'))) or word(q,r'он|она|оно|ол|его|ее|онын')) and not compare:
            exact_choice=[self.byid[focused]]
        if not exact_choice and not topic and not g.active and len(base)==1 and (detail or spice or taste or price):
            exact_choice=[self.byid[base[0]]]
        if exact_choice and not (compare or (taste and len(exact_choice)>1)) and not (kinds and not detail and not ref_request and not named):
            i=exact_choice[0]
            if i.restaurant in s.blocked:
                return self._guide_miss(s,topic,say('Этот ресторан исключён по вашей просьбе.','Бұл мейрамхананы өзіңіз алып тастадыңыз.'))
            old=g.topic
            if budget:g.limit=budget
            if price and people and word(q,r'двоих|троих|адам\w*|чел\w*|киси\w*|на [1-9]\d?'):
                g.people=people
            g.topic=topic or (old if old in self.menu.kind[i.id] else next((k for k in ('wrap','roll','doner','pizza','burger','plov','dessert','soup','salad') if k in self.menu.kind[i.id]),''))
            if old!=g.topic:g.attrs=();g.pool=();g.venue=brand or ''
            self.popular[i.name[:80]]+=1
            return self._guide_detail(s,i,spice,composition,price_only=price and not (spice or detail or taste))
        if not topic and not named and detail and not (taste or compare) and not refs:
            if ref_ids and len(ref_ids)>1:
                g.rows=tuple(ref_ids);g.last_mode='clarify'
                self._guide_buttons(s,*[say(f'Подробнее {k+1}',f'Толығырақ {k+1}') for k in range(min(3,len(ref_ids)))])
                return say('О каком блюде рассказать?','Қай тағам туралы айтайын?')+'\n'+'\n'.join(f'{k+1}. '+self.byid[key].name for k,key in enumerate(ref_ids[:6]))
            return self._guide_miss(s,'',no_such_detail(s))

        if not topic and not named and not (taste or compare or odd or stats or cheap or attrs or ref_request or g.active):
            return None
        if not topic and not named and not refs and not g.active and not base and word(q,r'какой бюджет|бюджет канша|канша калды'):return None
        if g.active and not topic and not named and word(q,r'бюджет|канша калды|сколько осталось') and not (taste or cheap or more or kinds):return None

        old_topic=g.topic
        if named and compare and not topic:
            shared=set.intersection(*(self.menu.kind[i.id] for i in named))
            topic=next((k for k in ('roll','doner','pizza','burger','plov','dessert','soup','salad') if k in shared),'')
        topic=topic or g.topic
        if not topic and base and not g.active and not odd:
            prior_kinds=set.intersection(*(self.menu.kind[k] for k in base))
            topic=next((k for k in ('doner','roll','pizza','burger','plov','dessert','salad','soup') if k in prior_kinds),'')
        if not topic and not named and not ref_ids and not (odd or taste or stats or cheap or compare):
            return self._guide_miss(s,'',no_such_detail(s))
        skip_fish=word(q,FISHFREE)
        if skip_fish:attrs=tuple(a for a in attrs if a!='fish')
        if old_topic!=topic or brand and brand!=g.venue:
            g.venues_seen=();g.exhausted=0
            g.attrs=();g.skip_fish=False;g.limit=None;g.unusual=False
        g.topic=topic;g.venue=venue or '';g.check_elsewhere=False
        if budget:g.limit=budget
        if people and word(q,r'двоих|троих|адам\w*|чел\w*|гост\w*|еки кис\w*|нас'):g.people=people
        if attrs and not exact_choice:
            group={'beef','chicken','salmon','fish','lamb','prawn','crab','eel'}
            remove=set()
            if group.intersection(attrs):
                remove.update(group)
                if {'fish','salmon','crab','eel','prawn'}.intersection(attrs):g.skip_fish=False
            if set(attrs)&{'mild','spicy'}:remove.update(('mild','spicy'))
            g.attrs=tuple(unique([a for a in g.attrs if a not in remove]+list(attrs)))
        if skip_fish:g.skip_fish=True
        if word(q,r'любые|без фильтров|все виды|барлык тур\w*|без разницы'):g.attrs=();g.skip_fish=False;g.limit=None
        g.unusual=odd
        self.popular[(topic or ('Необычное' if odd else 'Совет'))[:80]]+=1

        pool=list(self.menu.tags.get(topic,[])) if topic else [i for i in self.items if not i.accessory and i.category not in ('Соусы','Гарнир','Гарниры','Хлеб','Напитки')]
        preference=()
        by_question=bool(exact_choice and (compare or taste))
        if by_question:
            pool=exact_choice
            preference=tuple(i.id for i in pool)
        elif (taste or compare or stats) and not (odd or attrs or cheap or brand or topic_for(q)) and ref_ids:
            ids=unique(([focused] if focused else [])+ref_ids)
            if len(ids)<2:ids=unique(ids+[k for k in g.prior if not topic or topic in self.menu.kind[k] or (topic=='wrap' and 'roll' in self.menu.kind[k])])
            pool=[self.byid[k] for k in ids]
            preference=tuple(ids)
            if len(pool)<2 and topic:pool+=self.menu.tags.get(topic,[])
        elif not topic and not (odd or taste or stats or cheap or compare) and not ref_ids:
            return self._guide_miss(s,'')
        cross_topics=[k for k in ('roll','doner','durum','plov','lagman','manti','pizza','burger','ramen','besh','soup','salad','steak') if TOPIC_RE[k].search(q)]
        if not by_question and self._unknown_modifier(q,topic) and not (compare and len(cross_topics)==2):
            return self._guide_miss(s,topic,say('Именно такого варианта в меню не нашёл. Могу показать другие виды.',
                                             'Мәзірден дәл осындай нұсқа таппадым. Басқа түрлерін көрсете аламын.'))
        if compare and len(cross_topics)==2 and not by_question:
            cross_topics.sort(key=lambda k:TOPIC_RE[k].search(q).start())
            pool=[i for k in cross_topics for i in self.menu.tags[k]]
        known=self._matching(s,g,pool,topic,venue,by_question)
        if not known:
            why=say('По этим условиям в меню'+(' '+venue if venue else '')+' совпадений не нашёл.',
                    (venue+' ' if venue else '')+'мәзірінен осы шарттарға сай нұсқа табылмады.')
            if g.skip_fish or s.veg_count:why+=say(' Полный состав лучше уточнить у кухни.',' Толық құрамын асханадан нақтылаған дұрыс.')
            if 'spicy' in g.attrs:why+=say(' Пометки «острое» у подходящих блюд нет.',' Сәйкес тағамдарда «ащы» белгісі жоқ.')
            if topic=='pizza' and 'pineapple' in g.attrs and not s.veg_count:
                # Suggest a different real pizza only if the requested topping isn't offered.
                candidates=self.menu.tags['pizza']
                if not any(self.menu.matches(i,('pineapple',)) for i in candidates):
                    why=say('Пиццу с ананасами в меню группы не нашёл.', 'Мәзірден ананас қосылған пицца таппадым.')
                    options=[i for i in candidates if 'маргарита' in self.menu.names[i.id]
                        and i.restaurant not in s.blocked and self._guide_available(s,i)
                        and not conflict(i) and (not s.cart or i.restaurant in self.groups(s))
                        and (s.restriction!='nonspicy' or is_mild(i))
                        and all(b is None or i.price<=b for b in (s.budget,g.limit))]
                    if options:
                        alt=min(options,key=lambda i:(i.price,i.restaurant!='Wok Point'))
                        self.missing['pizza']+=1
                        s.guide=Guide(active=True,topic=topic,limit=g.limit)
                        return why+say(' Другой вариант — ',' Басқа нұсқа — ')+self._guide_detail(s,alt)
            if venue and topic and not brand and s.cart and any(i.restaurant!=venue and not conflict(i)
                    and i.restaurant not in s.blocked and self._guide_available(s,i)
                    and self.menu.matches(i,g.attrs) for i in self.menu.tags[topic]):
                msg=self._guide_miss(s,topic,why)
                s.guide.attrs=g.attrs
                s.guide.check_elsewhere=True
                s.guide.skip_fish=g.skip_fish
                self._guide_buttons(s,say('Во всех ресторанах','Барлық мейрамханалардан'))
                return msg+say(' Посмотреть в других ресторанах?',' Басқа мейрамханалардан қарайын ба?')
            return self._guide_miss(s,topic,why)
        available=[i for i in known if self._guide_available(s,i)]
        g.readonly=not bool(available)
        rows=available or known
        notice=''
        cap=min((b for b in (s.budget,g.limit) if b is not None),default=None)
        if cap is not None:
            affordable=[i for i in rows if i.price<=cap]
            if not affordable:
                low=min(rows,key=lambda i:i.price)
                return self._guide_miss(s,topic,say(f'До {money(cap)} таких позиций нет. Самая низкая цена за порцию — {card(low)}.',
                    f'{money(cap)} сомасына мұндай тағам жоқ. Ең арзан бір порция — {card(low)}.'))
            rows=affordable
            n=g.people or s.people or 1
            if n>1 and (taste or odd or stats) and not by_question:
                fits=[i for i in rows if i.price*n<=cap]
                if fits:rows=fits
                else:notice=say(f'На {n} порций бюджета не хватит. Ниже цены за одну порцию.',
                                f'{n} порцияға бюджет жетпейді. Төмендегі баға бір порцияға берілген.')
        if compare and len(cross_topics)==2 and not by_question:
            pair=[]
            for key in cross_topics:
                options=[i for i in rows if key in self.menu.kind[i.id] and i not in pair]
                if not options:
                    return self._guide_miss(s,topic,say('Не нашёл подходящих блюд из обеих категорий для сравнения.',
                                                       'Екі санаттан да салыстыруға лайық тағам табылмады.'))
                pair.append(self._rank_guide(s,options,cheap)[0])
            g.topic=''
            return self._guide_compare(s,pair,stats,True)
        ranked=self._rank_guide(s,rows,cheap,preference)
        if word(q,r'сам\w+ дорог\w+|дороже всего|ен кымбат\w*'):
            return self._guide_detail(s,max(rows,key=lambda i:i.price),price_only=True)
        if (compare or taste or stats) and not (odd or kinds and topic_for(q) and not compare or cheap):
            return (notice+'\n' if notice else '')+self._guide_compare(s,ranked,stats,by_question)
        return self._guide_list(s,ranked,exists=exists and not kinds,cheap=cheap,tasty=taste,notice=notice)

    def _unknown_modifier(self,q,topic):
        """Check unsupported fillings and simple names without guessing a substitute."""
        if topic not in TOPIC_RE:return False
        part=TOPIC_RE[topic].search(q)
        rest=q[part.end():].strip() if part else re.sub(r'^а ','',q.strip())
        if not rest:return False
        if rest.startswith(('с ','со ','из ')):
            if word(rest,r'собой|доставкой|напитк\w*|каким\w*|чем|начинк\w*|чего|кем|них|этого|меню|этой|категории|ролл|донер'):return False
            if not preferences(rest) and not self.menu.exact(q,topic):return True
        if not part or topic not in ('roll','sushi','wrap','doner','pizza','burger'):return False
        if preferences(rest) or self.menu.exact(q,topic):return False
        if word(rest,r'суши|ролл|донер|у вас|у тебя|знаете|посоветуете|предлагаете|такой|самый|самые|подешевле|на|до|за|в|из|по|для|мне|тенге|тг|сегодня|сейчас|пожалуйста|плиз|вообще|другие|можно|доступн\w*|жане|мен|жок|па|керек|ба|кош|берш\w*|барлы\w*|канша|екен|алып|или|и|бола\w*'):return False
        if any(word(rest,p) for p in (VARIETY,EXISTS,TASTE,COMPARE,DETAIL,MORE,LOW,ODD,PRICE,WEIGHT,HOT)):return False
        return bool(re.fullmatch(r'[а-яa-z]+(?: [а-яa-z]+){0,2}',rest))
