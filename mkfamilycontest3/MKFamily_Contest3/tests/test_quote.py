import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_engine as base

class TestQuote(unittest.TestCase):
    def setUp(self):
        self.t=base.TestBot()
        self.t.setUp()
        self.ask=self.t.ask

    def test_photo(self):
        r=self.ask("японская поцелуй гейши 1еу , ең арзаны қай магазинде")
        self.assertTrue(r["quote"])
        self.assertEqual(r["language"],"kk")
        self.assertEqual([o["subtotal"] for o in r["options"]],[3990,3990])
        self.assertIn("260гр",r["reply"])
        self.assertIn("300гр",r["reply"])
        self.assertNotIn("бюджет",r["reply"])
        self.assertFalse(r["cart"])
        self.assertFalse(self.ask("Иә")["cart"])
        self.assertEqual(self.ask("1")["cart"][0]["id"],"MK479")

    def test_refusal(self):
        self.ask("Поцелуй гейши")
        r=self.ask("жоқ")
        self.assertFalse(r["cart"])
        self.assertEqual(r["stage"],"intake")

    def test_one(self):
        for i,q in enumerate(["1 донер","Маған бір бургер керек","Сколько стоит пицца Маргарита?","Поцелуй гейши"]):
            r=self.ask(q,str(i))
            self.assertEqual(r["stage"],"proposal")
            self.assertFalse(r["cart"])
            self.assertIsNone(r["budget"])
            self.assertIsNone(r["people"])

    def test_exact_limit(self):
        r=self.ask("Поцелуй гейши до 3000 тг")
        self.assertFalse(r["options"])
        self.assertFalse(r["cart"])

    def test_brand(self):
        r=self.ask("Сколько стоит Поцелуй гейши в Afsona Family?")
        self.assertEqual(len(r["options"]),1)
        self.assertEqual(self.ask("да")["subtotal"],3990)
