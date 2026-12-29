"""Short RU/KK replies to price questions. A quote is never consent to buy."""
from dataclasses import dataclass
from datetime import timedelta
from schedule_rules import earliest
import re

from catalog import REST, delivery_cost, money, norm
from guide import Guide
from menu_index import conflict
from recommendation import meatless_candidate


@dataclass
class BudgetPrompt:
    # Separate from the checkout stage so a question does not consume an address
    # or a confirmation. The minimum is an estimate for these particular dishes.
    minimum: int | None = None
    direction: str = ""  # up, down or set while waiting for a number
    quotes: tuple = ()


UP = r"увелич|увелечить|увелич(?:ить|им|ь|ьте|ивай(?:те)?|ива(?:ть|ем)|у|имте|ть)|повыс(?:ить|им|ь|ьте)|подн(?:ять|имем|ими|имите)|расшир(?:ить|им|ь)|арттыр\w*|котер(?:у|ейик|ши|емиз|ем|индер)?|кобейт\w*|осир\w*|косайык"
DOWN = r"уменьш\w*|сниз\w*|сократ\w*|азайт\w*|тусир\w*"
SET = r"поменя\w*|измени(?:ть|м|те)?|меня\w*|озгерт\w*|ауыстыр\w*"
BUDGET = r"бюджет(?:а|ом|ти|им|имиз|ин|ке|тен|ты)?|лимит\w*|сумм[аыу]|соманы"
CHANGE = r"(?:нет )?(?:(?:давай(?:те)?|тогда|лучше) )?(?:(?:измен\w*|поменя\w*|смен\w*) (?:запрос|блюдо|заказ|кухню|пожелания)|(?:сураныс\w*|тагам\w*|тапсырыс\w*) (?:озгерт|ауыстыр)\w*)"
CANCEL = r"нет (?:не надо|спасибо|оставь|не нужно)|не стоит|передумал[аи]?|жок кажет емес|отмена|назад|артка|болдырмау|остав[ьи]\w*(?: (?:как есть|прежний|так|бюджет))?|не (?:надо |нужно |будем )?(?:увелич\w*|подним\w*|меня\w*|изменя\w*|повыш\w*).*|(?:бюджет\w* )?(?:озгертпе|кобейтпе|арттырма|котерме)\w*"
NUMBER = re.compile(r"(?<![\w:])([0-9]{1,3}(?:[ .,][0-9]{3}){1,2}|[0-9]+(?:[.,][0-9]{1,2})?)\s*(тысяч[иу]?|тыс\.?|[кk]|мын)?\s*(?:тг|тенге|тнг|kzt|₸)?(?:-?(?:га|ге|ка|ке|дан|ден))?(?!\w)")
PER_HEAD = r"на каждого|на человека|с человека|ар адамга|адам басына|аркайсысына|каждому|по"
FILLER = rf"(?:(?:{UP}|{DOWN}|{SET}|{BUDGET}|{PER_HEAD}|на всех|пожалуйста|да|ага|угу|ок|конечно|ладно|давай(?:те)?|тогда|хорошо|пусть|будет|до|на|сделай(?:те)?|поставь|так|лучше|еще|больше|меньше|плюс|минус|добавь(?:те)?|прибавь|новый|общий|итого|всего|теперь|хочу|нужно|нужен|можно|давайте ка|немного|иа|ия|жарайды|макул|болсын|дейин|тагы|кос|косшы|жалпы|барлыгына|енди|керек|тг|тенге)(?= |$))"


def _amount(raw):
    # Keep signs and decimals that catalog.norm intentionally drops.
    text = raw.lower().translate(str.maketrans("әғқңөұүіһё", "агкноууихе"))
    text = " ".join(text.split())
    matches = list(NUMBER.finditer(text))
    if len(matches) != 1 or ":" in text or "%" in text:
        return None
    m = matches[0]
    rest = norm(text[:m.start()] + " " + text[m.end():])
    if rest and not re.fullmatch(FILLER + r"(?: " + FILLER + r")*", rest):
        return None
    digits = m[1].replace(" ", "").replace(",", ".")
    if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3}){1,2}", digits):
        digits = digits.replace(".", "")
    whole, _, fraction = digits.partition(".")
    if fraction and not m[2]:
        return None
    n = int(whole)
    if m[2]:
        n = 1000*n + int(fraction.ljust(3, "0"))
    return n, norm(text[:m.start()]), rest, text[:m.start()].rstrip()[-1:]


def _word(t, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", t))


class BudgetDialogue:
    def _shortfall(self, s, minimum, message, quotes=()):
        s.budget_prompt = BudgetPrompt(minimum, quotes=tuple(quotes))
        say = s.say
        s.quick_replies = [say("Увеличить бюджет", "Бюджетті арттыру")]
        if minimum:
            s.quick_replies.append("Бюджет " + money(minimum))
        if s.bundle:
            s.quick_replies.append(say("Только десерты", "Тек десерт"))
        elif s.offer_plain:
            s.quick_replies.append(say("Без десерта", "Десертсіз"))
        s.quick_replies.append(say("Изменить запрос", "Сұранысты өзгерту"))
        return message

    def _budget_question(self, s, direction):
        say = s.say
        p = s.budget_prompt or BudgetPrompt()
        repeated = bool(p.direction)
        p.direction = direction
        s.budget_prompt = p
        if not s.cart and s.options and s.drinks and not p.minimum:
            name,food=s.options[0]
            drinks=self._drinks(s,name)
            if drinks:
                price=self.group_total(food)+(s.people or 1)*drinks[0].price
                if price>(s.budget or 0):p.minimum=price
        if s.cart and not p.minimum:
            required = self.total(s) + sum(self.fees(s).values())
            if s.extra:
                groups = self.groups(s)
                drink = self.byid[s.extra.key]
                groups[drink.restaurant] += s.extra.qty * drink.price
                required = sum(groups.values())
                if s.method == "delivery" and s.zone:
                    required += sum(delivery_cost(cost,s.zone)[0] for cost in groups.values())
            if required > (s.budget or 0):
                p.minimum = required
        target = p.minimum if direction != "down" else None
        s.quick_replies = []
        if target:
            s.quick_replies.append("Бюджет " + money(target))
            rounded = ((target+999)//1000)*1000
            if rounded != target:
                s.quick_replies.append("Бюджет " + money(rounded))
        s.quick_replies.append(say("Отмена", "Болдырмау"))
        if repeated:
            return say("Напишите сумму цифрами, например «до 30 000» для нового лимита или «+5 000» для прибавки. Бюджет пока не менял.",
                       "Жаңа соманы санмен жазыңыз, мысалы «30 000». Қосу үшін «+5 000» деп жазыңыз. Бюджет әлі өзгерген жоқ.")
        prefix = say(f"Сейчас бюджет {money(s.budget)}. ", f"Қазіргі бюджет {money(s.budget)}. ") if s.budget else ""
        if target:
            prefix += say(f"Для этого варианта нужно от {money(target)}. ", f"Бұл нұсқаға кемінде {money(target)} керек. ")
        if direction == "up" and s.budget:
            return prefix + say("До какой суммы увеличить общий бюджет? Можно написать и прибавку, например «+5 000».",
                                "Жалпы бюджетті қаншаға дейін арттырайық? Қосылатын соманы «+5 000» деп те жаза аласыз.")
        return prefix + say("Какой новый общий бюджет в тенге?", "Жаңа жалпы бюджет қанша теңге?")

    def _apply_budget(self, s, value, each=False):
        say = s.say
        prompt = s.budget_prompt
        per_guest = value if each else None
        if each and s.people:
            value *= s.people
        if not 1 <= value <= 10_000_000:
            return say("Проверьте сумму. Нужен положительный бюджет до 10 000 000 ₸.", "Соманы тексеріңіз. Бюджет 1–10 000 000 ₸ болуы керек.")
        if s.cart and value < self.total(s):
            return say(f"В корзине уже {money(self.total(s))}. Сначала уберите лишние позиции. Лимит не менял.",
                       f"Себетте {money(self.total(s))} бар. Алдымен артық тағамдарды алып тастаңыз. Бюджет өзгерген жоқ.")
        s.budget_prompt = None
        s.budget, s.per_person, s.clarify = value, per_guest, False
        s.guide = Guide()
        s.pause_confirmation = False
        prefix = say(f"Общий бюджет {money(value)}.", f"Жалпы бюджет {money(value)}.")
        if s.cart:
            if s.extra:
                return prefix + "\n" + self._offer(s,s.extra,False)
            if s.stage == "proposal" and s.resume_stage:
                s.stage, s.resume_stage = s.resume_stage, ""
                s.options, s.proposal = [], {}
            if s.stage == "upsell" and s.upsell_id:
                item = self.byid[s.upsell_id]
                if self.total(s) + item.price <= value:
                    return prefix + say(f" Добавить {item.name} за {money(item.price)}?", f" {item.name} қосайын ба? Бағасы {money(item.price)}.")
            if self.total(s) + sum(self.fees(s).values()) > value:
                s.budget_prompt = BudgetPrompt(self.total(s) + sum(self.fees(s).values()))
                s.quick_replies = [say("Увеличить бюджет","Бюджетті арттыру"),say("Самовывоз","Алып кету")]
                return prefix + say(" С доставкой не укладываемся. Увеличим бюджет или выберем самовывоз?",
                                    " Жеткізу ақысымен бюджеттен асып кетеді. Бюджетті арттырамыз ба, әлде өзіңіз алып кетесіз бе?")
            if s.stage in s.pending:
                return self._advance(s,[prefix])
            return self._resume(s, prefix)
        quotes = (prompt.quotes if prompt else ()) or (tuple(s.options) if s.quote else ())
        if quotes:
            now = self.clock()
            valid = [(r,c) for r,c in quotes if all(
                self.byid[k].restaurant not in s.blocked
                and REST[self.byid[k].restaurant].available(now,earliest(now))
                and not conflict(self.byid[k])
                and (not s.restriction or self._safe(self.byid[k]))
                and (not s.veg_count or meatless_candidate(self.byid[k])) for k in c)]
            s.options = [(r,c) for r,c in valid if self.group_total(c) <= value]
            if s.options:
                s.stage, s.quote = "proposal", True
                s.restaurant, s.proposal = s.options[0]
                return prefix + "\n" + self._guide_return(s) + say("\nВыберите номер.", "\nНөмірін таңдаңыз.")
            s.stage, s.quote, s.proposal = "intake", False, {}
            if valid:
                low = min(self.group_total(c) for _,c in valid)
                return self._shortfall(s,low,prefix + say(f" Нужно от {money(low)}. Увеличить бюджет?", f" Кемінде {money(low)} керек. Бюджетті арттырайық па?"),valid)
            return prefix + say(" Этот вариант уже недоступен.", " Бұл нұсқа қазір қолжетімсіз.")
        if not s.people:
            s.stage = "people"
            if each:
                prefix = say(f"По {money(value)} на человека.", f"Әр адамға {money(value)}.")
            return prefix + say(" На сколько человек?", " Неше адамға?")
        s.seen.clear()
        s.preview_ids.clear()
        s.options, s.proposal, s.stage, s.quote = [], {}, "intake", False
        s.offer_plain = False
        result = self._recommend(s)
        return prefix + "\n" + result if s.options else result

    def _budget_turn(self, s, t, raw, yes, no):
        if s.stage == "done":
            return
        say = s.say
        p = s.budget_prompt
        waiting = p is not None and bool(p.direction)
        focused = not (s.guide.active or s.guide.directory)
        up, down, change = _word(t,UP), _word(t,DOWN), _word(t,SET)
        explicit = _word(t,BUDGET)
        if s.budget and not s.cart and re.fullmatch(CHANGE,t):
            s.budget_prompt = None
            s.guide = Guide()
            s.terms, s.requested_rest, s.restaurant, s.cuisine, s.mood = [], None, None, "", ""
            s.bundle = s.meal_dessert = s.offer_plain = s.lunch = s.dinner = s.drinks = False
            s.drink_kind = s.gas = ""
            s.seen.clear()
            s.preview_ids.clear()
            s.stage, s.options, s.proposal, s.quote = "intake", [], {}, False
            s.quick_replies = [say("Донеры","Дөнер"),say("Плов","Палау"),say("Подбери сам","Өзің таңда")]
            guests = say(f" на {s.people} чел", f" · {s.people} адам") if s.people else ""
            return say(f"Оставил {money(s.budget)}{guests}. Какое другое блюдо или кухню подобрать?",
                       f"Бюджет {money(s.budget)}{guests}. Басқа қандай тағам немесе асхана таңдаймыз?")
        if (p or explicit or up or down) and (re.fullmatch(CANCEL,t) or
                (p and focused and t in no and not (s.offer_plain and not waiting))):
            s.budget_prompt = None
            msg = say("Бюджет оставил прежним.", "Бюджет өзгерген жоқ.")
            if s.cart:
                if s.extra:s.extra = None
                if s.method=="delivery" and s.zone and s.budget and self.total(s)+sum(self.fees(s).values())>s.budget:
                    s.quick_replies=[say("Самовывоз","Алып кету"),say("Увеличить бюджет","Бюджетті арттыру")]
                    return msg + say(" С доставкой выходит дороже. Хотите забрать сами?",
                                     " Жеткізу ақысымен бюджеттен асады. Өзіңіз алып кетесіз бе?")
                return self._resume(s,msg)
            if s.options:
                return msg + "\n" + self._guide_return(s)
            s.quick_replies = [say("Изменить запрос","Сұранысты өзгерту"),say("Увеличить бюджет","Бюджетті арттыру")]
            return msg + say(" Можно выбрать другое блюдо или изменить число гостей.",
                             " Басқа тағамды немесе адам санын таңдауға болады.")
        if p and focused and (t in yes or t in ("ага","угу","да конечно","ну да","согласна","хорошо","да увеличим","да давай","конечно","ок давай","давайте")) and not (s.offer_plain and not waiting):
            return self._budget_question(s,p.direction or "up")
        if p and p.minimum and t in ("до минимума","минимум","минимальный","до предложенной суммы","ең азы","ен азы"):
            return self._apply_budget(s,p.minimum)
        if p and focused and not s.cart and s.people and s.terms and re.fullmatch(
                r"(?:(?:а|тогда|давай|можно|давайте) )?(?:подешевле|дешевле|что то дешевле|другие варианты|другое|что нибудь другое|другой вариант|баска нуска|баска вариант|арзан(?:ырак)?)(?: бар ма)?",t):
            s.terms=[]
            s.seen.clear()
            s.mood=""
            return say(f"Поищу другие блюда в пределах {money(s.budget)}.\n",
                       f"{money(s.budget)} шамасында басқа тағамдарды қараймын.\n")+self._recommend(s)
        if not (p or up or down or change or explicit or s.budget and
                (raw.strip().startswith(("+","-")) or _word(t,r"плюс|минус|больше|меньше"))):
            return
        if (up or down or change and explicit) and re.fullmatch(FILLER + r"(?: " + FILLER + r")*",t):
            return self._budget_question(s,"up" if up else "down" if down else "set")
        if p and _word(t,r"сколько не хватает|сколько надо добавить|сколько нужно|канша жетпейди|канша керек") and p.minimum and s.budget:
            return say(f"До {money(p.minimum)} не хватает {money(max(0,p.minimum-s.budget))}.",
                       f"{money(p.minimum)} үшін тағы {money(max(0,p.minimum-s.budget))} керек.")
        amount = _amount(raw)
        if not amount:
            if (waiting or up or down) and re.search(r"\d",t) and not re.search(r":|адам|чел|гост|порци|шт|дана|demo|достав|жеткиз|мл|адрес",t) and (up or down or re.fullmatch(r"[\d\s.,₸+–-]+|[\d\s]+(?:или|немесе)[\d\s]+",raw)):
                return say("Укажите одну сумму в тенге. Лимит пока прежний.", "Бір соманы теңгемен жазыңыз. Бюджет өзгерген жоқ.")
            return
        n, before, rest, sign = amount
        relative = sign in ("+","-") or _word(rest,r"плюс|минус|прибавь|добавь(?:те)?|больше|меньше|кос(?:шы|айык)?")
        if _word(before,"на") and (up or down or waiting or (p and p.minimum and not explicit)) and not _word(rest,PER_HEAD+"|на всех"):
            relative = True
        if (up or down) and re.search(r"(?:мын|тенге|\d|[кk])-?(?:га|ге|ка|ке)\b",t) and not _word(t,"дейин"):
            relative = True
        if not (explicit or up or down or relative or p and (focused or waiting or n >= 100)):
            return
        if n < 100 and not explicit and not (up or down) and _word(rest,r"добавь(?:те)?|кос(?:шы)?") and sign not in ("+","-"):
            return
        if not waiting and not explicit and not relative and not up and not down and n < 100:
            return
        if relative:
            if not s.budget or _word(rest,PER_HEAD):
                return self._budget_question(s,"set")
            minus = sign == "-" or down or _word(rest,"меньше|минус") or (waiting and p.direction=="down" and sign != "+")
            n = s.budget + (-n if minus else n)
        if waiting and not relative and not re.search(r"(?:₸|тг|тенге|теңге|kzt)",raw.lower()) and 0 < n < 100 and s.budget and s.budget >= 1000:
            return say(f"Вы имели в виду {n} тысяч? Напишите «{n}к» или точную сумму с ₸.",
                       f"{n} мың теңге ме? «{n}к» деп немесе толық соманы ₸ белгісімен жазыңыз.")
        return self._apply_budget(s,n,_word(rest,PER_HEAD))
