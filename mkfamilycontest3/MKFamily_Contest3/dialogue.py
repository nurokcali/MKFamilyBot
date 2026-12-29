"""Local Russian/Kazakh extraction. Store only normalized checkout choices."""
import re

def checkout(t,raw):
    slots={}
    if re.search(r'самовывоз|заберу|алып кет|pickup',t):
        slots['method']='самовывоз'
    elif re.search(r'достав|привез|жеткиз|курьер|delivery',t):
        slots['method']='доставка'
    if re.search(r'за город|пригород|нур ?сити|келешек|заречн|кала сырт|кала ман',t):
        slots['zone']='за город'
    elif re.search(r'по городу|в городе|кала иш|\bгород\b|\bкала\b',t):
        slots['zone']='город'
    m=re.search(r'\b(?:demo|демо|тестовая|тестовый адрес) ?([12])\b',t)
    if m:slots['address']='DEMO-'+m[1]
    m=re.search(r'\b(?:[01]?\d|2[0-3]):[0-5]\d\b',raw)
    if m:slots['time']=('завтра ' if re.search(r'завтра|ертен',t) else '')+m[0]
    elif re.search(r'как можно скорее|тез|asap',t):slots['time']='как можно скорее'
    else:
        # Avoid using bare headcounts or compact budgets as times.
        h=re.search(r'\b(?:(?:к|в|сага[тд]) (1\d|2[0-3])|(?:к |в )?([1-9]|1[01]) (вечера|кешке))(?=$| (?:час\w*|ровно|сага\w*|ге|га|да|де|ке|ка|те|та|картой|завтра|сегодня|пожалуйста|достав\w*)\b)',t)
        if h:
            hour=int(h[1]) if h[1] else 12+int(h[2])
            slots['time']=('завтра ' if re.search(r'завтра|ертен',t) else '')+f"{hour:02d}:00"
    if re.search(r'\b(?:картой|картамен|карта|kaspi|каспи)\b',t):slots['payment']='картой'
    elif re.search(r'налич|колма кол|cash',t):slots['payment']='наличными'
    return slots

def lunch(item):
    return item.category in {'Горячие блюда','Основные блюда','Воккер','Лагманы','Паста','Паста и Азия','Донер Кебаб','Дурум','Комбо','Боулы','Кебабы','Азия'} and not re.search('детск|каша|завтрак|онигири|менемен|на компанию|фри$|сэндвич',item.name.lower())

def drink_request(t):
    if re.search(r'без напит|сусынсыз|сусын керек емес|напит\w* не надо',t):
        return False
    return bool(re.search(r'\b(?:сушн[яа][кг]\w*|сусын\w*|сусн\w*|напит(?:ок|к\w*)|попить|ишетин|шолдеп\w*)',t))

def conversational_amount(raw):
    # Only a single standalone amount. Avoid times, ranges, phone numbers and IDs.
    text=raw.replace('\u00a0',' ').replace('\u202f',' ')
    numbers=re.findall(r'(?<![\w:+\-])(?:[1-9]\d{0,2}(?: \d{3}){1,2}|[1-9]\d{2,7})(?![\w:/\-]|[.,]\d)',text)
    if len(numbers)!=1 or re.search(r'[\d] *[-–+] *\d|\+?\d[\d ()-]{8,}\d',text):return None
    value=int(numbers[0].replace(' ',''))
    return value if value<=10_000_000 else None
