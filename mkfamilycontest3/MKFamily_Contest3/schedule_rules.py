"""Aktobe local times, restaurant-specific service hours, whole-minute quotes."""
from datetime import timedelta
import re
import os
from catalog import REST

def earliest(now, minutes=60):
    target=now+timedelta(minutes=minutes)
    return target.replace(second=0,microsecond=0)+timedelta(minutes=int(bool(target.second or target.microsecond)))

def common_hours():
    return os.getenv("DELIVERY_HOURS_MODE", "common").lower() == "common"

def delivery_window(now,at,names=()):
    if at < now+timedelta(minutes=60): return False
    if common_hours():
        if not (now.hour>=10 and at.date()==now.date() and at.hour>=10): return False
    names=tuple(names)
    return all(REST[name].available(now,at) for name in names) if names else any(r.available(now,at) for r in REST.values())

def possible(now,names,delivery=True):
    at=earliest(now)
    return delivery_window(now,at,names) if delivery else all(REST[name].available(now,at) for name in names)

def hours(s):
    return s.say("Доставка с 10:00 до 24:00.","Жеткізу 10:00–24:00.") if common_hours() else s.say("Доставка по графику выбранного ресторана. Заказ и доставка в пределах одного рабочего интервала.","Жеткізу таңдалған мейрамхананың жұмыс кестесіне сай. Тапсырыс пен жеткізу бір жұмыс аралығында.")

def unavailable(s,now,names):
    s.pending.clear()
    s.method=s.zone=s.address=s.payment=s.requested_time=""
    s.requested_at=None
    s.extra=None
    s.stage="method"
    s.quick_replies=[s.say("Новый заказ","Жаңа тапсырыс")]
    if possible(now,names,False):
        s.quick_replies.insert(0,s.say("Самовывоз","Алып кету"))
        return hours(s)+s.say(" Доставка недоступна, нужно минимум 60 минут. Возможен самовывоз."," Жеткізу қолжетімсіз, кемінде 60 минут қажет. Өзіңіз алып кете аласыз.")
    return s.say("Ресторан закрыт или не успеет за 60 минут. Заказ не отправлен. Выберите другой ресторан.","Мейрамхана жабық немесе 60 минутта үлгермейді. Тапсырыс жіберілмеді. Басқа мейрамхана таңдаңыз.")

def relative(raw,t,now):
    if ':' in raw:return raw
    m=re.search(r'\bчерез (\d{1,3}) (мин\w*|час\w*)\b|\b(\d{1,3}) (минут\w*|сагат\w*) кей\w*',t)
    if re.search(r'\b(?:через (?:полтора часа|час с половиной|час тридцать|1 5 часа|час и 30 минут)|бир жарым сагаттан кейин)\b',t):
        minutes=90
    elif m:
        minutes=int(m[1] or m[3])*(1 if (m[2] or m[4]).startswith('мин') else 60)
    elif re.search(r'\b(через час|бир сагаттан кейин)\b',t):minutes=60
    elif re.search(r'\b(через два часа|еки сагаттан кейин)\b',t):minutes=120
    else:return raw
    if minutes<60:return raw
    target=earliest(now,minutes)
    if (target.date()-now.date()).days>1:return raw
    return raw+(" завтра " if target.date()!=now.date() else " ")+target.strftime("%H:%M")


def next_window(now, names=(), delivery=True):
    """First possible time under this project's *order now* policy.

    If every counter is closed, return the next time the guest can place
    the order and the earliest handover. Never create a pre-order implicitly.
    Only opening boundaries can make a failed check become true.
    """
    names = tuple(names)
    counters = [REST[n] for n in names] if names else list(REST.values())
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    starts = {opening for venue in counters for _, opening, _ in venue.locations}
    if delivery and common_hours():
        starts.add(600)
    boundaries = [start + timedelta(days=d,minutes=m) for d in (0,1) for m in starts]
    for at in [now, *sorted(dt for dt in boundaries if dt > now)]:
        ready = earliest(at)
        if delivery:
            valid = delivery_window(at, ready, names)
        else:
            checks = [bool(r.available(at,ready)) for r in counters]
            valid = all(checks) if names else any(checks)
        if valid:
            return at,ready
    return None


def next_hint(s, now, names=(), delivery=True):
    times = next_window(now,names,delivery)
    if not times:
        return s.say("Общего времени нет. Выберите другой ресторан.",
                     "Ортақ уақыт жоқ. Басқа мейрамхана таңдаңыз.")
    start,ready=times
    method=s.say("доставка","жеткізу") if delivery else s.say("самовывоз","алып кету")
    stamp=lambda dt: dt.strftime("%H:%M" if dt.date()==now.date() else "%d.%m %H:%M")
    if start>now:
        return s.say(f"Заказ можно оформить с {stamp(start)}, {method} — с {stamp(ready)}.",
                     f"Тапсырысты {stamp(start)} бастап беріңіз. Ең ерте {method} уақыты — {stamp(ready)}.")
    return s.say(f"Ближайшее время ({method}) — {stamp(ready)}.",
                 f"Ең ерте уақыт ({method}) — {stamp(ready)}.")


def compact_time(text):
    """Common relative and compact expressions, for recognition only."""
    text=re.sub(r'\bчерез (?:полчаса|пол часа)\b','через 30 минут',text)
    text=text.replace("жарты сагаттан кейин","30 минуттан кей")
    text=re.sub(r"(?<=\d)(?=мин|сага|час)", " ", text)
    words={"пять":5,"десять":10,"пятнадцать":15,"двадцать":20,"тридцать":30,
           "сорок":40,"пятьдесят":50,"бес":5,"он":10,"он бес":15,"жиырма":20,
           "отыз":30,"кырык":40,"елу":50}
    return re.sub(r"\b("+"|".join(words)+r") (?=мин)",lambda m:str(words[m[1]] )+" ",text)
