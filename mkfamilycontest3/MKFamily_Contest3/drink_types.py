"""Non-alcoholic menu families. Match product names, never mentions in food descriptions."""
import re
from catalog import norm

# Specific terms precede umbrella terms. "Сусынға милкшейк" is a milkshake query.
FAMILIES = {
    'milkshake': (r'мил[ь]?[кг] ?ш[еэ]й?к\w*|milk ?shakes?|молочн\w* кокте[йи]?л\w*|сут(?:ти|тен жасалган)? кокте[йи]?л\w*|молочн\w* шейк\w*|шейк\w*', 'Милкшейки', 'Милкшейктер'),
    'cocktail': (r'к[оа]кт[еэ][йи]?л\w*|cocktails?', 'Коктейли', 'Коктейльдер'),
    'smoothie': (r'смуз[иы]\w*|smoothies?', 'Смузи', 'Смузи'),
    'lemonade': (r'лим[оа]над\w*', 'Лимонады', 'Лимонадтар'),
    'fresh': (r'фр[еэ]ш\w*|свежевыжат\w*|жана сыгылган шырын\w*', 'Фреши', 'Фрештер'),
    'juice': (r'сок(?:и|а|ов|у|ом|тар\w*)?|шырын\w*|шириндар|пико|piko', 'Соки', 'Шырындар'),
    'mors': (r'морс(?:ы|а|ов|тар\w*)?', 'Морсы', 'Морстар'),
    'compote': (r'компот\w*', 'Компоты', 'Компоттар'),
    'ayran': (r'айран\w*|аиран\w*', 'Айран', 'Айран'),
    'icedtea': (r'айс ?ти|холодн\w* чай|салкын шай|музды шай|фьюз ?ти|фьюсти|fuze tea', 'Холодный чай', 'Салқын шай'),
    'tea': (r'ча[йяюи]|чаев|шай\w*|ш[аә]й|tea', 'Чай', 'Шай'),
    'coffee': (r'кофе(?:м|лер\w*)?|капуч+ин[оа]|лат+е\w*|американо|эспрессо|раф|coffee', 'Кофе', 'Кофе'),
    'cola': (r'кок[ау] ?кол\w*|кол[ауы]|коламен|coca ?cola|cola', 'Кола', 'Кола'),
    'sprite': (r'спрайт\w*|sprite', 'Спрайт', 'Спрайт'),
    'fanta': (r'фант[ауы]|fanta', 'Фанта', 'Фанта'),
    'water': (r'вода|воду|воды|минералк[ауи]|су|сулар\w*|суын|бонаква|bon ?aqua|туран|turan|боржоми|borjomi', 'Вода', 'Су'),
    'hotdrink': (r'(?:горяч\w*|ыстык|жылы) (?:напит\w*|сусын\w*)', 'Горячие напитки', 'Ыстық сусындар'),
    'colddrink': (r'(?:холодн\w*|прохладительн\w*|салкын|суык) (?:напит\w*|сусын\w*)', 'Холодные напитки', 'Салқын сусындар'),
    'drinks': (r'напит(?:ок|к\w*)|напиточки|сусын\w*|сусндар\w*|сусындар|сушня[кг]\w*|что (?:есть )?попить|что (?:у вас )?из напитков|ишуге|ишетин\w*|попить|drinks?', 'Напитки', 'Сусындар'),
}
RULES = {k:re.compile(r'\b(?:'+v[0]+r')\b') for k,v in FAMILIES.items()}
SPECIAL = {'milkshake','cocktail','smoothie','fresh','mors','compote','sprite','fanta','icedtea'}
CATEGORIES = {'напитки','холодные напитки','горячие напитки','прохладительные напитки',
              'кисломолочные напитки','лимонады','авторский чай'}


def drink_type(q):
    return next((k for k,pat in RULES.items() if pat.search(q)), '')


def product_types(i):
    name, cat = norm(i.name), norm(i.category)
    kind = drink_type(name)
    if cat not in CATEGORIES and not (cat=='спешл меню' and kind in ('coffee','tea','icedtea','lemonade')):
        return set()
    tags = {'drinks'}
    if kind:
        tags.add(kind)
    if kind=='milkshake':
        tags.add('cocktail')
    if cat in ('холодные напитки','прохладительные напитки','лимонады') or kind=='icedtea' or ' ice' in name:
        tags.add('colddrink')
    if cat in ('горячие напитки','авторский чай') or kind=='tea' or ' hot' in name:
        tags.add('hotdrink')
    return tags
