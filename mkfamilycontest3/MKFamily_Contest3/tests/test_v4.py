import unittest,os
from unittest.mock import patch
import test_engine
from datetime import timedelta
class V4(unittest.TestCase):
    def setUp(self):
        key=patch.dict(os.environ,OPENAI_API_KEY="")
        key.start();self.addCleanup(key.stop)
        self.case=test_engine.TestBot();self.case.setUp();self.ask=self.case.ask
def basket(brand,n):
    def check(self):
        budget=5000*n
        r=self.ask(f"{brand}, нас {n} человек, бюджет {budget} тг")
        self.assertTrue(r['options'],r['reply'])
        for o in r['options']:
            self.assertEqual(o['restaurant'],brand)
            self.assertLessEqual(o['subtotal'],budget)
            self.assertEqual(sum(x['qty'] for x in o['items']),n)
            self.assertEqual(o['subtotal'],sum(x['price']*x['qty'] for x in o['items']))
            for x in o['items']:
                i=self.case.b.byid[x['id']]
                self.assertEqual((i.restaurant,i.name,i.price),(brand,x['name'],x['price']))
    return check
from catalog import REST
for j,brand in enumerate(REST):
    for n in range(1,11):setattr(V4,f'test_brand_{j}_{n}',basket(brand,n))
def dialogue(q,kind):
    def check(self):
        if kind in ('clear','stay','remove','late'):
            self.ask('Хочу ролл Филадельфия жареная');self.ask('1')
        if kind=='late':
            for m in ['самовывоз','как можно скорее','картой']:self.ask(m)
            self.case.now+=timedelta(minutes=70)
        r=self.ask(q)
        if kind=='late':self.assertEqual(r['stage'],'time');self.assertFalse(self.case.orders)
        elif kind=='stay':self.assertEqual(r['subtotal'],3690)
        elif kind in ('clear','remove'):self.assertFalse(r['cart']);self.assertNotIn('Доставка',r['reply'])
        elif kind=='diet':self.assertEqual(self.case.orders[-1]['kind'],'dietary');self.assertTrue(self.case.orders[-1]['dietary_review'])
        else:self.assertIn(kind,r['reply'].lower())
    return check
for j,(q,k) in enumerate([('Хачу пицу','пицц'),('Хочу пицу','пицц'),('пица','пицц'),('хачу бургир','бургер'),('хочу дессерт','торт'),('хочу дессерты','торт'),('очисти корзину','clear'),('удали всё','clear'),('себетті тазала','clear'),('не добавь бургер','stay'),('не удаляй ролл','stay'),('убери ролл Филадельфия жареная','remove'),('да','late'),('алергия на орехи','diet'),('аллергия на арахис','diet'),('peanut allergy','diet'),('хочу не пиццу','вместо'),('привезите через 10 минут','60'),('через 5 минут','60'),('какая погода сегодня','меню')]):
    setattr(V4,f'test_dialogue_{j}',dialogue(q,k))
