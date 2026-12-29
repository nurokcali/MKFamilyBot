"""Regression tests for the bilingual screenshot dialogues at a fixed service time."""
import unittest
import test_engine

MIXED='таксимнен цезарь берші , сосын сусынға милкшейк бар ма?'
TAKSIM='Taksim Fast Food'
SHAKES={'MK503','MK504','MK505'}
COCKTAILS=SHAKES|{'MK506','MK507'}


class DrinkTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_engine.TestBot()
        self.fixture.setUp()
        self.bot=self.fixture.b
        self.ask=self.fixture.ask

    @property
    def s(self):
        return self.bot.session('test')

    def tearDown(self):
        self.assertFalse(self.fixture.orders, 'Browsing must not send an order to the operator')

    def test_screenshot_list_then_cocktail(self):
        r=self.ask('сусындар тізімін берші')
        self.assertIn('Коктейльдер',r['quick_replies'])
        self.assertEqual(len(self.s.guide.rows),6)
        for term in ('Коктейль','Милкшейк','Смузи','Лимонад','Сок','Чай'):
            self.assertIn(term,r['reply'])
        self.assertNotRegex(r['reply'],'адамға|бюджет|жеткізу|алып кету')
        r=self.ask('коктейль')
        self.assertEqual(set(self.s.guide.rows),COCKTAILS)
        self.assertEqual((r['language'],r['cart'],r['stage']),('kk',[],'intake'))
        self.assertNotIn('Бонаква',r['reply'])

    def test_russian_keyboard(self):
        self.ask('сусындар тизимин берши')
        for q in ('милкшэйк','сутти коктейль','сүт коктейлі','milkshake','милк шейк'):
            self.assertEqual(self.ask(q)['language'],'kk')
            self.assertEqual(set(self.s.guide.rows),SHAKES)
        self.ask('коктел')
        self.assertEqual(set(self.s.guide.rows),COCKTAILS)

    def test_number_then_explicit_add(self):
        self.ask('Сусындар')
        self.ask('Коктейльдер')
        r=self.ask('2')
        self.assertIn('Орео',r['reply'])
        self.assertFalse(r['cart'])
        self.assertEqual(self.ask('қос')['subtotal'],2690)
        self.assertEqual(self.s.cart,{'MK507':1})

    def test_contents_and_comparison_in_kazakh(self):
        self.ask('қандай милкшейк бар?')
        compare=self.ask('Қайсысы дәмдірек?')['reply']
        self.assertIn('карамель',compare)
        self.assertIn('жержаңғақ',compare)
        self.ask('2')
        r=self.ask('Ішінде не бар?')
        self.assertIn('жержаңғақ пастасы',r['reply'])
        self.assertNotIn('Густой',r['reply'])
        self.assertFalse(r['cart'])

    def test_flavor_followup(self):
        self.ask('сусындар')
        self.ask('милкшейк')
        self.ask('Орео')
        self.assertEqual(self.s.guide.rows,('MK507',))
        self.ask('Сникерс')
        self.assertEqual(self.s.guide.rows,('MK504',))
        self.ask('смузи с манго есть?')
        self.assertEqual(self.s.guide.rows,('MK725',))

    def test_unavailable_flavor(self):
        r=self.ask('Есть фисташковый милкшейк?')
        self.assertIn('не нашёл',r['reply'])
        self.assertFalse(self.s.guide.rows)
        self.assertFalse(r['cart'])

    def test_paging(self):
        self.ask('покажи напитки')
        previous=set(self.s.guide.rows)
        for q in ('покажи ещё','другие напитки','ещё'):
            self.ask(q)
            self.assertTrue(self.s.guide.rows)
            self.assertTrue(previous.isdisjoint(self.s.guide.rows))
            previous.update(self.s.guide.rows)

    def test_subcategories(self):
        self.ask('Сусындар')
        for q,key in [('шырын','juice'),('айран','ayran'),('су','water'),('морс','mors'),
                      ('шай','tea'),('кофе','coffee'),('лимонад','lemonade'),('кола','cola'),
                      ('салқын шай','icedtea'),('смузи','smoothie'),('салқын сусындар','colddrink'),
                      ('ыстық сусындар','hotdrink')]:
            with self.subTest(text=q):
                r=self.ask(q)
                self.assertEqual(self.s.guide.topic,key)
                self.assertTrue(self.s.guide.rows)
                self.assertTrue(all(key in self.bot.menu.kind[k] for k in self.s.guide.rows))
                self.assertFalse(r['cart'])

    def test_all_venues(self):
        for name in {i.restaurant for i in self.bot.items}:
            with self.subTest(restaurant=name):
                r=self.ask('Покажи напитки в '+name,name)
                g=self.bot.session(name).guide
                self.assertEqual(g.venue,name)
                self.assertEqual(bool(g.pool),name!='Friday')
                for k in g.pool:
                    self.assertEqual(self.bot.byid[k].restaurant,name)
                    self.assertIn('drinks',self.bot.menu.kind[k])
                self.assertFalse(r['cart'])

    def test_compact_budget_and_no_automatic_substitution(self):
        self.ask('Сусындар 1к дейін')
        self.assertTrue(self.s.guide.pool)
        self.assertLessEqual(max(self.bot.byid[k].price for k in self.s.guide.pool),1000)
        r=self.ask('милкшейк')
        self.assertIn('Бюджетке',r['reply'])
        self.assertFalse(r['cart'])
        self.assertFalse(self.s.guide.rows)

    def test_screenshot_both_intents(self):
        r=self.ask(MIXED)
        self.assertEqual(self.s.cart,{'MK036':1})
        self.assertEqual(r['subtotal'],2190)
        for fragment in ('Цезарь','2 190','Taksim Fast Food мәзірінде милкшейк жоқ',
                         'Afsona Family','2 490','Айран','690','2 880'):
            self.assertIn(fragment,r['reply'])
        self.assertNotRegex(r['reply'],'Неше адам|жеткізу|алып кету')
        self.assertIn('Басқа жерден',r['quick_replies'])

    def test_mixed_local_alternative_and_return(self):
        self.ask(MIXED)
        seen={'MK044'}
        for q in ('басқа вариант бар ма','тағы көрсет'):
            r=self.ask(q)
            self.assertTrue(self.s.guide.rows)
            self.assertTrue(seen.isdisjoint(self.s.guide.rows))
            seen.update(self.s.guide.rows)
            self.assertTrue(all(self.bot.byid[k].restaurant==TAKSIM for k in self.s.guide.rows))
            self.assertNotIn('Wok Point',r['reply'])
            self.assertEqual(self.s.cart,{'MK036':1})
        self.assertEqual(self.ask('тапсырысқа оралу')['stage'],'method')

    def test_mixed_other_venue(self):
        self.ask(MIXED)
        r=self.ask('Басқа жерден')
        self.assertEqual(set(self.s.guide.rows),SHAKES)
        self.assertIn('Afsona Family',r['reply'])
        self.ask('1')
        self.assertIn('бөлек',self.ask('Қос')['reply'])
        self.assertEqual(self.s.cart,{'MK036':1})

    def test_other_restaurant_after_local_list(self):
        self.ask(MIXED)
        self.ask('басқа вариант бар ма')
        r=self.ask('Басқа жерден')
        self.assertEqual(set(self.s.guide.rows),SHAKES)
        self.assertEqual(r['subtotal'],2190)

    def test_available_soft_drink_requires_consent(self):
        r=self.ask('Таксимнен цезарь берші, сосын айран бар ма?')
        self.assertEqual(r['subtotal'],2190)
        self.assertIn('Айран',r['reply'])
        self.assertEqual(self.ask('Қос')['subtotal'],2880)

    def test_local_alternative_drink_add(self):
        self.ask(MIXED)
        self.ask('Басқа сусындар')
        self.ask('шырын')
        self.assertEqual(self.ask('қос')['subtotal'],2780)
        self.assertEqual(self.s.cart,{'MK036':1,'MK047':1})

    def test_mixed_accept(self):
        for q in ('иә','Қос'):
            self.ask(MIXED,q)
            self.assertEqual(self.ask(q,q)['subtotal'],2880)
            self.assertEqual(self.bot.session(q).cart,{'MK036':1,'MK044':1})

    def test_mixed_decline(self):
        self.ask(MIXED)
        r=self.ask('жоқ')
        self.assertEqual(r['subtotal'],2190)
        self.assertNotIn('Айран',r['reply'])

    def test_existing_budget(self):
        self.s.budget=2500
        r=self.ask(MIXED)
        self.assertEqual(self.s.cart,{'MK036':1})
        self.assertNotIn('Қос',r['quick_replies'])
        self.assertNotIn('Айран',r['reply'])

    def test_two_questions_never_order(self):
        r=self.ask('таксимде цезарь бар ма, сосын сусынға милкшейк бар ма?')
        self.assertFalse(r['cart'])
        self.assertIn('Цезарь',r['reply'])
        self.assertIn('милкшейк жоқ',r['reply'])

    def test_unmatched_modifier_never_order(self):
        r=self.ask('Таксимнен цезарь с креветками берші, сосын милкшейк бар ма?')
        self.assertFalse(r['cart'])
        self.assertIn('қоспадым',r['reply'])

    def test_two_turn_cart(self):
        self.assertEqual(self.ask('Таксимнен цезарь берші')['subtotal'],2190)
        r=self.ask('милкшейк бар ма')
        self.assertIn('милкшейк жоқ',r['reply'])
        self.assertEqual(self.ask('Қос')['subtotal'],2880)

    def test_russian_mixed(self):
        r=self.ask('Дайте цезарь из таксима, а из напитков есть молочные коктейли?')
        self.assertEqual(r['language'],'ru')
        self.assertIn('нет милкшейков',r['reply'])
        self.assertEqual(self.s.cart,{'MK036':1})
        self.ask('другие варианты')
        self.assertEqual(self.s.guide.venue,TAKSIM)

    def test_where_else(self):
        self.ask('Есть милкшейк в Taksim?')
        self.ask('а где есть?')
        self.assertEqual(set(self.s.guide.rows),SHAKES)
        self.assertFalse(self.s.cart)

    def test_proposal_not_lost(self):
        r=self.ask('Маған 2 адамға кешкі ас керек 5к')
        self.assertTrue(r['options'])
        self.ask('сусындар тізімін берші')
        r2=self.ask('тапсырысқа оралу')
        self.assertEqual(r['options'],r2['options'])
        self.assertEqual((r2['stage'],r2['people'],r2['budget']),('proposal',2,5000))

    def test_late_read_only(self):
        self.fixture.now=self.fixture.now.replace(hour=4)
        r=self.ask('какие есть милкшейки?')
        self.assertTrue(self.s.guide.readonly)
        self.assertIn('для справки',r['reply'])
        self.ask('1')
        self.assertFalse(self.ask('добавь')['cart'])

    def test_short_flavor_request(self):
        self.ask('сусындар')
        self.ask('коктейль')
        self.ask('шоколадный')
        self.assertEqual(set(self.s.guide.rows),{'MK504','MK507'})
        self.ask('с карамелью')
        self.assertEqual(self.s.guide.rows,('MK503',))

    def test_cheapest_from_requested_family(self):
        self.ask('милкшейк түрлері')
        self.assertFalse(self.ask('ең арзаны қайсы?')['cart'])
        r=self.ask('ең арзанын берші')
        self.assertEqual(r['subtotal'],2490)
        self.assertEqual(self.s.cart,{'MK503':1})

    def test_reset(self):
        self.ask(MIXED)
        r=self.ask('жаңа тапсырыс')
        self.assertFalse(r['cart'])
        self.assertFalse(self.s.guide.active)
        self.ask('коктейль')
        self.assertEqual(set(self.s.guide.rows),COCKTAILS)


if __name__=='__main__':
    unittest.main()
