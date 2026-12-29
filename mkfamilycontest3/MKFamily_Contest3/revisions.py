"""Follow-up messages. Keep an edit separate from consent to submit an order."""
import re
from catalog import money, REST
from dialogue import checkout
import schedule_rules as timing

# Neither a specific order number nor free text is used to look up an order.
STATUS = re.compile(
    r"(?:(?:покажи|проверь|проверить|обнови|обновить|какой|узнать|посмотреть) )?"
    r"(?:статус(?: (?:моего )?(?:заказа|запроса|заявки))?|где (?:мой )?заказ|что с (?:моим )?заказом|"
    r"приняли (?:мой )?заказ|тапсырыс(?:ым|тын|ымнын)? (?:кайда|куйи|мартебеси|статусы)|"
    r"тапсырыс(?:ты|ымды) кабылдады ма|мартебе(?:ни тексеру)?)"
)
LESS = re.compile(
    r"(?:(?:а |ал )?(?:можно |давай |давайте |что нибудь |есть |покажи |подбери |слишком )?)"
    r"(?:(?:что нибудь |немного )?(?:подешевле|дешевле|бюджетнее|по дешевле|дорого)|"
    r"арзан(?:дау|ырак|ын|ы)|тым кымбат|кымбат)(?: (?:вариант|нуска|пожалуйста|можно|есть|бар ма|болсын|керек|берш[и]?))*"
)

def guest_change(t,words):
    """A signed change in people, never in portions, money or option number."""
    suffix=r"(?:чел(?:овек\w*)?|гост\w*|адам\w*|киси\w*|конак\w*)"
    m=re.fullmatch(r"(?:к нам |нас |будет |бизге |бизге де )?(?:(?:прид[уе]т|присоедин[а-я]+|добавь|добавьте|добавится) )?"
                   rf"(еще|плюс|минус|убери|уберите|тагы|косымша) (\w+) {suffix}"
                   r"(?: (?:будет|будут|придет|придут|добавилось|келеди|косыл[а-я]+|кос[а-я]*|болады|пожалуйста))?",t)
    if not m:
        m=re.fullmatch(rf"(?:нас )?(?:будет )?на (\w+) {suffix} (меньше|больше)",t)
        if not m:return None
        n,direction=m.groups()
    else:
        direction,n=m.groups()
    value=int(n) if n.isdigit() else words.get(n)
    if value is None:return None
    return (-1 if direction in {"меньше","минус","убери","уберите"} else 1)*value


def tracking_buttons(s):
    return [s.say("Статус заказа","Тапсырыс мәртебесі"),s.say("Новый заказ","Жаңа тапсырыс")]


class Revisions:
    read_status = None

    def _track(self,s):
        say=s.say
        if s.language=='kk':
            label={'new':'оператор кезегінде','accepted':'оператор қабылдады','closed':'өтінім жабылды'}
        else:
            label={'new':'в очереди оператора','accepted':'оператор принял заявку','closed':'заявка закрыта'}
        if not s.order_id:
            return say("В этом диалоге ещё нет отправленной заявки.","Бұл диалогта әлі өтінім жіберілген жоқ.")
        status=self.read_status(s.order_id) if self.read_status else None
        if status not in label:
            return say("Не удалось проверить статус в очереди.","Кезектегі мәртебені тексере алмадым.")
        line=say("Тестовая заявка","Сынақ өтінімі")+f" №{s.order_id} — {label[status]}."
        if s.method and s.cart and s.requested_time:
            fee=sum(self.fees(s).values())
            value=money(self.total(s)+fee)
            line+=say(f"\nИтого {'от ' if fee else ''}{value}. Время по заявке — {s.requested_time}.",
                      f"\nБарлығы {value}{' бастап' if fee else ''}. Сұралған уақыт — {s.requested_time}.")
        return line

    def _cheaper(self,s):
        """Use the same eligible pool and headcount. Never lower the guest's stated limit."""
        from recommendation import build_basket
        now=self.clock()
        venues,pool=self._eligible(s,[v.name for v in REST.values() if v.available(now,timing.earliest(now))])
        cap=self.group_total(s.options[0][1])-1
        if s.budget is not None:cap=min(cap,s.budget)
        choices=[]
        for venue in venues:
            items=[i for i in pool if i.restaurant==venue]
            cart=build_basket(items,s.people,cap,s.veg_count,"economy")
            if cart:choices.append((self.group_total(cart),venue,cart))
        if not choices:
            return s.say("Дешевле на всех с этими условиями не нашёл. Сохранил варианты. Изменим запрос?",
                         "Осы шарттармен барлығыңызға арзанырақ нұсқа таппадым. Алдыңғы нұсқалар сақталды. Сұранысты өзгертеміз бе?")
        total,venue,cart=min(choices)
        saved=self.group_total(s.options[0][1])-total
        s.options=[(venue,cart)]
        s.restaurant,s.proposal=s.options[0]
        s.quick_replies=[s.say("Да","Иә"),s.say("Другие варианты","Басқа нұсқа")]
        return s.say(f"На {s.people} чел. — {venue}, на {money(saved)} дешевле первого варианта.",
                     f"{s.people} адамға — {venue}, бірінші нұсқадан {money(saved)} арзан.")+"\n"+self.lines(cart)+s.say(
                     f"\nИтого за блюда {money(total)}. Подойдёт?",f"\nТағамдар сомасы {money(total)}. Осыны аламыз ба?")

    def _edit_checkout(self,s,t,raw):
        """Rebuild dependent fields from normalized values, then ask for a NEW confirmation."""
        if not s.cart or s.stage not in ('time','address','payment','confirm','zone') or s.extra or s.guide.active:
            return
        fields=checkout(t,raw)
        if not fields or re.search(r"\b(?:сколько|цена|сколько стоит|условия|порог|бесплатн\w*|канша|тегин|не|емес|убери|удали|добавь|косшы)\b",t):
            return
        # Do not capture a question about fees or treat a question as a purchase.
        if "?" in raw:return
        method={'самовывоз':'pickup','доставка':'delivery'}.get(fields.get("method"))
        zone={'за город':'outside','город':'city'}.get(fields.get("zone"))
        changed_method=method and method!=s.method
        changed_zone=(s.method=="delivery" and zone and s.zone and s.zone!=zone)
        changed_address=s.method=="delivery" and s.address and fields.get("address") and fields["address"]!=s.address
        edit_time=s.stage in ('payment','confirm') and fields.get("time")
        edit_payment=s.stage=='confirm' and fields.get("payment")
        if not any((changed_method,changed_zone,changed_address,edit_time,edit_payment)):return
        if s.method=="pickup" and not changed_method and (zone or 'address' in fields):
            return s.say("Сейчас выбран самовывоз. Для смены напишите «доставка».",
                         "Қазір алып кету таңдалған. Өзгерту үшін «жеткізу» деп жазыңыз.")
        if changed_method and s.stage in ('zone','address') and method=='pickup' and not s.payment and not s.requested_at:
            # Already handled in the normal slot collector (it may hold pending time and payment).
            return
        saved=dict(s.pending)
        if s.requested_at and s.requested_at>=timing.earliest(self.clock()):
            saved['time']=("завтра " if s.requested_at.date()!=self.clock().date() else "")+s.requested_at.strftime("%H:%M")
        if s.payment:saved['payment']=s.payment
        if s.method=='delivery' and not changed_method:
            if s.zone:saved['zone']='город' if s.zone=="city" else 'за город'
            if s.address and not changed_zone:saved['address']=s.address
        if changed_zone or changed_method:saved.pop('address',None)
        saved.update(fields)
        saved.pop("method",None)
        if not s.method or changed_method:
            s.method=method
        if s.method=='pickup':
            saved.pop("zone",None)
            saved.pop("address",None)
        s.pending=saved
        s.awaiting_earliest=s.pause_confirmation=False
        s.budget_prompt=s.delivery_extra=None
        s.requested_at=None
        s.zone=s.address=s.requested_time=s.payment=""
        s.stage="time" if s.method=="pickup" else "zone"
        if not timing.possible(self.clock(),self.groups(s),s.method=='delivery'):
            method=s.method
            return timing.unavailable(s,self.clock(),self.groups(s))+" "+timing.next_hint(s,self.clock(),self.groups(s),method=='delivery')
        note=s.say("Самовывоз. Доставка снята.","Алып кету. Жеткізу алынып тасталды.") if changed_method and s.method=='pickup' else s.say("Уточняю заказ.","Тапсырысты нақтылайық.")
        return self._advance(s,[note])

    def _closed_budget(self,s,now,delivery,initial):
        """Offer information only. A closed kitchen must never produce a selectable cart."""
        if s.cart or s.options or s.guide.active or s.veg_count or s.meal_dessert or s.bundle or s.drinks:
            return initial
        say=s.say
        _,pool=self._eligible(s,list(REST))
        if not pool:return initial
        if not s.people:
            if not s.budget:return initial
            s.stage="people"
            return initial+"\n"+say("Могу проверить бюджет по меню. На сколько человек?",
                                     "Мәзірден бағасын есептей аламын. Неше адамға?")
        if not s.budget:
            s.stage="budget"
            return initial+"\n"+say("Какой бюджет проверить по меню?","Мәзірден қандай бюджетті тексерейін?")
        s.stage="intake"
        item=min(pool,key=lambda x:(x.price,x.id))
        cost=s.people*item.price
        if cost<=s.budget:
            # Find the first actual service interval for a matching, affordable meal.
            windows=[(slots[1],i.price,i.id,i) for i in pool if i.price*s.people<=s.budget
                     and (slots:=timing.next_window(now,[i.restaurant],delivery))]
            if windows:
                item=min(windows)[-1]
                cost=item.price*s.people
        hint=timing.next_hint(s,now,[item.restaurant],delivery)
        intro=say("Сейчас заказ недоступен. Только расчёт по меню.",
                  "Қазір тапсырыс беру мүмкін емес. Тек мәзір бойынша есеп.")
        line=f"{item.restaurant} · {item.name} — {money(item.price)} × {s.people} = {money(cost)}."
        if cost>s.budget:
            lack=say(f" На всех не хватает {money(cost-s.budget)}. Увеличить бюджет?",
                     f" Барлығына {money(cost-s.budget)} жетпейді. Бюджетті арттырамыз ба?")
            return self._shortfall(s,cost,intro+"\n"+line+"\n"+hint+lack)
        s.quick_replies=[say("Заведения","Мейрамханалар"),say("Новый заказ","Жаңа тапсырыс")]
        return intro+"\n"+line+" "+say("В пределах бюджета на блюда.","Тағамдар бюджетке сай.")+"\n"+hint
