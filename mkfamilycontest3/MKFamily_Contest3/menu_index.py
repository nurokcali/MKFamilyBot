"""Searchable menu categories and evidence for answers in Russian and Kazakh.

The category in the spreadsheet isn't always a description of the product.
For example, onigiri are filed with rolls and doner sandwiches with burgers.
"""
from __future__ import annotations
import re
import json
import hashlib
from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass
from catalog import norm, money
from brands import RULES
from drink_types import product_types


def word(t, pattern):
    return bool(re.search(r'\b(?:'+pattern+r')\b', t))


def clean(t):
    t=norm(t)
    t=re.sub(r'\bрол(?:л)?(ы|ов|у|ам|ами|а|е|и|дар\w*|дер\w*|дардын|дын|ды)?\b','ролл',t)
    t=re.sub(r'\b(?:донер|денер|донар|донэр|доннер|дэнер|doner)\w*\b','донер',t)
    t=re.sub(r'\bсуш[иы]\w*|\bsushi\b','суши',t)
    t=re.sub(r'\b(?:фил[ао]дел[ь]?фи|фил[ао]делфи)\w*','филадельфия',t)
    return t


# Query patterns. Keys are stable across both languages.
TOPICS = {
    'onigiri': r'онигири\w*', 'set':r'с[еэ]т(?:ы|ов|тер\w*)?',
    'wrap': r'тортиль\w*|лаваш\w*|в лаваше|ролл с цыпленком|чикен ролл|биф ролл|фэмили ролл',
    'sushi': r'суши|(?:японск\w*|жапон) ролл', 'roll':r'ролл|rolls?',
    'doner':r'донер', 'durum':r'дурум\w*', 'pide':r'пиде\w*',
    'pizza':r'пицц\w*|пиц\w*|pizza', 'burger':r'\w*бургер\w*|\w*burgers?',
    'plov':r'плов\w*|палау\w*', 'lagman':r'лагман\w*', 'besh':r'бе[сш]бармак\w*',
    'manti':r'мант(?:ы|и|а|ов|у|ами)\w*', 'ramen':r'рам[еэ]н\w*',
    'wok':r'вок\w*|wok', 'kebab':r'шашлык\w*|кебаб\w*|кауап\w*|мангал\w*',
    'soup':r'суп\w*|сорпа\w*', 'salad':r'салат\w*', 'bowl':r'боул\w*|поке',
    'combo':r'комбо\w*', 'breakfast':r'завтрак\w*|тангы ас\w*',
    'pasta':r'паст(?:а|у|ы|е|алар\w*)|макарон\w*', 'steak':r'стейк\w*',
    'baklava':r'пахлав\w*','cheesecake':r'чизкейк\w*', 'cake':r'торт(?:ы|ов|ик\w*|тар\w*)?',
    'dessert':r'десерт\w*|татти\w*|сладк\w*', 'pastry':r'выпечк\w*|нан оним\w*',
    'croissant':r'круассан\w*', 'baursak':r'бауы?рсак\w*',
    'kids':r'детск\w* меню|балалар\w* (?:ас|маз\w*|тамак)\w*|детск\w* блюд\w*',
    'sides':r'гарнир\w*', 'snacks':r'закуск\w*|тискебасар\w*',
    'sauce':r'соус\w*|туздык\w*', 'hot':r'горяч\w* блюд\w*|негизги тагам\w*|горячее',
    'coffee':r'кофе|кофелер\w*|кофейн\w* напит\w*',
    'tea':r'чай|чая|чаю|чаи|чаев|чаем|шай\w*', 'lemonade':r'лимонад\w*',
    'udon':r'удон\w*','samsa':r'самс[ауы]\w*','schnitzel':r'шницел\w*',
    'sandwich':r'с[эе]ндвич\w*|сендвич\w*','dumplings':r'пельмен\w*|тушпара\w*',
    'waffle':r'вафе?л\w*','bread':r'хлеб\w*|багет\w*|чиабат\w*',
    'chocolate':r'шоколад\w*','rice':r'жарен+ы\w* рис|рис с (?:куриц|говядин)\w*',
    'turkish':r'турецк\w* (?:кухн|блюд)\w*|турик асхан\w*',
    'grill':r'на мангале|грил\w*|мангалда\w*',
    'specials':r'спешл\w*|специальн\w* меню|фирменн\w* блюд\w*',
    'oven':r'из печи|пештен|пештеги', 'dough':r'из теста|камырдан|камыр тагам\w*',
    'company':r'блюд\w* на компанию|компанияга (?:тамак|тагам)\w*',
    'chicken':r'блюд\w* (?:из|с) куриц\w*|тауык тагам\w*',
    'drinks':r'напит\w*|сусын\w*|попить|сушня[гк]\w*',
}
TOPIC_RE={k:re.compile(r'\b(?:'+p+r')\b') for k,p in TOPICS.items()}


def topic_for(t):
    if word(t,r'торт (?:киси|адам)\w*'):t=t.replace('торт ','4 ')
    if word(t,r'на мангале|мангалда\w*'):return 'grill'
    if word(t,r'блюд\w* (?:из|с) куриц\w*|тауык тагам\w*'):return 'chicken'
    if TOPIC_RE['doner'].search(t) and word(t,r'в лаваше'):return 'doner'
    return next((k for k,p in TOPIC_RE.items() if p.search(t)),'')


def japanese(i):
    return i.category in ('Японская кухня','Роллы') and not word(norm(i.name),r'онигири|с[еэ]т')


def roll_type(i):
    if japanese(i):return 'sushi'
    if word(norm(i.name),r'ролл\w*'):return 'wrap'
    return ''


CATEGORY={
    'Супы':'soup','Салаты':'salad','Салат':'salad','Воккер':'wok','Дурум':'durum',
    'Боулы':'bowl','Комбо':'combo','Детское меню':'kids','Сладкие завтраки':'breakfast',
    'Завтраки':'breakfast','Боул брекфест':'breakfast','Паста':'pasta','Паста и Азия':'pasta',
    'Десерты':'dessert','Пахлава':'dessert','Сладости к чаю':'dessert',
    'Выпечка и хлеб':'pastry','Выпечка':'pastry','Гарнир':'sides','Гарниры':'sides',
    'Соусы':'sauce','Горячие закуски':'snacks','Закуски':'snacks','Холодные закуски':'snacks',
    'Горячие блюда':'hot','Основные блюда':'hot','Лимонады':'lemonade','Авторский чай':'tea',
    'Лагманы':'lagman','Спешл меню':'specials','Турецкая кухня':'turkish',
    'Блюда на мангале':'grill','Мангал':'grill','Снеки':'snacks','Чикен':'chicken',
    'Тесто':'dough','Блюда из печи':'oven','Хлеб':'bread','Блюда на компанию':'company',
}

def groups(i):
    name=clean(i.name)
    tags=set()
    if i.category in CATEGORY:tags.add(CATEGORY[i.category])
    tags.update(product_types(i))
    if i.category!='Комбо':
        for k in ('onigiri','doner','pide','pizza','burger','lagman','plov','besh','manti','ramen',
                  'durum','kebab','steak','baklava','schnitzel','sandwich','udon','samsa','dumplings',
                  'waffle','bread','rice','pasta','breakfast','cheesecake','cake','croissant','baursak','lemonade','tea'):
            if TOPIC_RE[k].search(name):tags.add(k)
    if name.startswith('салат '):tags.add('salad')
    if name.startswith(('шоколад ', 'шоколадный батончик')):tags.update(('chocolate','dessert'))
    if name.startswith(('мини шашлыч','чопшиш ','изгара кофте','уч панжа')):tags.add('grill')
    if name.startswith('чикен пилав'):tags.add('chicken')
    if name.startswith('кавказское чуду'):tags.add('pastry')
    if name.startswith(('дапанджи','ет береке','ата нан')):tags.add('hot')
    if name.startswith(('багет','национальный ата нан')):tags.add('bread')
    if i.category not in ('Комбо','Салаты','Салат','Соусы') and word(name,r'куриц\w*|курин\w*|цыплен\w*|чикен\w*'):tags.add('chicken')
    rt=roll_type(i)
    if rt:tags.update((rt,'roll'))
    if i.category in ('Японская кухня','Роллы') and word(name,r'с[еэ]т'):tags.add('set')
    if word(name,r'капучино|латте|раф|американо|кофе|эспрессо|мокко|флэт уайт|фраппе'):tags.add('coffee')
    if 'drinks' not in tags:tags.difference_update(('tea','coffee','lemonade'))
    if 'wok' in name:tags.add('wok')
    if name.startswith('айс ти '):tags.update(('drinks','tea'))
    if i.category=='Супы':tags.discard('lagman');tags.discard('manti')
    if not word(name,r'чай|шай|айс ти'):tags.discard('tea')
    if 'pizza' in tags:tags.discard('burger')
    if i.category=='Паста' and 'wok' in name:tags.discard('pasta')
    if 'cake' in tags or 'cheesecake' in tags:tags.add('dessert')
    return tags


def conflict(i):
    """Only flag direct contradictions. Absence from the description is not evidence."""
    n,d=norm(i.name),norm(i.description)
    if word(n,r'куриц\w*|курин\w*|цыплен\w*') and 'говядин' in d and not re.search('куриц|курин|цыплен',d):
        return 'beef'
    if 'фетучини кефте' in n and 'альфредо' in d:return 'pasta'
    if 'чикен' in n and 'краб' in d and not re.search('куриц|курин|цыплен|чикен',d):return 'crab'
    return ''


def is_mild(i):
    return norm(i.spicy)=='неострое' and not re.search('остр|перец|перц|пикант|чили',norm(i.spicy_note)) and not re.search('спайс|чили|халапень',norm(i.description))


def portion(i):
    return re.sub(r'(\d)\s*(?:гр\.?|г|мл|шт\.?|кг|л)\b',
                  lambda m:m[1]+' '+m[0][1:].strip().replace('гр','г'),i.portion or '')


def card(i,weight=False):
    size=f' · {portion(i)}' if weight and i.portion else ''
    return f'{i.name} · {i.restaurant}{size} · {money(i.price)}'


# These search terms require a match in the actual name, description or combo composition.
# A person can use a different word than the catalogue, e.g. "с курицей" for "с цыплёнком".
ATTRS = {
 'lavash': (r'лаваш\w*',r'лаваш'),
 'tortilla': (r'тортиль\w*',r'тортиль'),
 'meat': (r'мяс\w*|етпен|етти|ет бар',r'мяс|говядин|баран|конин|куриц|курин|цыплен|чикен|ягнен'),
 'raspberry': (r'малин\w*|танкурай\w*',r'малин'),
 'mango': (r'манго',r'манго'),
 'mint': (r'мят\w*|жалбыз\w*',r'мят'),
 'berry': (r'ягод\w*|жидек\w*',r'ягод|малин|клубник|смородин'),
 'rice': (r'рис|рисом|куриш\w*',r'\bрис\b|рисом|рисов'),
 'veggies': (r'овощ\w*|коконис\w*',r'овощ|томат|огур|помидор|баклаж'),
 'pepper': (r'перец|перц\w*|бурыш\w*',r'перец|перц|перч'),
 'chicken': (r'куриц\w*|курин\w*|курочк\w*|цыплен\w*|тауык\w*|чикен\w*',r'куриц|курин|курочк|цыплен|чикен'),
 'beef': (r'говя\w*|сиыр\w*',r'говя'),
 'lamb': (r'баран\w*|кой ет\w*',r'баран|ягнен'),
 'salmon': (r'лосос\w*|семг\w*|албырт\w*',r'лосос|семг'),
 'fish': (r'рыб\w*|балык\w*',r'рыб|лосос|семг|сазан|форел|тунец|судак|угр[яеь]|осетр'),
 'crab': (r'краб\w*',r'краб'),
 'prawn': (r'кревет\w*|асшаян\w*',r'кревет'),
 'eel': (r'угорь|угр[яе]\w*|жыланбалык\w*',r'угорь|угр[яе]'),
 'cheese': (r'сыр\w*|иримшик\w*',r'сыр|пармезан|моцарел|чеддер|гауда|дорблю'),
 'pineapple': (r'ананас\w*',r'ананас'),
 'avocado': (r'авокадо',r'авокадо'),
 'pear': (r'груш\w*|алмурт\w*',r'груш'),
 'chocolate': (r'шоколад\w*',r'шоколад'),
 'mushroom': (r'гриб\w*|саныраукулак\w*',r'гриб|шампиньон'),
 'crunch': (r'хруст\w*|кытырлак\w*|кылтырлак\w*|паниров\w*|темпур\w*',r'хрустящ(?:ий|ая|ей|ую) (?!огур)|паниров|темпур|корочк|хрустит|хрустом|хрустящ\w* стрипс'),
 'warm': (r'жарен\w*|тепл\w*|ыстык\w*|куырыл\w*|горяч\w*',r'тепл|жарен|паниров|горяч|темпур|обжар'),
 'baked': (r'запеч\w*|пеште',r'запеч|запек|выпека'),
 'creamy': (r'сливочн\w*|нежн\w*|жумсак\w*|килегей\w*',r'сливоч|нежн|мягк'),
 'filling': (r'сытн\w*|тойымд\w*',r'сытн|питательн'),
 'classic': (r'класси\w*',r'классич'),
}
MILD=r'без остр\w*|не остр\w*|неостр\w*|острое (?:емес|не надо)|ащы емес|ащысыз|ашты емес|ашы емес|ащы болмасын|не люблю остр\w*|не хочу остр\w*'
HOT=r'остр\w*|поострее|пикант\w*|ащы\w*|ашты\w*'


def preferences(t):
    tags=[k for k,(pat,_) in ATTRS.items() if word(t,pat)]
    if word(t,MILD):tags.append('mild')
    elif word(t,HOT):tags.append('spicy')
    return tuple(tags)


@dataclass
class MenuIndex:
    """Indexes rebuilt from the actual menu at startup. No stored prices or order data."""
    items:list

    def __post_init__(self):
        self.names={}
        self.titles=defaultdict(list)
        self.tags=defaultdict(list)
        self.kind={}
        self.text={}
        self.words=defaultdict(set)
        self.notes={}
        notes_path=Path(__file__).with_name('data')/'menu_notes.json'
        notes=json.loads(notes_path.read_text(encoding='utf-8')) if notes_path.exists() else {}
        for i in self.items:
            n=clean(i.name)
            self.names[i.id]=n
            self.titles[norm(i.name)].append(i)
            self.kind[i.id]=groups(i)
            self.text[i.id]=norm(i.name+' '+i.composition+' '+i.description)
            for topic in self.kind[i.id]:self.tags[topic].append(i)
            for token in n.split():
                if len(token)>2:self.words[token].add(i.id)
            source='\n'.join((i.name,i.restaurant,i.description,i.composition))
            if i.id in notes and hashlib.sha256(source.encode()).hexdigest()==notes[i.id].get('source_sha256'):
                self.notes[i.id]=notes[i.id]

    def note(self,i,lang,long=False):
        if i.id in self.notes:return self.notes[i.id][lang]
        text=' '.join((i.composition or i.description).split())
        if not text:return 'Описание в меню отсутствует' if lang=='ru' else 'Мәзірде сипаттамасы берілмеген'
        text=re.sub(r'\s*,\s*',', ',text)
        if not long:
            text=re.split(r'[.!?]\s',text)[0]
            if len(text)>112:text=text[:109].rsplit(' ',1)[0]+'…'
        elif len(text)>480:text=text[:475].rsplit(' ',1)[0]+'…'
        # Do not present the original Russian text as a verified translation.
        return (text if lang=='ru' else 'Мәзірде «'+text.rstrip('.')+'» деп жазылған').rstrip('.')

    def matches(self,i,attrs):
        for tag in attrs:
            if tag=='mild':
                if not is_mild(i):return False
            elif tag=='spicy':
                if norm(i.spicy)!='острое':return False
            elif not re.search(ATTRS[tag][1],self.text[i.id]):return False
        return True

    def definition(self,raw):
        """Recognize a complete catalogue name before removing brands or extracting tags.

        For example, AFSONA can be part of the title of a dish, and "Нан" can mean bread.
        Only full matches are allowed: extra dietary or checkout conditions fall through.
        """
        t=norm(raw)
        prefix=re.match(r'^(?:а |ну |тогда |подскажи |скажите )*(?:что такое|что за блюдо|что за|расскажи(?:те)? (?:про|о|об)|объясни что такое|что входит в состав|что внутри|состав(?: блюда)?|какой состав у) (.+)$',t)
        suffix=re.fullmatch(r'(.+?) (?:деген не|деген не екен|деген кандай тагам|курамы кандай|туралы айтып бер(?:ши)?|это что|что это)',t)
        if not prefix and not suffix:return []
        name=(prefix or suffix)[1]
        if name in self.titles:return self.titles[name]
        # Try each final preposition, including in titles such as "Курица в соусе".
        for m in reversed(list(re.finditer(r' (?:из|в|у|от) ',name))):
            title,brand=name[:m.start()],name[m.end():]
            if title not in self.titles:continue
            venue=next((restaurant for restaurant,rule in RULES if rule.fullmatch(brand)),None)
            if venue:return [i for i in self.titles[title] if i.restaurant==venue]
        # Try the full venue first. In "Sarqyt Нан ..." the bread is part of the title.
        for venue,_ in RULES:
            prefix=norm(venue)+' '
            if name.startswith(prefix):
                items=[i for i in self.titles.get(name[len(prefix):],[]) if i.restaurant==venue]
                if items:return items
        for venue,rule in RULES:
            m=rule.match(name)
            if m:
                items=[i for i in self.titles.get(name[m.end():].strip(),[]) if i.restaurant==venue]
                if items:return items
        return []

    def exact(self,text,topic='',brand=None):
        # Longer spans first. "Жареная Филадельфия" must not be shortened to "Филадельфия".
        t=' '+clean(text)+' '
        matched=[]; used=[]
        words=set(t.split())
        allowed=set().union(*(self.words.get(w,()) for w in words))
        for i in self.items:
            if i.id not in allowed or (brand and i.restaurant!=brand):continue
            if topic and topic not in self.kind[i.id]:continue
            n=self.names[i.id]
            key=re.sub(r'^(?:ролл|пицца|салат|суп|торт|пирожное) ','',n)
            if ' '+n+' ' in t:span=n
            elif len(key)>=4 and not key.startswith(('с ','из ','на ','в ','со ')) and ' '+key+' ' in t:span=key
            else:continue
            if span in ('чай','кофе','салат','соус','суп','рис','ролл','шашлык','бургер','пицца','вода','сыр','микс','комбо','шоколад','сок','детский','фри') and t.strip()!=span:continue
            matched.append((span,i))
        matched.sort(key=lambda pair:-len(pair[0]))
        found=[]
        for span,i in matched:
            if any(' '+span+' ' in ' '+long+' ' for long in used):continue
            if span not in used:used.append(span)
            found.append(i)
        return found

