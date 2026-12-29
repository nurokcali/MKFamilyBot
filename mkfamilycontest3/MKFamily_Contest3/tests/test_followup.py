import unittest
from unittest.mock import patch
import test_engine
from catalog import money
from menu_index import japanese

class Followup(unittest.TestCase):
    def setUp(self):
        env=patch.dict('os.environ',{'OPENAI_API_KEY':'','DELIVERY_HOURS_MODE':'common'})
        env.start()
        self.addCleanup(env.stop)
        self.t=test_engine.TestBot()
        self.t.setUp()
        self.a=self.t.ask
    def venues(self,r):
        return {i['restaurant'] for i in r['menu_view']['items']}
    def late(self):
        self.t.now=self.t.now.replace(hour=0,minute=35)
    def test_screenshot(self):
        self.late()
        self.a('какие есть роллы?')
        one=self.a('с другого заведения нет?')
        self.assertEqual(self.venues(one),{"Traveler's Coffee"})
        two=self.a('с другого заведения нет?')
        self.assertIn('час',two['reply'])
        self.assertNotEqual(one['reply'],two['reply'])
        self.assertFalse(two['cart'])
    def test_sushi_at_night(self):
        self.late()
        self.a('есть суши?')
        r=self.a('с другого заведения нет?')
        self.assertIn('Afsona Family',r['reply'])
        self.assertTrue(all(japanese(self.t.b.byid[i['id']]) for i in r['menu_view']['items']))
        self.assertIn('AFSONA',self.a('да')['reply'])
        self.assertFalse(self.t.orders)
    def test_repeat(self):
        self.a('какие роллы есть в вок пойнт?')
        seen={'Wok Point'}
        for q in ['из другого ресторана есть?','а где ещё?','другое заведение']:
            r=self.a(q)
            self.assertTrue(self.venues(r).isdisjoint(seen))
            seen.update(self.venues(r))
    def test_filter(self):
        self.a('какие есть роллы с лососем в Wok Point?')
        r=self.a('а в другом кафе?')
        self.assertNotIn('Wok Point',self.venues(r))
        for i in r['menu_view']['items']:
            self.assertTrue(self.t.b.menu.matches(self.t.b.byid[i['id']],('salmon',)))
    def test_no_alternatives(self):
        self.a('какие есть донеры?')
        answers=[self.a('с другого заведения нет?')['reply'] for i in range(3)]
        self.assertEqual(len(set(answers)),3)
        self.assertIn('Taksim',answers[0])
    def test_kk(self):
        self.a('Қандай роллдар бар?')
        r=self.a('баска жерден бар ма?')
        self.assertEqual(r['language'],'kk')
        self.assertNotIn('Wok Point',self.venues(r))
        self.assertIn('Keruen',self.a('мекенжайы қандай?')['reply'])
        self.assertEqual(self.a('қайсысы дәмдірек?')['menu_view']['kind'],'compare')
    def test_hours(self):
        r=self.a('какие роллы есть в Wok Point?')
        self.assertIn('24:00',self.a('а до скольки работает?')['reply'])
        self.assertIn('Keruen City',self.a('а где находится?')['reply'])
        self.assertIn('15 000',self.a('доставка сколько стоит?')['reply'])
        self.assertEqual(self.a('второй')['menu_view']['focus'],r['menu_view']['items'][1]['id'])
    def test_cost(self):
        r=self.a('какие есть роллы?')
        a=self.a('а сколько стоят 2 порции?')
        for i in r['menu_view']['items']:self.assertIn(money(i['price']*2),a['reply'])
        self.assertFalse(a['cart'])
    def test_cheap(self):
        r=self.a('какие есть роллы?')
        price=min(i['price'] for i in r['menu_view']['items'])
        a=self.a('дороговато')
        self.assertTrue(all(i['price']<price for i in a['menu_view']['items']))
    def test_return(self):
        original=self.a('ужин на троих до 10к')
        self.a('какие есть роллы?')
        self.a('в другом заведении есть?')
        self.assertIn('10 000',self.a('сколько осталось?')['reply'])
        r=self.a('к заказу')
        self.assertEqual(r['options'],original['options'])
        self.assertFalse(self.t.orders)
    def test_checkout_detour(self):
        for q in ['ролл с цыплёнком','1','самовывоз','как можно скорее','картой']:r=self.a(q)
        self.assertEqual(r['stage'],'confirm')
        self.a('какие виды роллов?')
        self.a('из другого ресторана можно?')
        self.a('да')
        self.assertFalse(self.t.orders)
        self.assertEqual(self.a('к заказу')['subtotal'],2190)
    def test_unknown(self):
        self.a('Какие есть роллы?')
        q='а с этим как вообще?'
        self.assertNotEqual(self.a(q)['reply'],self.a(q)['reply'])
    def test_two_portions(self):
        self.a('какие есть роллы?')
        r=self.a('а можно на двоих до 5к?')
        self.assertEqual(r['menu_view']['topic'],'roll')
        self.assertIn('2 порц.',r['reply'])
        self.assertTrue(all(i['price']*2<=5000 for i in r['menu_view']['items']))
        self.assertFalse(r['cart'])
    def test_change(self):
        self.a('какие есть пиццы?')
        r=self.a('не хочу пиццу, давай роллы')
        self.assertEqual(r['menu_view']['topic'],'roll')
        self.assertFalse(r['cart'])
