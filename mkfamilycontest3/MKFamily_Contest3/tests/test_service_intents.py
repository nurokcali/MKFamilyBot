"""Real engine conversations, fixed Aktobe time, no provider or personal data."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

import test_engine
from catalog import REST


class ServiceQuestions(unittest.TestCase):
    def setUp(self):
        env = patch.dict('os.environ', {'OPENAI_API_KEY':'','DELIVERY_HOURS_MODE':'common'})
        env.start()
        self.addCleanup(env.stop)
        self.t = test_engine.TestBot()
        self.t.setUp()
        self.ask = self.t.ask
        self.bot = self.t.b

    def state(self):
        return deepcopy({k:v for k,v in vars(self.bot.session('test')).items()
                         if k not in ('guide','quick_replies','language','model_used')})

    def dinner(self):
        r = self.ask('Подбери ужин на двоих до 10к')
        self.assertEqual(r['stage'], 'proposal')
        return r

    def basket(self):
        self.dinner()
        r = self.ask('1')
        self.assertGreater(r['subtotal'], 0)
        return r

    def directory(self, result):
        for name in REST:
            self.assertIn(name, result['reply'])
        self.assertFalse(any(x.isdigit() for x in result['quick_replies']))
        self.assertNotIn('сколько человек',result['reply'].lower())
        self.assertNotIn('₸',result['reply'])

    def test_screenshot(self):
        r = self.ask('какие заведегния у вас есть?')
        self.directory(r)
        self.assertIn('Адреса',r['quick_replies'])
        self.assertEqual(r['stage'],'intake')
        r = self.ask('какой адрес у ваших заведений')
        self.directory(r)
        self.assertIn('3 этаж',r['reply'])
        self.assertIn('1 этаж',r['reply'])
        self.assertFalse(r['cart'])
        self.assertIsNone(r['people'])

    def test_russian_spellings(self):
        for q in ('какие заведения у вас есть?', 'заведения какие у вас есть',
                  'привет! а какие у вас есть завидения?', 'какие заведния есть?',
                  'какие у вас рестараны','Сколько у вас ресторанов?', 'филиалы у вас какие?',
                  'какие кафе есть?', 'список заведений', 'рестораны','у вас какие кухни?',
                  'ПОКАЖИТЕ ВСЕ ЗАВЕДЕНИЯ!', 'какие у вас ресторанны?', 'заведениа'):
            with self.subTest(q=q):
                r = self.ask(q,q)
                self.directory(r)
                self.assertEqual(r['language'],'ru')
                self.assertIn('8 заведений',r['reply'])

    def test_address_phrasing(self):
        for q in ('где вы находитесь?', 'как до вас доехать?', 'как вас найти?',
                  'какие у вас адерса?', 'по каким адресам вы работаете?','где ваши рестораны?',
                  'а где вы расположены?', 'скинь локацию', 'адреса всех филиалов'):
            with self.subTest(q=q):
                r = self.ask(q,q)
                self.directory(r)
                self.assertIn('Keruen City',r['reply'])
                self.assertIn('52а',r['reply'])

    def test_exact_branch_data(self):
        source = json.loads((test_engine.BASE/'data/menu.json').read_text(encoding='utf-8-sig'))
        total = 0
        for row in source['restaurants']:
            r = self.ask('Какой адрес у '+row['name']+'?')
            self.assertIn(row['name'],r['reply'])
            for branch in row['branches']:
                total += 1
                self.assertIn(branch['address'],r['reply'])
                self.assertIn(branch['opens']+'–'+branch['closes'],r['reply'])
        self.assertEqual(total,9)

    def test_alias_and_branches(self):
        for q in ('адрес уок пойнта','Где ук поинт?','вок пойнт где?'):
            r = self.ask(q)['reply']
            self.assertIn('Wok Point',r)
            self.assertNotIn('Taksim',r)
        for q in ('а у трэвэлерс кофи?','где травалер кофе','адрес Traveler’s Coffee'):
            r = self.ask(q)['reply']
            self.assertIn('67, 1 этаж',r)
            self.assertIn('52а',r)
            self.assertNotIn('AFSONA',r)

    def test_kk_typing(self):
        for q in ('Қандай мейрамханалар бар?', 'кандай мейрамханалар бар',
                  'сиздерде кандай ресторандар бар','кандай заведения бар?', 'Мейрамханалар'):
            with self.subTest(q=q):
                r = self.ask(q,q)
                self.directory(r)
                self.assertEqual(r['language'],'kk')
                self.assertIn('Мекенжайлар',r['quick_replies'])
        r = self.ask('мекен жайлары кандай')
        self.directory(r)
        self.assertEqual(r['language'],'kk')
        self.assertIn('Wok Point',self.ask('екінші ше?')['reply'])
        self.assertIn('24:00',self.ask('жумыс уакыты')['reply'])
        self.assertEqual(self.ask('адреса')['language'],'kk')

    def test_kz_language_lock(self):
        self.ask('қазақша')
        self.assertIn('Ақтөбе',self.ask('Адреса')['reply'])
        r=self.ask('новйй заказ')
        self.assertEqual(r['language'],'kk')
        self.assertEqual(self.ask('список ресторанов')['language'],'kk')

    def test_named_location_filter(self):
        r = self.ask('какие заведения есть в керуен сити?')
        self.assertIn('Wok Point', r['reply'])
        self.assertIn('Taksim Fast Food', r['reply'])
        self.assertIn('Friday', r['reply'])
        self.assertNotIn('AFSONA', r['reply'])
        self.assertNotIn('52а', self.ask('адреса')['reply'])
        self.directory(self.ask('Все заведения'))

    def test_category_search(self):
        r = self.ask('В каких заведениях есть донеры?')
        self.assertIn('Taksim Fast Food',r['reply'])
        self.assertNotIn('Wok Point',r['reply'])
        self.assertIn('Keruen City',self.ask('1')['reply'])
        self.assertTrue(self.ask('Какие роллы есть в ресторане Wok Point?')['menu_view'])

    def test_numbers_never_select_saved_dinner(self):
        original = self.dinner()
        saved = self.state()
        self.directory(self.ask('заведения какие у вас есть?'))
        self.assertIn('Wok Point',self.ask('2')['reply'])
        self.assertIn("Traveler's Coffee",self.ask('а у восьмого?')['reply'])
        self.assertIn('AFSONA',self.ask('а у пятого?')['reply'])
        self.assertEqual(self.state(),saved)
        r = self.ask('К заказу')
        self.assertEqual(r['options'],original['options'])
        self.assertFalse(r['cart'])
        self.assertTrue(self.ask('1')['cart'])

    def test_unknown_index(self):
        self.dinner()
        self.ask('Рестораны')
        for q in ['9','0']:
            self.assertIn('номер',self.ask(q)['reply'])
        self.assertIn('Wok Point',self.ask('а у второго?')['reply'])
        self.assertEqual(self.state()['cart'],{})

    def test_name_then_menu(self):
        self.ask('сколько у вас заведений?')
        self.assertIn('Адреса',self.bot.session('test').quick_replies)
        r=self.ask('уок пойнт')
        self.assertIn('Меню Wok Point',r['quick_replies'])
        r=self.ask('а что там есть?')
        self.assertEqual({i['restaurant'] for i in r['menu_view']['items']},{'Wok Point'})
        self.assertFalse(r['cart'])

    def test_kazakh_menu_button(self):
        self.ask('Қандай мейрамханалар бар?')
        r=self.ask('7')
        self.assertIn('Sarqyt мәзірі', r['quick_replies'])
        r=self.ask('Sarqyt мәзірі')
        self.assertEqual({i['restaurant'] for i in r['menu_view']['items']},{'Sarqyt'})
        self.assertEqual(r['language'],'kk')

    def test_preserve_dish_focus(self):
        first=self.ask('какие роллы есть в Wok Point?')['menu_view']['items'][0]
        self.ask('заведения?')
        self.ask('адреса?')
        self.assertEqual(self.ask('Подробнее 1')['menu_view']['focus'],first['id'])

    def test_keep_cart(self):
        original=self.basket()
        saved=self.state()
        for q in ('где находится Sarqyt?', 'все заведения', 'адреса', 'что открыто сейчас?'):
            r=self.ask(q)
            self.assertEqual(self.state(),saved)
            self.assertIn('К заказу',r['quick_replies'])
        self.assertEqual(self.ask('К заказу')['cart'],original['cart'])
        self.assertFalse(self.t.orders)

    def test_during_survey(self):
        self.assertEqual(self.ask('ужин на двоих')['stage'],'budget')
        self.directory(self.ask('какие у вас заведения?'))
        r=self.ask('10к')
        self.assertEqual((r['stage'],r['budget'],r['people']),('proposal',10000,2))

    def test_delivery_address_not_consumed(self):
        r=self.basket()
        if r['stage']=='upsell':
            self.ask('нет')
        self.ask('доставка')
        self.assertEqual(self.ask('город')['stage'],'address')
        saved=self.state()
        self.directory(self.ask('какой адрес у ваших заведений'))
        self.assertEqual(self.state(),saved)
        self.assertEqual(self.ask('DEMO-2')['stage'],'time')
        self.assertEqual(self.state()['address'],'DEMO-2')

    def test_no_accidental_confirmation(self):
        r = self.basket()
        if r['stage']=='upsell':
            self.ask('нет')
        self.ask('самовывоз')
        self.ask('как можно скорее')
        self.assertEqual(self.ask('картой')['stage'],'confirm')
        self.directory(self.ask('заведения'))
        self.assertEqual(self.ask('да')['stage'],'confirm')
        self.assertFalse(self.t.orders)
        self.assertEqual(self.ask('да')['stage'],'done')
        self.directory(self.ask('какие заведения у вас есть?'))
        self.assertEqual(self.ask('новйй заказ')['stage'],'intake')
        self.assertEqual(len(self.t.orders),1)

    def test_restart_typo(self):
        for cmd in ('новйй заказ','новый заказ','новй заказ','новий заказ','НОВЫЙ ЗАКЗ!',
                    'начни новый заакз','хочу сделать новый заказ пожалуйста','новыйзаказ',
                    'давай начнем сначала','жана тапсырыс','жаңа тапсырыс','жана заказ','жана тапсырыс берейин'):
            with self.subTest(cmd=cmd):
                self.basket()
                self.ask('заведения')
                r=self.ask(cmd)
                self.assertEqual(r['stage'],'intake')
                self.assertFalse(r['cart'] or r['options'] or r['people'] or r['budget'])
                self.assertFalse(self.bot.session('test').guide.directory)
        self.assertFalse(self.t.orders)

    def test_non_destructive(self):
        self.basket()
        before=self.state()
        for text in ('не начинай новый заказ','не хочу новый заказ','не начинай новйй заказ',
                     'не сбрасывай заказ', 'новый заказ?', 'как создать новый заказ?',
                     'где кнопка новый заказ','почему новый заказ', 'новый заказ не нужен',
                     'жана тапсырыс керек емес','жаңа тапсырыс бастама','мой заказ'):
            with self.subTest(text=text):
                self.ask(text)
                self.assertEqual(self.state(),before)
        self.assertFalse(self.t.orders)

    def test_compound_restart(self):
        self.basket()
        r=self.ask('Новйй заказ, ужин на троих до 15к')
        self.assertEqual((r['stage'],r['budget'],r['people']),('proposal',15000,3))
        self.assertFalse(r['cart'])

    def test_night_status(self):
        self.t.now=self.t.now.replace(hour=0,minute=35)
        r=self.ask('Какие заведения сейчас открыты?')['reply']
        self.assertNotIn('Wok Point',r)
        self.assertIn('AFSONA',r)
        self.assertIn('заказ до закрытия не успеет',r)
        closed=self.ask('а какие рестораны закрыты?')['reply']
        self.assertIn('Wok Point',closed)
        self.assertNotIn('AFSONA',closed)
        self.assertIn('закрыто', self.ask('вок пойнт открыт?')['reply'])

    def test_none_open(self):
        self.t.now=self.t.now.replace(hour=3)
        r=self.ask('что сейчас открыто?')
        self.assertIn('все заведения закрыты',r['reply'])
        self.assertIn('Часы работы',r['quick_replies'])
        self.directory(self.ask('Часы работы'))

    def test_two_schedules(self):
        self.t.now=self.t.now.replace(hour=7,minute=15)
        r=self.ask('где находится травалер кофе?')['reply']
        self.assertIn('07:00–01:00 · открыто',r)
        self.assertIn('08:00–02:00 · закрыто',r)
