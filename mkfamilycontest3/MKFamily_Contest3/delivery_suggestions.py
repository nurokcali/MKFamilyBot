"""One optional add-on at the free-delivery threshold. No automatic purchase."""
import re
from catalog import delivery_cost, money, norm
from menu_index import conflict
from recommendation import in_category
import schedule_rules as timing


class DeliverySuggestions:
    def _time_hint(self, s):
        """Give early feedback without accepting an alternative time for the guest."""
        slot = s.pending.get("time","")
        if not re.fullmatch(r"\d\d?:\d\d",slot):
            return ""
        now = self.clock()
        hh, mm = map(int,slot.split(":"))
        at = now.replace(hour=hh,minute=mm,second=0,microsecond=0)
        if timing.delivery_window(now,at,self.groups(s)):
            return ""
        earliest = timing.earliest(now)
        return s.say(f"К {slot} не успеем. Нужно минимум 60 минут, ближайшее время — {earliest:%H:%M}.\n",
                     f"{slot} уақытына үлгермейміз. Кемінде 60 минут керек. Ең ерте уақыт — {earliest:%H:%M}.\n")

    def _suggest_delivery_extra(self,s,threshold):
        if (s.upsold or s.veg_count or s.extra or len(self.groups(s))!=1 or
                s.pending.get("address") or s.stage!="address"):
            return ""
        current=self.total(s)
        gap=threshold-current
        if gap<=0 or gap>2000 or (s.budget is not None and current+sum(self.fees(s).values())>s.budget):
            return ""
        # Offer something close to the difference and make any overspend explicit.
        options=[i for i in self.items if i.restaurant==s.restaurant and not conflict(i)
                 and i.id not in s.cart and gap<=i.price<=gap+600
                 and (not s.restriction or self._safe(i))
                 and (i.category in ("Закуски","Гарнир","Гарниры") or
                      any(in_category(i,c) for c in ("напиток","десерт","салат")))]
        if not options:
            return ""
        item=min(options,key=lambda x:(x.price,x.id))
        total=current+item.price
        if s.budget is not None and total-s.budget>600:
            return ""
        s.delivery_extra=item.id
        s.upsold=True
        say=s.say
        over=max(0,total-s.budget) if s.budget is not None else 0
        message=say(f"\nМожно добавить «{item.name}» из {item.restaurant} за {money(item.price)}. Тогда с бесплатной доставкой получится {money(total)}",
                    f"\n{item.restaurant} мәзірінен «{item.name}» қосуға болады. Бағасы {money(item.price)}. Тегін жеткізумен барлығы {money(total)}")
        if over:
            message+=say(f", на {money(over)} выше бюджета",f", бюджеттен {money(over)} артық")
        message+=say(". Добавить?",". Қосайын ба?")
        s.quick_replies=[say(f"Добавить за {money(total)}", f"{money(total)} болсын, қос"),say("Без добавок","Қоспау"),"DEMO-1","DEMO-2"]
        return message

    def _delivery_extra_turn(self,s,t,raw,yes,no):
        # The offer expires after an unrelated turn. Recheck price and venue.
        key,s.delivery_extra=s.delivery_extra,None
        if s.stage!="address" or not key or s.method!="delivery" or not s.zone:
            return
        item=self.byid[key]
        total=self.total(s)+item.price
        say=s.say
        button=say(f"Добавить за {money(total)}", f"{money(total)} болсын, қос")
        if t in no or t in ("без добавок","коспау","не надо спасибо","не добавляй","коспа"):
            return self._resume(s,say("Оставил заказ без добавок.","Себетке ештеңе қоспадым."))
        if "?" in raw or t not in (*yes,"да добавь","иа кос","косшы",norm(button), "добавь "+norm(item.name)):
            return
        if (item.restaurant!=s.restaurant or item.restaurant in s.blocked or len(self.groups(s))!=1
                or not timing.possible(self.clock(),self.groups(s))
                or delivery_cost(total,s.zone)[0] or s.veg_count or (s.restriction and not self._safe(item))):
            return self._resume(s,say("Сейчас дополнение недоступно.","Қазір қосу мүмкін емес."))
        if s.budget is not None and total>s.budget:
            if t!=norm(button):
                s.delivery_extra=key
                s.quick_replies=[button,say("Без добавок","Қоспау")]
                return say(f"Это выше вашего лимита. Для согласия с новой суммой напишите «{button}». Пока ничего не добавил.",
                           f"Бұл бюджеттен асады. Жаңа сомаға келіссеңіз, «{button}» деп жазыңыз. Әзірге қоспадым.")
            s.budget=total
            s.per_person=None
        s.cart[key]=1
        return self._resume(s,say(f"Добавил «{item.name}». Доставка бесплатная, итого {money(total)}.",
                                  f"«{item.name}» қостым. Жеткізу тегін, барлығы {money(total)}."))
