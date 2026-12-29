import unittest
from unittest.mock import patch
from datetime import timedelta
from catalog import REST
import schedule_rules as rules
import test_engine

class IndividualHours(unittest.TestCase):
    def setUp(self):
        mode=patch.dict('os.environ',{'DELIVERY_HOURS_MODE':'restaurant'});mode.start();self.addCleanup(mode.stop)
        self.c=test_engine.TestBot();self.c.setUp();self.a=self.c.ask;self.s=self.c.b.session('test')
    def at(self,h,m,sec=0):self.c.now=self.c.now.replace(hour=h,minute=m,second=sec)
    def cart(self,name):
        i=next(i for i in self.c.catalog if i.restaurant==name);self.s.restaurant=name;self.s.cart={i.id:1};self.s.stage='method'
    def seq(self,*ms):
        for m in ms:r=self.a(m)
        return r
    def test_all_minutes_independent(self):
        start=self.c.now.replace(hour=0,minute=0,second=0,microsecond=0)
        for minute in range(1440):
            now=start+timedelta(minutes=minute)
            for name,r in REST.items():
                expected=any(a+d<=minute and minute+60<b+d+(1440 if b<=a else 0) for _,a,b in r.locations for d in (-1440,0,1440))
                self.assertEqual(rules.possible(now,[name]),expected,(minute,name))
    def test_afsona_midnight(self):
        self.at(23,30);self.cart('AFSONA')
        r=self.seq('доставка','город','DEMO-1','завтра в 00:30','картой','да');self.assertEqual(r['stage'],'done');self.assertEqual(len(self.c.orders),1)
    def test_afsona_exact_close(self):
        self.at(23,30);self.cart('AFSONA');r=self.seq('доставка','город','DEMO-1','завтра в 02:00');self.assertEqual(r['stage'],'time');self.assertFalse(self.c.orders)
    def test_taksim_late(self):
        self.at(23,0);self.cart('Taksim Fast Food');self.assertEqual(self.a('доставка')['stage'],'method');self.assertFalse(self.c.orders)
    def test_nan_early(self):
        self.at(7,0);self.cart('NAN Cakes&Bakes');self.assertEqual(self.seq('доставка','город','DEMO-1','08:00','картой','да')['stage'],'done')
    def test_nan_before_open(self):
        self.at(6,59);self.cart('NAN Cakes&Bakes');self.assertEqual(self.a('доставка')['stage'],'method')
    def test_multi(self):
        self.at(23,0);self.assertFalse(rules.possible(self.c.now,['AFSONA','Taksim Fast Food']));self.assertTrue(rules.possible(self.c.now,['AFSONA','Afsona Family']))
    def test_no_restaurant(self):
        self.at(3,0);self.assertFalse(rules.possible(self.c.now,[]))
    def test_confirmation_expired(self):
        self.at(23,30);self.cart('AFSONA');self.seq('доставка','город','DEMO-1','завтра в 00:30','картой');self.c.now+=timedelta(seconds=1);self.assertEqual(self.a('да')['stage'],'time');self.assertFalse(self.c.orders)
    def test_info(self):
        self.assertIn('графику',self.a('До скольки доставка')['reply'])
