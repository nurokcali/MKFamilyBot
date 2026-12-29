"""Regression dialogues for a budget negotiation. The guest controls the limit."""
import unittest
import test_engine as base

LOW = "Нас 6 человек, хотим бешбармак до 15 000 ₸"
KZ = "Сәлеметсіз бе, 6 адамға 15 000 теңгеге бесбармақ"


class BudgetTurns(unittest.TestCase):
    def setUp(self):
        self.t=base.TestBot()
        self.t.setUp()
        self.ask=self.t.ask

    def check_set(self, r, limit=30000, people=6):
        self.assertEqual((r["stage"],r["budget"],r["people"]),("proposal",limit,people))
        self.assertFalse(r["cart"] or r["awaiting_budget"])
        self.assertTrue(1<=len(r["options"])<=2)
        for option in r["options"]:
            self.assertEqual(sum(x["qty"] for x in option["items"]),people)
            self.assertTrue(all("бешбармак" in x["name"].lower() for x in option["items"]))
            self.assertLessEqual(option["subtotal"],limit)
            self.assertEqual(option["subtotal"],sum(self.t.b.byid[i["id"]].price*i["qty"] for i in option["items"]))

    def test_screenshot_and_repeated_command(self):
        first=self.ask(LOW)
        self.assertEqual(first["minimum_budget"],29940)
        self.assertIn("14 940",first["reply"])
        a=self.ask("увеличить")
        self.assertIn("До какой суммы",a["reply"])
        self.assertTrue(a["awaiting_budget"])
        b=self.ask("увеличить бюджет")
        self.assertEqual(len({x["reply"] for x in [first,a,b]}),3)
        self.assertFalse(b["cart"])
        self.assertEqual(b["budget"],15000)
        self.assertIn("Бюджет 30 000 ₸",b["quick_replies"])
        self.check_set(self.ask("30000"))
        self.assertEqual(self.ask("1")["subtotal"],29940)

    def test_ask_before_change(self):
        for phrase in ("увеличить","увеличь","да","давай увеличим","увеличим бюджет?","да, увеличим бюджет","Увеличить бюджет!", "можно увеличить бюджет", "подними лимит","давайте повысим","увелечить","ага","увеличьте пожалуйста"):
            with self.subTest(phrase=phrase):
                self.ask(LOW,phrase)
                r=self.ask(phrase,phrase)
                self.assertTrue(r["awaiting_budget"],r["reply"])
                self.assertEqual((r["budget"],r["people"],r["cart"]),(15000,6,[]))

    def test_limits_and_deltas(self):
        for text in ("до 30 тысяч","до 30к","30 000", "30.000 ₸", "30,0к","бюджет 30000","30k", "+15000", "плюс 15 тысяч","на 15 тысяч", "на 15 000 больше","5000 на каждого","по 5к на человека","увеличь на 15к","подними бюджет до 30000","повысить бюджет на 15 тысяч"):
            with self.subTest(text=text):
                self.ask(LOW,text)
                self.ask("увеличить",text)
                self.check_set(self.ask(text,text))

    def test_kazakh(self):
        for cmd,value in (("көбейтейік","30 мың"), ("арттыру","30 мын"), ("бюджетті арттыру","30 мыңға дейін"), ("иә","бюджетті 15 мыңға көтерейік"),("бюджетти котер","тағы 15 мың қос")):
            with self.subTest(cmd=cmd):
                self.ask(KZ,cmd)
                r=self.ask(cmd,cmd)
                self.assertTrue(r["awaiting_budget"])
                self.assertEqual(r["language"],"kk")
                self.check_set(self.ask(value,cmd))

    def test_minimum_button(self):
        r=self.ask(LOW)
        self.check_set(self.ask(r["quick_replies"][1]),29940)

    def test_less_than_needed(self):
        self.ask(LOW)
        r=self.ask("увеличь на 5к")
        self.assertEqual((r["budget"],r["minimum_budget"]),(20000,29940))
        self.assertFalse(r["options"] or r["cart"])
        self.assertIn("9 940",self.ask("Сколько не хватает?")["reply"])
        self.check_set(self.ask("до минимума"),29940)

    def test_decrease_recalculates(self):
        self.ask(LOW)
        self.ask("до 30к")
        self.assertTrue(self.ask("уменьшить")["awaiting_budget"])
        r=self.ask("на 5000")
        self.assertEqual((r["budget"],r["minimum_budget"]),(25000,29940))
        self.assertFalse(r["options"])

    def test_no_and_cancel_keep_original(self):
        for stop in ("отмена","назад","нет","не надо","нет, не надо","не увеличивай","оставь как есть","болдырмау"):
            with self.subTest(stop=stop):
                self.ask(LOW,stop)
                self.ask("увеличить",stop)
                r=self.ask(stop,stop)
                self.assertFalse(r["awaiting_budget"])
                self.assertEqual((r["budget"],r["people"],r["cart"]),(15000,6,[]))

    def test_unrecognised_and_invalid(self):
        first=self.ask(LOW)
        self.ask("да")
        for phrase in ("мм", "0", "10000001", "30", "30000 или 40000", "???", "–"):
            with self.subTest(phrase=phrase):
                r=self.ask(phrase)
                self.assertEqual((r["people"],r["budget"],r["subtotal"]),(6,15000,0))
                self.assertTrue(r["awaiting_budget"])
                self.assertNotEqual(r["reply"],first["reply"])
        self.check_set(self.ask("30к"))

    def test_replace_dish(self):
        self.ask(LOW)
        r=self.ask("изменить запрос")
        self.assertIsNone(r["minimum_budget"])
        a=self.ask("донеры")
        self.assertEqual((a["budget"],a["people"]),(15000,6))
        self.assertNotIn("бешбармак",a["reply"].lower())
        self.assertTrue(a["options"])

    def test_fewer_people(self):
        self.ask(LOW)
        self.ask("увеличить")
        self.check_set(self.ask("А если нас трое?"),15000,3)

    def test_venue_interruption(self):
        self.ask(LOW)
        self.ask("увеличить")
        self.assertIn("8 заведений",self.ask("какие у вас заведения?")["reply"])
        self.check_set(self.ask("до 30к"))

    def test_separate_sessions(self):
        self.ask(LOW,"a")
        self.ask("увеличить","a")
        r=self.ask("нас двое до 7000","b")
        self.assertEqual((r["people"],r["budget"]),(2,7000))
        self.check_set(self.ask("+15000","a"))

    def test_reset_mid_update(self):
        self.ask(LOW)
        self.ask("увеличить")
        r=self.ask("новйй заказ")
        self.assertFalse(r["budget"] or r["people"] or r["cart"] or r["minimum_budget"] or r["awaiting_budget"])

    def test_quote_recovered(self):
        self.ask("Поцелуй гейши до 1000")
        self.ask("увеличить")
        r=self.ask("4к")
        self.assertTrue(r["quote"])
        self.assertFalse(r["cart"])
        self.assertEqual(self.ask("1")["subtotal"],3990)

    def test_bundle(self):
        self.ask("десерт и чай на двоих до 1000")
        self.assertTrue(self.ask("увеличим")["awaiting_budget"])
        r=self.ask("7000")
        self.assertTrue(r["options"])
        for o in r["options"]:
            self.assertLessEqual(o["subtotal"],7000)
            self.assertGreaterEqual(len(o["items"]),2)

    def test_infeasible_guest_budget(self):
        r=self.ask("Накорми троих на 500 ₸")
        self.assertFalse(r["options"])
        self.assertGreater(r["minimum_budget"],500)
        self.assertTrue(self.ask("да")["awaiting_budget"])
        self.assertEqual(self.ask("на 5000")["budget"],5500)

    def test_cart_not_overwritten(self):
        self.ask(LOW)
        self.ask("до 30к")
        a=self.ask("1")
        self.ask("уменьшить бюджет")
        b=self.ask("до 20к")
        self.assertEqual((b["cart"],b["budget"]),(a["cart"],30000))
        self.assertFalse(self.t.orders)
