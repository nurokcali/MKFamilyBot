"""Real multi-turn regressions. Fixed local clock, no live APIs, only DEMO addresses."""
import unittest
import test_engine
from engine import rest_from, norm

class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.t=test_engine.TestBot()
        self.t.setUp()
        self.b=self.t.b
        self.a=self.t.ask
        self.s=self.b.session("test")

    def talk(self,*lines):
        for line in lines:out=self.a(line)
        return out

    def sarqyt(self,cap=10000):
        state=self.talk("Қазақша","Сарқыттан тамақ керек","2","10к","2")
        self.assertEqual(state["subtotal"],9480)
        self.assertEqual(state["stage"],"method")
        self.s.budget=cap

    def test_screenshot(self):
        self.sarqyt()
        for msg in ("су бар м","су бар ма?", "Су барма","субарма", "Вода есть?", "су қанша", "Су"):
            r=self.a(msg)
            self.assertEqual(r["language"],"kk")
            self.assertEqual(r["stage"],"method")
            self.assertEqual(r["subtotal"],9480)
            self.assertEqual(r["budget"],10000)
            for word in ("Туран","500 мл","1 290","10 770","770 ₸","газдалған"):
                self.assertIn(word,r["reply"])
            self.assertNotIn("жеткізу",r["reply"].lower())
        self.assertEqual(self.a("иә")["subtotal"],9480)
        self.assertFalse(self.t.orders)

    def test_raise_explicit(self):
        self.sarqyt()
        r=self.a("су бар м")
        q=self.a(r["quick_replies"][-1])
        self.assertEqual(q["budget"],10770)
        self.assertEqual(q["subtotal"],9480)
        z=self.a("иә")
        self.assertEqual(z["subtotal"],10770)
        self.assertEqual(self.s.cart["MK620"],1)

    def test_decline(self):
        self.sarqyt(12000)
        r=self.talk("су бар ма","қоспа")
        self.assertEqual(r["subtotal"],9480)
        self.assertIsNone(self.s.extra)
        self.assertEqual(self.a("алып кету")["stage"],"time")

    def test_qty_and_removal(self):
        self.sarqyt(15000)
        r=self.talk("су бар ма","екеуін қосшы")
        self.assertEqual(r["subtotal"],12060)
        self.assertEqual(self.s.cart["MK620"],2)
        self.assertEqual(self.a("убери одну воду")["subtotal"],10770)
        self.assertEqual(self.a("суды алып таста")["subtotal"],9480)

    def test_cannot_add_unlisted_gas(self):
        self.sarqyt(15000)
        self.a("су бар м")
        q=self.a("газсыз су бар ма")
        self.assertIn("таппадым",q["reply"])
        self.assertEqual(self.a("иә")["subtotal"],9480)
        self.assertFalse(self.t.orders)

    def test_other_drinks(self):
        self.sarqyt(15000)
        self.a("су бар м")
        self.assertIn("Боржоми",self.a("басқа су бар ма?")["reply"])
        r=self.a("кола бар ма")
        self.assertIn("Кока-Кола",r["reply"])
        self.assertEqual(r["subtotal"],9480)
        self.assertEqual(self.a("қос")["subtotal"],10470)

    def test_without_water(self):
        self.talk("Хочу ролл Филадельфия жареная","1")
        r=self.a("есть вода?")
        self.assertIn("Friday",r["reply"])
        self.assertNotIn("Бонаква",r["reply"])
        self.assertEqual(r["subtotal"],3690)
        self.assertTrue(self.a("самовывоз")["stage"]=="time")

    def test_during_upsell(self):
        x=self.talk("Сарқыттан 2 адамға 10к","1")
        self.assertEqual(x["stage"],"upsell")
        r=self.talk("су бар ма","иә")
        self.assertEqual(r["stage"],"method")
        self.assertIn("MK620",self.s.cart)
        self.assertNotIn("MK622",self.s.cart)
        self.assertEqual(r["subtotal"],9470)

    def test_each_checkout_step(self):
        self.sarqyt(18000)
        for text,stage in [('жеткізу','zone'),('қала ішінде','address'),('DEMO-1','time'),('тез','payment'),('картамен','confirm')]:
            self.assertEqual(self.a(text)['stage'],stage)
            r=self.a("су бар м")
            self.assertIn("Туран",r['reply'])
            self.assertEqual(r['stage'],stage)
            self.assertEqual(r['subtotal'],9480)
        self.assertEqual(self.a("ия")['stage'],'confirm')
        self.assertFalse(self.t.orders)
        self.assertEqual(self.s.address,'DEMO-1')
        r=self.a("растаймын")
        self.assertEqual(r['stage'],'done')
        self.assertEqual(self.t.orders[-1]["subtotal"],10770)

    def test_fee_waived_after_drink(self):
        self.s.restaurant='Sarqyt';self.s.cart={"MK592":1,"MK620":1}
        self.s.stage="method";self.s.budget=7200
        self.assertEqual(self.talk("доставка","город")["delivery_from"],600)
        q=self.a("есть вода?")
        self.assertIn("7 170",q["reply"])
        self.assertEqual(q['subtotal'],5880)
        r=self.a("да")
        self.assertEqual(r["delivery_from"],0)
        self.assertEqual(r["stage"],"address")
        self.assertEqual(r["subtotal"],7170)

    def test_fee_blocks_addition(self):
        self.sarqyt(11000)
        self.talk("доставка","за город")
        r=self.a('су қос')
        self.assertEqual(r['subtotal'],9480)
        self.assertIn('11 370',r['reply'])
        self.assertEqual(self.a("да")['subtotal'],9480)

    def test_multi_delivery(self):
        r=self.talk("Плов из AFSONA и десерт из NAN","1","доставка","город")
        q=self.a("вода есть?")
        self.assertIn("Бонаква",q["reply"])
        self.assertEqual(self.a("добавь")["subtotal"],r["subtotal"]+690)
        self.assertEqual(len(self.b.groups(self.s)),2)
        self.assertEqual(self.s.stage,"address")

    def test_no_operator_from_preview(self):
        self.talk('3500','ужинға')
        first=self.s.preview_ids.copy()
        self.assertTrue(first)
        for phrase in ('баска вариант бар ма','басқа нұсқа бар ма','тағы не бар', 'другой выбор'):
            r=self.a(phrase)
            self.assertFalse(self.t.orders)
            self.assertNotIn('оператор',r['reply'].lower())
            self.assertEqual(r["budget"],3500)
            self.assertFalse(self.s.preview_ids.intersection(first))
            first.update(self.s.preview_ids)
            self.assertNotIn('Каша',r['reply'])
        self.assertEqual(self.a('2')['people'],2)

    def test_alternatives_keep_cart(self):
        self.sarqyt()
        old=self.s.cart.copy()
        r=self.a('басқа вариант бар ма')
        self.assertTrue(r['options'])
        self.assertEqual(self.s.cart,old)
        for o in r['options']:
            self.assertFalse(set(old).intersection(x['id'] for x in o['items']))
            self.assertLessEqual(o['subtotal'],10000)
        self.assertEqual(self.a('артқа')['stage'],'method')
        self.assertEqual(self.s.cart,old)
        self.assertFalse(self.t.orders)

    def test_replacement_while_paying(self):
        self.sarqyt()
        r=self.talk("алып кету","тез","другой вариант есть?")
        self.assertTrue(r["options"])
        opt=r["options"][0]
        x=self.a("біріншісін аламын")
        self.assertEqual(x["stage"],"payment")
        self.assertEqual(x["subtotal"],opt["subtotal"])
        self.assertEqual(self.s.method,"pickup")
        self.assertTrue(self.s.requested_at)

    def test_no_fake_alternatives(self):
        original=self.a('Тек сарқыт, 2 адамға 10к')
        for iteration in range(14):
            r=self.a('басқа вариант бар ма')
            self.assertNotIn('оператор',r['reply'].lower())
            if 'таппадым' in r['reply']:
                self.assertEqual(original['options'],r['options'])
                break
            original=r
        else:self.fail('Did not exhaust options')
        self.assertTrue(self.a('1')['cart'])
        self.assertFalse(self.t.orders)

    def test_drink_into_dinner(self):
        self.a("Подбери ужин на двоих")
        r=self.a("3500 да нужны")
        self.assertIn("4 160",r["reply"])
        self.assertNotIn("Каша",r['reply'])
        q=self.a("другой вариант есть?")
        self.assertIn('перекус',q['reply'])
        self.assertLessEqual(q['options'][0]['subtotal'],3500)
        self.assertEqual(sum(x["qty"] for x in q['options'][0]["items"]),4)

    def test_with_drinks_means_select(self):
        r=self.a("екі адамға кешкі ас сусынмен 10к")
        self.assertEqual(self.a("с напитками")["subtotal"],r["options"][1]["subtotal"])

    def test_aliases(self):
        for brand,words in {
            "Traveler's Coffee":["трэвэлерс кофи","травалер кофе","тревелерс кофе"],
            "Taksim Fast Food":["таксим","таксым"],
            "Wok Point":["вок пойнт","уок пойнт","ук поинт"],
            "Afsona Family":["афсона фэмили","афсана фемили"],
            "AFSONA":["афсана","авсона"],"NAN Cakes&Bakes":["нан кейкс"],
            "Friday":["фрайдей","фрайдэй"], "Sarqyt":["сарқыт","саркыттан"]}.items():
            for word in words:self.assertEqual(rest_from(norm(word)),brand,word)

    def test_new_order_resets(self):
        self.sarqyt()
        r=self.talk("су бар м","жаңа тапсырыс")
        self.assertIsNone(self.b.session('test').extra)
        self.assertEqual(r['stage'],'intake')
        self.assertEqual(r['language'],'kk')
        self.assertFalse(r['cart'])

    def test_no_handoff_by_accident(self):
        self.sarqyt()
        for msg in ['оператордың қандай қатысы бар?', 'почему оператор?', 'неге?', 'неге?']:
            result=self.a(msg)
            self.assertFalse(self.t.orders)
            self.assertEqual(result["subtotal"],9480)
        self.assertEqual(self.a("оператор")['stage'],'done')
        self.assertEqual(self.t.orders[-1]["kind"],"consultation")

    def test_allergy_beats_drink(self):
        self.sarqyt()
        self.a('су бар ма')
        self.a('аллергия на орехи, можно воду?')
        self.assertEqual(self.t.orders[-1]['kind'],'dietary')
        self.assertEqual(self.b.total(self.s),9480)

    def test_method_with_drink(self):
        self.sarqyt(13000)
        r=self.a("су қосшы, өзім алып кетем")
        self.assertEqual(r["subtotal"],10770)
        self.assertEqual(self.s.method,"pickup")
        self.assertEqual(r["stage"],"time")

    def test_all_details_and_bottles(self):
        self.sarqyt(15000)
        self.a('су бар м')
        r=self.a('2 қосшы, жеткізу қала ішінде, DEMO-1, 20:30, картамен')
        self.assertEqual(r['subtotal'],12060)
        self.assertEqual(r['stage'],'confirm')
        self.assertEqual(self.s.address,'DEMO-1')
        self.assertEqual(self.s.zone,'city')
        self.assertFalse(self.t.orders)

    def test_food_question(self):
        self.sarqyt()
        q=self.a('шашлык бар ма?')
        self.assertIn('Шашлык',q['reply'])
        self.assertEqual(q['subtotal'],9480)
        self.assertEqual(q['stage'],'method')

    def test_water_at_proposal(self):
        r=self.a('екі адамға 10к кешкі ас сумен')
        self.assertEqual(r["budget"],10000)
        q=self.a('сумен')
        self.assertEqual(q["subtotal"],r["options"][1]["subtotal"])
        self.assertTrue(any("вода" in x["name"].lower() or "бонаква" in x["name"].lower() for x in q['cart']))
