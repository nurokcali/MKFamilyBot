"""Short questions and changes of mind during a menu search or checkout.
Quotes are not orders. Store catalog ids only, and reprice before every edit.
"""
import re
from dataclasses import dataclass
from datetime import timedelta
from copy import deepcopy
from catalog import REST, money, norm, delivery_cost
from brands import brand_parts
from drink_types import SPECIAL, drink_type, product_types
from recommendation import in_category
from dialogue import drink_request, checkout

OTHER = re.compile(
    r'\b(?:баска(?:ша)?(?: бир)? (?:вариант|нуска|тагам|ас|тамак|табу|усын|тандау|мейрамхана|ресторан|танда)\w*'
    r'|тагы (?:не|кандай|бир|баска|нуска|вариант)\w*|озге (?:нуска|вариант)\w*|баскасы\w*'
    r'|друг\w* (?:вариант|набор|блюд|меню|ужин|выбор|ресторан|обед)\w*|другое|альтернатив\w*'
    r'|что (?:нибудь )?еще|еще (?:что|один вариант|вариант\w*|предлож\w*)|покажи еще|еще есть|замени подборку)\b')
def alternative(t):
    return bool(OTHER.search(t)) or t in ('баска','баска бар ма','баска барма','баска не бар','тагы бар ма','тагы барма','баска кандай бар','еще что есть','тагы','еще','другие','не нравится','унамады','баскасын корсет')

WATER=r'вод(?:а|у|ой|ы|ичк[ауи]|ички|ичкой)|су(?:ды|дын|мен|дан|га|ым)?|минералк[ауи]|ауызсу|water'
WATER_BRANDS = {'turan':r'туран|turan','bon':r'бон ?аква|bon ?aqua|bonaqua','borjomi':r'боржоми|borjomi'}
TYPES={
    'cola':r'кол[ауы]|кок[ау] кол[ауы]|coca cola|cola',
    'juice':r'сок(?:а|и|ов)?|шырын\w*',
    'tea':r'ча[йяю]|шай\w*','ayran':r'айран\w*','lemonade':r'лимонад\w*',
    'coffee':r'кофе|кофе[мй]|капучино|латте|американо|эспрессо',
}
NAMES={'water':WATER,**WATER_BRANDS,**TYPES}
def contains(text,pat):
    return bool(re.search(r'\b(?:'+pat+r')\b',text))

def beverage(text):
    specific = drink_type(text)
    if specific in SPECIAL:return specific
    for key,pat in WATER_BRANDS.items():
        if contains(text,pat):return key
    if contains(text,WATER) or contains(text,r'субар\w*|суын|суды|газсыз|суы|суменен|суга'):return 'water'
    for key,pat in TYPES.items():
        if contains(text,pat):return key
    if drink_request(text) or contains(text,'ишуге|шолдеп|ишким|пить|запить|ішетінге'):return 'drink'
    return ''

def gas_type(t):
    if contains(t,r'газсыз\w*|газ жок|без газа|без газов|негаз\w*|не газ\w*|б г|безгаз\w*'):return 'still'
    if contains(t,r'газды\w*|с газом|газиров\w*|газ|с г'):return 'sparkling'
    return ''

def fits_drink(i,kind,gas=''):
    if kind in SPECIAL:return kind in product_types(i) and not gas
    if not in_category(i,'напиток'):return False
    n=norm(i.name)
    if kind=='water':
        match=contains(n,WATER) or any(contains(n,p) for p in WATER_BRANDS.values())
    elif kind=='drink':match=True
    else:match=contains(n,NAMES[kind])
    return match and (not gas or gas_type(n)==gas)

def qty_for(t,people,default=1):
    if contains(t,'каждому|на каждого|аркайсымызга|ар адамга|бир бирден|адам басына|по одному'):return people or 1
    n=re.search(r'\b(\d{1,3})(?:еу|ау|дан|ден|шт)?\b(?! *(?:мл|тг|тенге|кг|л|минут))',t)
    if n:return int(n[1])
    for num,pat in enumerate(('бир|биреу\\w*|одн\\w*|один','еки|екеу\\w*|две|два','уш|ушеу\\w*|три','тортеу\\w*|четыре'),1):
        if contains(t,pat):return num
    return default

@dataclass
class DrinkOffer:
    key:str
    qty:int
    kind:str
    gas:str
    shown:tuple
    exceeded:bool=False

def detail(i):
    portion=re.sub(r'(\d)(мл|литр|л)\b',r'\1 \2',i.portion or '')
    return i.name+(f' ({portion})' if portion else '')+' — '+money(i.price)

def direct_add(t):
    return contains(t,r'добавь(?:те)?|добавляй|положи\w*|клади|возьму|беру|кос(?:шы|шыгыз|ыныз|ып|а сал|айык|сай|а кой)?|салып жибер|алам(?:ын)?|себетке сал')

class Conversation:
    def _resume(self,s,prefix):
        say=s.say
        if s.stage=='confirm':return prefix+'\n'+self._summary(s)
        if s.stage=='upsell':
            s.stage='method';s.upsell_id=None;s.upsold=True
        prompts={
            'method':say('Как удобнее получить заказ — доставка или самовывоз?','Өзіңіз алып кетесіз бе, әлде жеткізіп берейік пе?'),
            'zone':say('По городу или за город?','Қала ішінде ме, әлде қала сыртында ма?'),
            'address':say('Выберите тестовый адрес DEMO-1 или DEMO-2.','Сынақ мекенжайын таңдаңыз. DEMO-1 немесе DEMO-2.'),
            'time':say('К какому времени приготовить?','Қай уақытқа дайындайық?'),
            'payment':say('Как оплатите в демо — картой или наличными?','Картамен төлейсіз бе, әлде қолма-қол ма?'),
        }
        return (prefix+'\n'+prompts.get(s.stage,'')).strip()

    def _beverages(self,s,restaurants,kind,gas='',avoid=()):
        now=self.clock()
        ready=s.requested_at or now+timedelta(minutes=60)
        return sorted((i for i in self.items if i.restaurant in restaurants and i.id not in avoid
                       and i.restaurant not in s.blocked and REST[i.restaurant].available(now,ready)
                       and fits_drink(i,kind,gas) and (s.restriction!='nonspicy' or self._safe(i))),
                      key=lambda i:(i.price,i.id))

    def _offer(self,s,offer,add=False,details=None):
        i=self.byid[offer.key];n=offer.qty;say=s.say
        if not 1<=n<=50:return say('Сколько штук нужно? От 1 до 50.','Қанша дана керек? 1-ден 50-ге дейін таңдаңыз.')
        groups=self.groups(s)
        now=self.clock()
        if i.restaurant not in groups or not REST[i.restaurant].available(now,s.requested_at or now+timedelta(minutes=60)):
            s.extra=None
            return say('Сейчас этот напиток недоступен. Корзину оставил как есть.','Қазір бұл сусынды қосу мүмкін емес. Себет өзгерген жоқ.')
        groups[i.restaurant]+=n*i.price
        details=details or {}
        method=details.get('method')
        delivery=(method=='доставка' or (not method and s.method=='delivery'))
        zone={'за город':'outside','город':'city'}.get(details.get('zone'),s.zone)
        fee=sum(delivery_cost(v,zone)[0] for v in groups.values()) if delivery and zone else 0
        amount=sum(groups.values())+fee
        offer.exceeded=s.budget is not None and amount>s.budget
        price=money(amount)
        if fee:price=say('от '+price,'кемінде '+price)
        if add and not offer.exceeded:
            s.cart[i.id]=s.cart.get(i.id,0)+n
            s.upsold=True;s.upsell_id=None;s.extra=None
            msg=say(f'Добавил {i.name} × {n}. Итого {price}.',f'{i.name} × {n} қостым. Барлығы {price}.')
            if details and s.stage in ('upsell','method','zone','address','time','payment'):
                if s.stage=='upsell':s.stage='method'
                if method and s.stage in ('zone','address') and method=='самовывоз':
                    s.stage='method';s.zone=s.address=''
                    s.pending.pop('zone',None);s.pending.pop('address',None)
                s.pending.update(details)
                if s.stage in s.pending:return self._advance(s,[msg])
            return self._resume(s,msg)
        s.extra=offer
        first=say(f'В {i.restaurant} есть ',f'Иә, {i.restaurant} мәзірінде бар. ')+detail(i)+'.'
        if s.language=='kk' and offer.kind in ('water',*WATER_BRANDS):
            tag={'still':'газсыз ', 'sparkling':'газдалған '}.get(gas_type(norm(i.name)),'')
            first=f"Иә, {i.restaurant} мәзірінде {tag}су бар. {detail(i)}."
        if offer.key in s.cart:
            first+=say(f' В корзине уже {s.cart[i.id]} шт.',f' Себетте қазір {s.cart[i.id]} дана бар.')
        msg=first+say(f' Если добавить {n} шт., получится {price}.',f' {n} дана қоссақ, барлығы {price} болады.')
        if fee:msg+=say(' Это с минимальной доставкой.',' Бұған жеткізудің ең төменгі ақысы кіреді.')
        if offer.exceeded:
            excess=money(amount-s.budget)
            msg+=say(f' Это на {excess} выше бюджета. Пока ничего не добавил.',f' Бюджеттен {excess} асып кетеді. Әзірге қоспадым.')
            s.quick_replies=[say('Без добавок','Қоспай-ақ қояйық'),say('Другие напитки','Басқа сусын'),f'Бюджет {amount}']
            if add:
                return say(f'Нужно увеличить бюджет до {price}. Если согласны, напишите «бюджет {amount}». Пока корзину не менял.',f'Бұл үшін бюджет {price} болуы керек. Келіссеңіз, «бюджет {amount}» деп жазыңыз. Себет әзірге өзгерген жоқ.')
        else:
            msg+=say(' Добавить?',' Қосайын ба?')
            s.quick_replies=[say('Добавь','Қос'),say('Не надо','Керек емес'),say('Другие напитки','Басқа сусын')]
        return msg

    def _drink_turn(self,s,t,raw,yes,no):
        say=s.say
        previous=s.extra
        s.extra=None
        details=checkout(t,raw)
        # A time, address or volume must never be counted as bottles.
        qty_text=re.sub(r"\bdemo [12]\b|\b\d{1,2} [0-5]\d\b|\b\d+ *(?:мл|л|литр\w*)\b","",t)
        brand,body=brand_parts(t)
        kind=beverage(body)
        gas=gas_type(body)
        if not kind and gas and previous:kind=previous.kind
        if previous and not kind:
            if t in no or t in ('без добавок','коспай ак кояйык','коспа','коспашы','жок кос па','оставь как есть','не добавляй','су керек емес','без воды','жок керек емес'):
                return self._resume(s,say('Хорошо, оставил корзину без изменений.','Жақсы, себетті сол күйі қалдырдым.'))
            if t in yes or direct_add(t) or re.fullmatch(r'(?:\d{1,2}|екеу\w*|биреу\w*|ушеу\w*|две|два|одну)(?: шт| дана)?',t):
                previous.qty=qty_for(qty_text,s.people,previous.qty)
                return self._offer(s,previous,True,details)
        if not kind:return None
        if contains(body,r'убери\w*|удали\w*|алып таста\w*|убрать|ошир\w*'):
            if not s.cart:return None
            found=[k for k in s.cart if fits_drink(self.byid[k],kind,gas) and (not brand or self.byid[k].restaurant==brand)]
            if not found:return say('Такого напитка в корзине нет.','Себетте ондай сусын жоқ.')
            if len(found)>1:return say('Какой напиток убрать?','Қай сусынды алып тастайын?')+' '+', '.join(self.byid[k].name for k in found)
            key=found[0];n=qty_for(body,s.people,s.cart[key])
            if not 1<=n<=s.cart[key]:return say('Проверьте количество.','Дана санын тексеріңіз.')
            s.cart[key]-=n
            if not s.cart[key]:del s.cart[key]
            s.restaurant=next(iter(self.groups(s)),None)
            if not s.cart:
                s.stage='intake';s.method=s.zone=s.address=s.payment=s.requested_time='';s.requested_at=None;s.pending.clear()
                return say('Корзина пуста.','Себет бос.')
            return self._resume(s,say('Убрал. Осталось на ','Алып тастадым. Себетте ')+money(self.total(s))+'.')
        if contains(body,r'не надо|керек емес|коспа\w*|не хочу|без воды|не добав\w*|кажет емес'):
            if s.cart:return self._resume(s,say('Оставил заказ без изменений.','Тапсырысты өзгертпедім.'))
            return None
        if not s.cart:
            # Leave combined food requests and replies with a budget to the meal planner.
            if kind=='drink' or re.search(r'\d{3,}|\d *[кk]\b|ужин|обед|тамак|адам|завтрак|десерт|торт|пицц|донер|ролл|плов|салат| и | жане | мен ',body):return None
            if not (kind in ('water',*WATER_BRANDS) or contains(body,r'бар\w*|канша|сколько|есть|почем|цена')):return None
            venues=([brand] if brand else list(dict.fromkeys(n for n,_ in s.options)) or ([s.requested_rest] if s.requested_rest else list(REST)))
            items=self._beverages(s,venues,kind,gas)
            if not items:return say('В доступном меню такой напиток не нашёл.','Қолжетімді мәзірден ондай сусын таппадым.')
            if s.options:
                lines=[]
                for j,(r,cart) in enumerate(s.options,1):
                    d=next((i for i in items if i.restaurant==r),None)
                    if d:
                        total=self.group_total(cart)+d.price
                        line=f'{j}. {r} · {detail(d)}. '+say('С одной добавкой ','Біреуін қоссақ, ')+money(total)
                        if s.budget and total>s.budget:line+=say(' (выше бюджета)',' (бюджеттен асады)')
                        lines.append(line)
                return '\n'.join(lines) or say('Этого напитка нет в выбранных ресторанах.','Таңдалған мейрамханаларда ондай сусын табылмады.')
            n=qty_for(body,s.people)
            if not 1<=n<=50:return say('Нужно от 1 до 50 шт.','1-ден 50-ге дейін таңдаңыз.')
            choices=[i for i in items if s.budget is None or n*i.price<=s.budget][:3]
            if not choices:return say('Выше бюджета. Самый доступный вариант — ','Бюджеттен асады. Ең арзаны — ')+detail(items[0])
            s.options=[(d.restaurant,{d.id:n}) for d in choices]
            s.stage='proposal';s.quote=True;s.restaurant,s.proposal=s.options[0]
            return '\n'.join(f'{j}. {i.restaurant} · {detail(i)}'+(f' × {n} = {money(n*i.price)}' if n>1 else '') for j,i in enumerate(choices,1))+say('\nКакой добавить?','\nҚайсысын қосайын?')
        groups=list(self.groups(s))
        if brand and brand not in groups:
            return say('Сейчас в корзине заказ из ','Қазір себеттегі тапсырыс мына жерден — ')+', '.join(groups)+'.'
        avoid=previous.shown if previous and contains(t,r'баска\w*|друг\w*|еще|тагы') else ()
        venues=[brand] if brand else groups
        matches=self._beverages(s,venues,kind,gas,avoid)
        if not matches:
            msg=say('В меню '+', '.join(venues)+' не нашёл такого напитка.',', '.join(venues)+' мәзірінен ондай сусын таппадым.')
            if gas:msg+=say(' Выбрал только позиции, где наличие газа указано в меню.',' Газды не газсыз екені көрсетілген сусындарды ғана қарадым.')
            if s.stage in ('upsell','confirm'):s.pause_confirmation=True
            s.quick_replies=[say('Другие напитки','Басқа сусын'),say('Оставить как есть','Осыны қалдырайық')]
            return msg
        i=matches[0];qty=qty_for(qty_text,s.people)
        offer=DrinkOffer(i.id,qty,kind,gas,(*avoid,i.id))
        question='?' in raw or contains(body,r'канша|бар|барма|бола\w*|почем|сколько|есть|можно|ли|какая|какие|шамамен')
        reply=self._offer(s,offer,direct_add(body) and not question,details)
        if kind=='drink' and len(matches)>1 and s.extra:
            reply+=say('\nЕщё есть ','\nТағы бар — ')+', '.join(detail(d) for d in matches[1:3])+'.'
        return reply

    def _other_options(self,s,t):
        """Search a copy. Do not invalidate a valid choice on a failed search."""
        say=s.say
        old=s.options or ([(s.restaurant,s.cart)] if s.cart else [])
        if any(len({self.byid[k].restaurant for k in c})>1 for _,c in old):
            return say('Здесь несколько ресторанов. Какое блюдо заменить? Корзину сохранил.',
                       'Себетте бірнеше мейрамхананың тағамы бар. Қай тағамды ауыстырайық?')
        trial=deepcopy(s)
        trial.seen.update(s.preview_ids)
        trial.seen.update(k for _,cart in old for k in cart if not in_category(self.byid[k],'напиток'))
        if 'ресторан' in t or 'мейрамхана' in t:
            trial.requested_rest=None
        if not old and (not s.people or not s.budget):
            preview=self._preview(trial)
            if preview:
                s.seen=trial.seen;s.preview_ids=trial.preview_ids
                s.stage='budget' if s.people else 'people'
                if not s.people:
                    return preview+say('Цены за порцию. Если вас несколько, напишите, сколько человек.', 'Бағалар бір порцияға көрсетілген. Бірнеше адамға керек болса, санын жазыңыз.')
                return preview+say(f'Могу собрать набор на {s.people} чел. под вашу сумму.',f'{s.people} адамға бюджетіңізге сай жинақ құрастыра аламын.')
            return say('Других блюд по этим условиям пока нет. Изменим кухню или сумму?', 'Осы шарттарға сай басқа тағам таппадым. Ас түрін не бюджетті өзгертеміз бе?')
        if s.quote and old:
            # A price comparison must not turn into a random meal for one.
            ref=self.byid[next(iter(old[0][1]))]
            n=old[0][1][ref.id]
            cats={self.byid[k].category for _,cart in old for k in cart}
            now=self.clock()
            more=[i for i in self.items if i.category in cats and i.id not in trial.seen and
                  all(i.id not in cart for _,cart in old) and i.restaurant not in s.blocked and
                  (not s.requested_rest or i.restaurant==s.requested_rest) and
                  (not s.budget or i.price*n<=s.budget) and REST[i.restaurant].available(now,now+timedelta(minutes=60))
                  and (not s.restriction or self._safe(i)) and not s.veg_count]
            if len(cats)>1 or len(old[0][1])>1:more=[]
            if not more:return say('Других похожих позиций не нашёл. Предыдущий выбор сохранил.','Осыған ұқсас басқа тағам табылмады. Алдыңғы нұсқалар сақталды.')
            trial.options=[(i.restaurant,{i.id:n}) for i in sorted(more,key=lambda i:i.price)[:2]]
            reply=say('Из той же категории можно взять','Сол санаттан мына нұсқалар бар')+'\n'+'\n'.join(
                f'{j}. {r} · '+self.lines(cart).removeprefix('• ') for j,(r,cart) in enumerate(trial.options,1))
        else:
            trial.options=[];trial.stage='intake';trial.proposal={}
            trial.people=trial.people or 1
            last={r for r,_ in old}
            preferred=trial.excluded.copy()
            if not trial.requested_rest:trial.excluded.update(last)
            now=self.clock()
            if s.requested_at:
                blocked={n for n,r in REST.items() if not r.available(now,s.requested_at)}
                preferred.update(blocked);trial.excluded.update(blocked)
            def search(candidate):
                candidate.stage='intake';candidate.options=[]
                text=self._recommend(candidate)
                if candidate.stage!='proposal' or not candidate.options:return None
                if candidate.drinks and not any(any(in_category(self.byid[k],'напиток') for k in c) for _,c in candidate.options):return None
                return text
            reply=search(trial)
            if not reply and not contains(t,'ресторан|мейрамхана'):
                trial.excluded=preferred
                reply=search(trial)
            if not reply:
                snack=self._lighter(s,trial.seen)
                if snack:return snack
                if s.cart:
                    s.quick_replies=[say('Оставить как есть','Осыны қалдырайық'),say('Корзина','Себет')]
                return say('Больше подходящих наборов по этим условиям не нашёл. Текущий выбор сохранил. Можно изменить сумму или блюдо.',
                           'Осы шарттарға сай басқа жинақ таппадым. Бұрынғы таңдауыңызды сақтадым. Бюджетті немесе тағамды өзгертуге болады.')
        if s.cart:
            s.resume_stage=s.resume_stage or s.stage
            reply=say('Корзину пока не менял. Выберите номер для замены или напишите «назад».\n\n',
                      'Себет әзірге өзгерген жоқ. Ауыстыру үшін нөмірін жазыңыз. Қалдырғыңыз келсе, «артқа» деңіз.\n\n')+reply
            s.quick_replies=[str(j+1) for j in range(len(trial.options))]+[say('Назад','Артқа'),say('Другие варианты','Басқа нұсқа')]
        else:s.restaurant=trial.options[0][0]
        s.options=trial.options;s.stage='proposal';s.proposal=s.options[0][1];s.seen=trial.seen
        return reply

    def _back_to_cart(self,s):
        if s.resume_stage:
            s.stage=s.resume_stage;s.resume_stage='';s.options=[];s.proposal={};s.quote=False
        return self._resume(s,s.say('Оставил ваш заказ на ','Бұрынғы тапсырысыңызды қалдырдым. Барлығы ')+money(self.total(s))+'.')

    def _lighter(self,s,seen):
        """Optional small snack when a full dinner with drinks fails a hard budget."""
        if not ((s.dinner or s.lunch) and s.drinks and s.budget and s.people):return
        if s.veg_count or s.terms or s.meal_dessert or s.bundle:return
        now=self.clock()
        names,_=self._eligible(s,[r for r in REST if REST[r].available(now,now+timedelta(minutes=60))])
        avoid=set(seen) | set(s.cart) | {k for _,c in s.options for k in c}
        for d in self.items:
            if d.restaurant not in names or d.id in avoid or not norm(d.name).startswith('онигири'):continue
            if s.restriction=='nonspicy' and not self._safe(d):continue
            drinks=self._drinks(s,d.restaurant)
            if not drinks:continue
            drink=drinks[0];total=(d.price+drink.price)*s.people
            if total>s.budget:continue
            s.seen.update(avoid)
            if s.cart:s.resume_stage=s.resume_stage or s.stage
            s.proposal={d.id:s.people,drink.id:s.people}
            s.options=[(d.restaurant,s.proposal)];s.stage='proposal';s.quote=False
            if not s.cart:s.restaurant=d.restaurant
            s.quick_replies=[s.say("Да","Иә"),s.say("Другой вариант","Басқа нұсқа")]
            if s.cart:s.quick_replies.append(s.say("Назад","Артқа"))
            return s.say('В бюджет с напитками помещается лёгкий перекус. Это небольшие порции.',
                         'Осы бюджетке сусынмен бірге жеңіл тіскебасар алуға болады. Порциясы шағын.')+f'\n{d.restaurant} · {money(total)}\n'+self.lines(s.proposal)+'\n'+(
                s.say('Заменить текущий набор?', 'Қазіргі жинақты осыған ауыстырайын ба?') if s.cart else s.say('Подойдёт?', 'Осыны аламыз ба?'))
