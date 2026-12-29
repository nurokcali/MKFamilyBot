import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_engine as base

class LocalDialogue(unittest.TestCase):
    def setUp(self):
        self.case=base.TestBot()
        self.case.setUp()
        self.ask=self.case.ask

    def test_mixed(self):
        r=self.ask("Салембердик, біз 10 адамбыз 1000 теңгеге полноценный обед шыға ма екен?")
        self.assertIn("әр адамға",r["reply"])
        self.assertIn("Ащысыз",self.ask("Без острого берші иа")["reply"])
        r=self.ask("әр адамға")
        self.assertEqual(r["budget"],10000)
        self.assertNotIn("каша",r["reply"].lower())
        self.assertEqual(self.case.b.session("test").restriction,"nonspicy")

    def test_total(self):
        self.ask("Нас 10, обед 1000 тенге")
        r=self.ask("на всех")
        self.assertEqual(r["budget"],1000)
        self.assertFalse(r["cart"])

    def test_office(self):
        r=self.ask("Нас 12, офисный обед, бюджет 40 000 ₸")
        self.assertTrue(1<=len(r["options"])<=2)
        self.assertNotRegex(r["reply"].lower(),"каша|детск|онигири")
        for o in r["options"]: self.assertLessEqual(o["subtotal"],40000)

    def test_delivery(self):
        self.ask("Хочу азиатское на двоих до 7000 тг")
        before=self.ask("первый вариант")
        self.assertEqual(before["stage"],"upsell")
        r=self.ask("Без напитка, доставка в Келешек к 20:00, оплачу картой")
        self.assertEqual(r["cart"],before["cart"])
        self.assertEqual(r["stage"],"address")
        r=self.ask("DEMO-1")
        self.assertEqual(r["stage"],"confirm")
        self.assertIn("20:00",r["reply"])
        self.assertEqual(self.case.b.session("test").zone,"outside")
        self.assertFalse(self.case.orders)

    def test_early(self):
        self.ask("Нас 2, обед на 9000")
        self.ask("Ок, доставка к 19:00")
        self.ask("Келешек")
        self.assertIn("19:50",self.ask("DEMO-1")["reply"])

    def test_reset(self):
        self.ask("Нас 2, обед на 9000")
        self.ask("1")
        self.ask("Нет, доставка в 20:00")
        self.ask("сброс")
        self.assertFalse(self.case.b.session("test").pending)

    def test_drink_budget(self):
        r=self.ask("жок битш ,еки адамга сушнягымен бырге 3000 тенгеге сытный обед шыксыншы")
        self.assertIn("1 160",r["reply"])
        self.assertFalse(r["cart"])
        r=self.ask("сушняк жок па не")
        self.assertIn("590",r["reply"])
        self.assertFalse(r["cart"])
        r=self.ask("бюджет 4160")
        self.assertEqual(r["options"][1]["subtotal"],4160)
        self.assertEqual(r["options"][1]["restaurant"],"Traveler's Coffee")
        self.assertEqual(self.ask("2")["stage"],"method")

    def test_no_loop(self):
        self.ask("Екі адамға обед 3000 теңге")
        r=self.ask("не дейсин")
        self.assertNotIn("Лапша",r["reply"])
        self.assertTrue(r["options"])
        self.assertFalse(r["cart"])

    def test_no_drinks(self):
        self.ask("Екі адамға сусынмен обед 3000 теңге")
        r=self.ask("сусынсыз")
        self.assertEqual(len(r["cart"]),1)

    def test_amount_in_reply(self):
        for text in ["3500 сушнякпен бола ма","3 500 сусынмен бола ма?","сусынмен 3500 болама"]:
            self.ask("сброс")
            self.ask("Wok Point күріш керек")
            self.assertEqual(self.ask("1")["stage"],"budget")
            r=self.ask(text)
            self.assertEqual(r["budget"],3500)
            self.assertEqual(r["options"][1]["subtotal"],3380)
            self.assertIn("сусынмен",r["reply"])
            self.assertEqual(self.ask("2")["subtotal"],3380)

    def test_non_amounts(self):
        from dialogue import conversational_amount
        for text in ["19:30","3000-5000","3500 или 4000","DEMO-123"]:
            self.assertIsNone(conversational_amount(text))

    def test_budget_first(self):
        for text in ["3500ге тамақ", "бағасы 3500 болсын", "3 500", "3.5к", "3,5к", "цена 3500 с напитком"]:
            self.ask("сброс")
            self.assertEqual(self.ask(text)["budget"],3500,text)
            self.assertEqual(self.ask("1")["stage"],"proposal",text)

    def test_lock(self):
        self.ask("қазақша")
        for x in ["хочу на двоих 8000 тенге", "сколько стоит доставка", "сброс", "дайте обед на троих до 12000"]:
            self.assertEqual(self.ask(x)["language"],"kk")
        self.ask("русский")
        self.assertEqual(self.ask("Қанша қалды?")["language"],"ru")

    def test_auto_kz(self):
        self.ask("Сәлем")
        self.assertEqual(self.ask("Нас двое, хотим обед 8000")["language"],"kk")

    def test_no_reask(self):
        self.ask("Біз 2 адамбыз")
        for x in ["ащы болмасын", "доставка канша", "күріш керек"]:
            r=self.ask(x)
            self.assertNotIn("бюджет қанша",r["reply"])
            self.assertEqual(r["people"],2)
        self.assertEqual(self.ask("7000 болсын")["stage"],"proposal")

    def test_budget_optional(self):
        self.ask("Біз 2 адамбыз")
        self.assertEqual(self.ask("шектеусіз")["stage"],"proposal")

    def test_group_patterns(self):
        for q in ["на 2 5000 тг","мы вдвоём 5000","Біз екеуміз 5 мыңға обед","екі адамға 5к","5000 2 адам"]:
            self.ask("сброс")
            r=self.ask(q)
            self.assertEqual((r["people"],r["budget"]),(2,5000),q)

    def test_per_person_first(self):
        self.ask("адам басына 3000")
        self.assertEqual(self.ask("3")["budget"],9000)
        self.assertEqual(self.ask("без острого")["budget"],9000)

    def test_preloaded_checkout(self):
        self.ask("Қазақша")
        self.ask("Хочу на двоих 7 000, доставка в Келешек в 20:00 картой")
        self.assertEqual(self.ask("1")["stage"],"address")
        r=self.ask("DEMO-1")
        self.assertEqual(r["stage"],"confirm")
        self.assertIn("20:00",r["reply"])
        self.assertFalse(self.case.orders)
        self.assertEqual(self.ask("Иә")["stage"],"done")

    def test_help_during_checkout(self):
        self.ask("обед на двоих 9000")
        r=self.ask("1")
        a=self.ask("сколько стоит доставка?")
        self.assertEqual(r["stage"],a["stage"])
        self.assertIn("15 000",a["reply"])
        self.assertEqual(self.ask("Самовывоз 20:00 картой")["stage"],"confirm")
