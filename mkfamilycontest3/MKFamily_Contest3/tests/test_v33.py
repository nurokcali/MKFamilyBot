import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_engine as base
from dialogue import lunch
from recommendation import in_category

class TestBudgetAndChoice(unittest.TestCase):
    def setUp(self):
        self.case=base.TestBot()
        self.case.setUp()
        self.ask=self.case.ask

    def test_compact(self):
        for text in ["10к","10 к","10K","10К","10кге","10к-ға","10k тг","10к₸"]:
            self.assertEqual(base.budget_from(text),10000,text)
        for text in ["5 к","5к","5K","5кға","5к-ге"]:
            self.assertEqual(base.budget_from(text),5000,text)

    def test_people_near_number(self):
        for n,q in enumerate(["на 3 10к","нас 3 10 k","10к на троих","3 адамға 10к"]):
            r=self.ask(q,str(n))
            self.assertEqual((r["people"],r["budget"]),(3,10000),q)

    def test_screenshot(self):
        for idx,q in enumerate(["за 10 к мне нужен полноценный обед и идесерт на каждого на троих людей","За 10к обед и десерт на каждого на троих","3 адамға 10к түскі ас пен десерт"]):
            r=self.ask(q,str(idx))
            self.assertEqual(r["budget"],10000)
            self.assertTrue(r["options"],q)
            for option in r["options"]:
                self.assertLessEqual(option["subtotal"],10000)
                for pred in (lunch,lambda i:in_category(i,"десерт")):
                    self.assertEqual(sum(x["qty"] for x in option["items"] if pred(self.case.b.byid[x["id"]])),3)
            self.assertLessEqual(self.ask("1",str(idx))["subtotal"],10000)

    def test_per_person(self):
        for n,q in enumerate(["Нас трое, по 5к на каждого","На человека 5к, нас 3","3 адамға адам басына 5к"]):
            self.assertEqual(self.ask(q,str(n))["budget"],15000,q)

    def test_variety_with_constraints(self):
        brands={self.ask("Нас 2, бюджет 10к",str(i))["options"][0]["restaurant"] for i in range(6)}
        self.assertGreaterEqual(len(brands),3)
        for x in ["Taksim","Wok Point"]:
            r=self.ask(x+", нас 2, бюджет 10к",x)
            self.assertTrue(r["options"])
            self.assertTrue(all(o["restaurant"].startswith(x) for o in r["options"]))

    def test_too_low(self):
        r=self.ask("Нас трое, обед и десерт за 5к")
        self.assertFalse(r["options"])
        self.assertFalse(r["cart"])
        self.assertIn("общий бюджет",r["reply"])
