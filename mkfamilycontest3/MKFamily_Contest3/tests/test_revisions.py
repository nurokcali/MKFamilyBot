"""Unscripted follow-ups and submission evidence. No real provider calls."""
import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch
from store import OrderStore
import test_engine as setup
from engine import budget_from

ASIAN='Сәлем! Хочу что-нибудь азиатское, нас двое, до 7 000 ₸'
TWO='3 плова из AFSONA и 2 чизкейка из NAN'
LIMIT='Бешбармак на шестерых до пятнадцати тысяч'


class Revisions(unittest.TestCase):
    def setUp(self):
        env=patch.dict('os.environ',{'DELIVERY_HOURS_MODE':'common','OPENAI_API_KEY':''})
        env.start()
        self.addCleanup(env.stop)
        self.t=setup.TestBot()
        self.t.setUp()
        self.t.now=self.t.now.replace(hour=17,minute=0)

    def seq(self,*questions,sid='demo'):
        for q in questions:out=self.t.ask(q,sid)
        return out

    def test_limit_in_words(self):
        first=self.seq(LIMIT)
        self.assertEqual((first['budget'],first['minimum_budget']),(15000,29940))
        last=self.seq('Увеличить','до тридцати тысяч')
        self.assertEqual((last['people'],last['budget'],last['options'][0]['subtotal']),(6,30000,29940))

    def test_words_kk(self):
        for n,(q,count,budget) in enumerate((
            ('Бізге екі адамға жеті мыңға тамақ керек',2,7000),
            ('Салем, маган еки адамга жети мын тенгеге азиялык кухня, ащы емес',2,7000),
            ('менде он бес мың теңге, бес адамға не бар?',5,15000),
            ('бизге он еки адамга туски ас кырык мын',12,40000),
            ('Төрт адамға тамақ керек, бюджет он бір мың',4,11000))):
            out=self.seq(q,sid=str(n))
            self.assertEqual((out['language'],out['people'],out['budget']),('kk',count,budget),q)
            self.assertTrue(out['options'])
            for o in out['options']:
                self.assertLessEqual(o['subtotal'],budget)
                self.assertEqual(sum(i['qty'] for i in o['items']),count)

    def test_just_amount(self):
        self.assertEqual(self.seq("Что-нибудь до пяти тысяч тенге")['stage'],'people')
        out=self.seq("двое")
        self.assertEqual((out['stage'],out['people'],out['budget']),('proposal',2,5000))

    def test_portions(self):
        r=self.seq('Хочу три порции плова из Афсоны до 12 тыс')
        self.assertTrue(r['options'])
        for opt in r['options']:
            self.assertEqual(sum(i['qty'] for i in opt['items']),3)
            self.assertLessEqual(opt['subtotal'],12000)
            self.assertEqual(opt['restaurant'],'AFSONA')

    def test_relative_guest_count(self):
        out=self.seq(ASIAN,"ещё 2 человека будет")
        self.assertEqual((out['people'],out['budget']),(4,7000))
        self.assertTrue(out['options'])
        self.assertEqual(self.seq("на одного человека меньше")['people'],3)
        self.assertEqual(self.seq("минус 4 гостя")['people'],3)

    def test_per_head_not_confused_with_total(self):
        out=self.seq("Нас двое, каждому по пять тысяч, азиатское","плюс один человек")
        self.assertEqual((out['people'],out['budget']),(3,15000))
        self.assertEqual(self.seq("тағы екі адам қосылады")['budget'],25000)

    def test_cheaper_still_serves_everyone(self):
        a=self.seq("до 5 000 ₸","нас двое","теперь нас трое")
        b=self.seq("давай подешевле")
        self.assertLess(b['options'][0]['subtotal'],a['options'][0]['subtotal'])
        self.assertEqual((b['budget'],sum(i['qty'] for i in b['options'][0]['items'])),(5000,3))
        self.assertFalse(b['cart'] or b['menu_view'])

    def test_price_followup_keeps_spiciness(self):
        a=self.seq(ASIAN,"А без острого?")
        b=self.seq("Есть дешевле?")
        self.assertTrue(b['options'])
        self.assertEqual((a['budget'],a['people']),(b['budget'],b['people']))
        for o in b['options']:
            self.assertTrue(all(self.t.b._safe(self.t.b.byid[i["id"]]) for i in o['items']))

    def test_demo_and_time_are_not_budget(self):
        for q in ['DEMO-2 к 19:00','ДЕМО 1 к 20','1 к 19:00','на 6 к 19:00']:
            self.assertIsNone(budget_from(q))
        self.assertEqual(budget_from("До 7к к 19:00"),7000)

    def test_all_in_one_cyrillic(self):
        r=self.seq(ASIAN,'1','нет','доставка по городу ДЕМО-2 к 19:00 картой')
        self.assertEqual((r['stage'],r['delivery_from'],r['budget']),("confirm",600,7000))
        self.assertIn('6 580',r['reply'])
        self.assertFalse(self.t.orders)
        r=self.seq("да")
        order=self.t.orders[0]
        self.assertEqual((r["order_id"],order["address"],order["time"]),(order['id'],'DEMO-2','27.12 19:00'))

    def test_relative_hours(self):
        for q,at in (("через полтора часа","18:30"),("бір жарым сағаттан кейін","18:30"),
                     ("через два часа","19:00"),("к 7 вечера","19:00"),('к 19','19:00'),('сағат 20-ға','20:00')):
            r=self.seq(ASIAN,'1','нет','самовывоз',q,sid=q)
            self.assertEqual(r['stage'],'payment',q)
            self.assertIn(at,r['reply'])

    def test_new_guests_are_not_implicit_confirmation(self):
        old=self.seq(ASIAN,'1','нет','самовывоз','к 19','картой')
        r=self.seq('еще три гостя','да?')
        self.assertEqual((r['stage'],r['cart']),('confirm',old['cart']))
        self.assertFalse(self.t.orders)
        r=self.seq("да")
        self.assertEqual((r['stage'],r['people'],r['budget']),('proposal',5,7000))
        self.assertFalse(self.t.orders or r['cart'])

    def test_no_stale_delivery(self):
        a=self.seq(TWO,'да','нет','доставка город','DEMO-1','20:00','наличными')
        self.assertEqual((a['stage'],a['delivery_from']),('confirm',600))
        b=self.seq("теперь в Келешек")
        self.assertEqual((b['stage'],b['delivery_from']),('address',1200))
        self.assertFalse(self.t.orders)
        c=self.seq("демо-2")
        self.assertIn("15 950",c["reply"])
        d=self.seq("поменяй на самовывоз")
        self.assertEqual((d['stage'],d['delivery_from']),("confirm",0))
        self.assertIn("14 750",d["reply"])
        self.assertNotIn('DEMO',d["reply"])
        e=self.seq("теперь доставка в Келешек Демо-2 к 20:00","картой")
        self.assertIn("15 950",e["reply"])
        self.assertFalse(self.t.orders)
        self.seq('Подтверждаю')
        order=self.t.orders[0]
        self.assertEqual((order['method'],order['zone'],order['address'],order['delivery_from'],order['payment']),
                         ('delivery','outside','DEMO-2',1200,'карта'))

    def test_change_to_delivery_over_budget(self):
        a=self.seq("3 плова из AFSONA и 2 чизкейка из NAN до 15500",'1','нет','самовывоз к 19:00 картой')
        self.assertEqual(a["stage"],'confirm')
        b=self.seq("теперь доставка в Келешек DEMO-1")
        self.assertEqual((b["minimum_budget"],b['delivery_from']),(15950,1200))
        self.assertFalse(self.t.orders)
        self.assertNotEqual(self.seq('да')['stage'],'done')
        r=self.seq('16000')
        self.assertIn("15 950",r['reply'])
        self.assertFalse(self.t.orders)

    def test_correct_address_only(self):
        self.seq(ASIAN,'1','нет','доставка по городу DEMO-1 к 19:00 картой')
        r=self.seq('новый адрес Демо 2')
        self.assertEqual(r['stage'],'confirm')
        self.assertNotIn('DEMO-1',r['reply'])
        self.assertIn('DEMO-2',r['reply'])
        self.assertFalse(self.t.orders)

    def test_balance_with_delivery(self):
        self.seq(ASIAN,'1','нет','доставка','город')
        r=self.seq("Сколько осталось?")
        self.assertIn("420",r['reply'])
        self.assertFalse(self.t.orders)

    def test_night_does_not_accept(self):
        self.t.now=self.t.now.replace(hour=2)
        r=self.seq(LIMIT,'увеличить','тридцать тысяч')
        self.assertEqual((r['budget'],r['people']),(30000,6))
        self.assertIn('29 940',r['reply'])
        self.assertIn('09:00',r['reply'])
        self.assertFalse(r['options'] or r['cart'])
        self.seq('да','подтверждаю')
        self.assertFalse(self.t.orders)

    def test_night_clarification(self):
        self.t.now=self.t.now.replace(hour=2)
        a=self.seq("что-нибудь до 5000")
        self.assertEqual(a['stage'],'people')
        b=self.seq('двое')
        self.assertEqual(b['people'],2)
        self.assertIn('Только расчёт',b['reply'])
        self.assertFalse(b['options'] or b['cart'])

    def test_db_read_only_in_same_conversation(self):
        with tempfile.TemporaryDirectory() as d:
            db=OrderStore(Path(d)/'orders.sqlite3')
            self.t.b.save_order=db.save
            self.t.b.read_status=db.status
            self.assertIn('нет отправленной',self.seq('где мой заказ?')['reply'])
            result=self.seq(ASIAN,'1','нет','самовывоз','к 19','картой','да')
            oid=result['order_id']
            self.assertIn('Статус заказа',result['quick_replies'])
            self.assertIn('в очереди оператора',self.seq('статус заказа')['reply'])
            db.update(oid,'accepted')
            self.assertIn('оператор принял',self.seq('Проверь статус заказа')['reply'])
            self.assertIn('оператор қабылдады',self.seq('Тапсырыс мәртебесі')['reply'])
            self.assertNotIn(oid,self.seq('Статус заказа',sid='other')['reply'])
            self.assertNotIn(oid,self.seq('Статус заказа '+oid,sid='other')['reply'])
            db.update(oid,'closed')
            self.assertIn('жабылды',self.seq('Тапсырысым қайда?')['reply'])
            self.assertEqual(len(db.list()),1)
            self.assertNotIn(oid,self.seq('новый заказ','статус заказа')['reply'])
