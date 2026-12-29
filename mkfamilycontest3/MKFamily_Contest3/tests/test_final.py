import unittest,test_engine
from unittest.mock import patch
from datetime import timedelta
from catalog import REST
import schedule_rules as rules

class Final(unittest.TestCase):
    def setUp(self):
        mode=patch.dict("os.environ",{"DELIVERY_HOURS_MODE":"common"})
        mode.start();self.addCleanup(mode.stop)
        self.c=test_engine.TestBot()
        self.c.setUp()
        self.a=self.c.ask
        self.s=self.c.b.session('test')
    def at(self,h,m,sec=0):
        self.c.now=self.c.now.replace(hour=h,minute=m,second=sec)
    def cart(self):
        i=next(i for i in self.c.catalog if i.restaurant=='AFSONA' and 'Плов' in i.name)
        self.s.restaurant=i.restaurant
        self.s.cart={i.id:1}
        self.s.stage='method'
    def seq(self,*ms):
        for m in ms:r=self.a(m)
        return r
    def test_all_minutes(self):
        start=self.c.now.replace(hour=0,minute=0)
        for minute in range(1440):
            now=start+timedelta(minutes=minute)
            for name,r in REST.items():
                expected=600<=minute<1380 and any(a<=minute and minute+60<(b if b>a else b+1440) for _,a,b in r.locations)
                self.assertEqual(rules.possible(now,[name]),expected,(minute,name))
    def test_expired(self):
        self.cart()
        self.assertEqual(self.seq('доставка','город','DEMO-1','19:50','картой')['stage'],'confirm')
        self.c.now+=timedelta(seconds=1)
        self.assertEqual(self.a('да')['stage'],'time')
        self.assertFalse(self.c.orders)
    def test_late_checkout(self):
        self.cart();self.at(22,55)
        self.seq('доставка','город','DEMO-1','23:59','картой')
        self.at(23,0)
        self.assertEqual(self.a('да')['stage'],'method')
        self.assertFalse(self.c.orders)
    def test_tomorrow(self):
        self.cart()
        self.assertEqual(self.seq('доставка','город','DEMO-1','завтра в 00:30')['stage'],'time')
        self.assertEqual(self.a('самовывоз')['stage'],'time')
        self.assertEqual(self.a('завтра в 00:30')['stage'],'payment')
    def test_change(self):
        self.cart()
        self.seq('доставка','город','DEMO-1','20:00','картой')
        self.assertEqual(self.a('лучше в 00:30')['stage'],'time')
        self.a('да');self.assertFalse(self.c.orders)
    def test_relative(self):
        self.cart();self.at(18,50,1)
        self.seq('жеткізу','қала ішінде','DEMO-1','бір сағаттан кейін')
        self.assertEqual(self.s.requested_time,'27.12 19:51')
    def test_direct(self):
        self.assertIn("24:00",self.a("Доставка в 00:30")['reply'])
        self.assertIn("60",self.a("привезите через полчаса")['reply'])
    def test_no_taksim(self):
        r=self.a("Не хочу Taksim, нас 2, 10000 тг")
        self.assertTrue(r['options']);self.assertNotIn('Taksim',r['reply'])
    def test_meatless(self):
        r=self.a('2 пиццы без мяса')
        self.assertTrue(r['options'])
        for o in r['options']:
            self.assertIn('Маргарита',o['items'][0]['name'])
            self.assertEqual(o['items'][0]['qty'],2)
    def test_multi_closing(self):
        self.at(22,50)
        self.seq('Плов из AFSONA и десерт из NAN','1','доставка','за город','DEMO-1')
        self.assertEqual(self.a('завтра в 00:10')['stage'],'time')
        self.assertFalse(self.c.orders)
    def test_mixed(self):
        r=self.a('маған екі адамға бірдеңе, острое емес')
        self.assertEqual((r['language'],r['people'],self.s.restriction),('kk',2,'nonspicy'))
    def test_upsell_declined(self):
        r=self.seq('Две одинаковые пиццы до 7000 тг','Wok Point')
        self.assertEqual(r['stage'],'upsell')
        i=self.c.b.byid[self.s.upsell_id]
        self.assertEqual(i.restaurant,'Wok Point');self.assertLessEqual(r['subtotal']+i.price,7000)
        self.assertEqual(self.seq('нет','корзина')['subtotal'],5380)
        self.assertIsNone(self.s.upsell_id)

def boundary(h,m,sec,ok):
    def test(self):
        self.at(h,m,sec);self.cart()
        r=self.a('доставка')
        if ok:
            self.assertEqual(r['stage'],'zone')
            r=self.seq('город','DEMO-1','как можно скорее','картой','да')
            self.assertEqual(r['stage'],'done');self.assertEqual(len(self.c.orders),1)
        else:
            self.assertEqual(r['stage'],'method')
            self.seq('город','DEMO-1','как можно скорее','картой','да')
            self.assertFalse(self.c.orders)
    return test
for h,m,sec,ok in [(0,0,0,False),(1,0,0,False),(9,59,59,False),(10,0,0,True),(22,59,0,True),(22,59,1,False),(23,0,0,False),(23,59,59,False)]:
    setattr(Final,f'test_delivery_{h}_{m}_{sec}',boundary(h,m,sec,ok))
