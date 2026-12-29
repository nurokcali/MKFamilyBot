import test_engine,unittest,tempfile
from catalog import delivery_cost
from store import OrderStore
from engine import meatless_candidate
class V5(unittest.TestCase):
 def setUp(self):
  self.c=test_engine.TestBot();self.c.setUp();self.b=self.c.b;self.a=self.c.ask
 def seq(self,*qs):
  for q in qs:r=self.a(q)
  return r
 def test_exclude(self):
  r=self.seq('Только не Taksim','2','10000')
  self.assertGreaterEqual(len(set(o['restaurant'] for o in r['options'])),2)
  self.assertNotIn('Taksim',r['reply'])
 def test_guests(self):
  r=self.seq('Нас двое, один не ест мясо','10000')
  self.assertEqual(r['people'],2);self.assertTrue(r['options'])
  for o in r['options']:self.assertTrue(any(meatless_candidate(self.b.byid[x['id']]) for x in o['items']))
 def test_budget(self):
  r=self.a('Нас двое, бюджет 2500 ₸');self.assertTrue(r['options'])
  for o in r['options']:self.assertEqual(o['remaining'],2500-o['subtotal']);self.assertLessEqual(o['subtotal'],2500)
 def test_hours(self):
  self.a('Две одинаковые пиццы')
  r=self.a('Во сколько закрывается Taksim?');self.assertIn('24:00',r['reply'])
  r=self.a('Wok Point');self.assertEqual(r['subtotal'],5380);self.assertEqual(r['cart'][0]['qty'],2)
 def test_veg(self):
  r=self.a('Пицца без мяса');self.assertIn('Маргарита',r['reply'])
  for word in ['Цезарь','ДУО']:self.assertNotIn(word,r['reply'])
 def test_mix(self):
  r=self.a('Один любит острое, второй нет');self.assertEqual(r['people'],2);self.assertTrue(r['options'])
  for o in r['options']:self.assertEqual({self.b.byid[x['id']].spicy for x in o['items']},{'острое','неострое'})
 def test_multi(self):
  r=self.seq('Плов из AFSONA и десерт из NAN','1','доставка','город')
  self.assertEqual(r['delivery_from'],1200);self.assertEqual(len(r['cart']),2)
  r=self.seq('DEMO-1','как можно скорее','наличными','да')
  self.assertEqual(r['stage'],'done');self.assertEqual(len(self.c.orders[-1]['delivery_by_restaurant']),2)
 def test_history(self):
  with tempfile.TemporaryDirectory() as d:
   db=OrderStore(d+'/db');self.b.lookup=db.lookup;self.b.remember=db.remember;self.b.save_order=db.save
   r=self.seq('Хочу ролл Филадельфия жареная','1','самовывоз','как можно скорее','картой','да')
   self.assertEqual(r['stage'],'done')
   self.b.sessions.clear();self.b.history.clear()
   q='Повтори мой прошлый заказ из Friday'
   self.assertFalse(self.a(q,'other')['options']);self.assertFalse(self.a(q)['cart']);self.assertEqual(self.a('да')['subtotal'],3690)
 def test_allergy(self):
  self.assertIn('кухн',self.a('алергия на орехи')['reply'])
  self.assertIn('Пицца',self.a('Хочу пиццу')['reply'])
 def test_boundaries(self):
  for zone,n in [('city',7000),('outside',15000)]:
   self.assertEqual(delivery_cost(n-10,zone)[0],600);self.assertEqual(delivery_cost(n,zone)[0],0)
 def test_friday(self):
  r=self.seq('Хочу ролл Филадельфия жареная','1');self.assertIn('нет напитков',r['reply'])
  self.assertEqual(self.a('добавь бургер')['subtotal'],6280)
  self.assertEqual(self.a('убери ролл Филадельфия жареная')['subtotal'],2590)
  self.assertFalse(self.seq('доставка','город','очисти корзину')['cart'])
 def test_closed(self):
  self.c.now=self.c.now.replace(hour=23,minute=50)
  self.assertFalse(self.a('Taksim на двоих до 10000')['options'])
