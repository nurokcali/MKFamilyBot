import unittest, os, sys, json, tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from catalog import load_catalog, REST, money, norm
from engine import Bot, budget_from, item_matches
from recommendation import meatless_candidate, in_category
import ai
BASE=Path(__file__).resolve().parents[1]

class Version2(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,27,18,50,tzinfo=timezone(timedelta(hours=5)))
        self.items=load_catalog(BASE/"data/menu.json");self.orders=[]
        self.bot=Bot(self.items,self.orders.append,clock=lambda:self.now)
    def ask(self,text,sid="s"):return self.bot.respond(sid,text)
    def check_options(self,r,budget,people=None):
        self.assertEqual(r["stage"],"proposal");self.assertTrue(r["options"])
        for o in r["options"]:
            self.assertLessEqual(o["subtotal"],budget)
            self.assertEqual(o["remaining"],budget-o["subtotal"])
            self.assertEqual(o["subtotal"],sum(i["price"]*i["qty"] for i in o["items"]))
            if people:self.assertEqual(sum(i["qty"] for i in o["items"]),people)
            for i in o["items"]:
                item=self.bot.byid[i["id"]]
                self.assertEqual((item.price,item.name,item.restaurant),(i["price"],i["name"],o["restaurant"]))
            self.assertTrue(REST[o["restaurant"]].available(self.now,self.now+timedelta(hours=1)))
    def test_bug002_immediate_dessert(self):
        r=self.ask("Хочу десерты")
        self.assertIn("Торт",r["reply"]);self.assertIn("₸",r["reply"])
        self.ask("2");r=self.ask("5000");self.check_options(r,5000,2)
        self.assertGreaterEqual(len(set(x["restaurant"] for x in r["options"])),2)
        for o in r["options"]:
            self.assertTrue(all(item_matches(self.bot.byid[i["id"]],["десерт"]) for i in o["items"]))
    def test_bug001_several_restaurants(self):
        r=self.ask("Хочу что-нибудь до 9000 тенге на 2 человека");self.check_options(r,9000,2)
        self.assertEqual(len(set(x["restaurant"] for x in r["options"])),2)
        prev=set(o["restaurant"] for o in r["options"])
        r=self.ask("другие варианты");self.check_options(r,9000,2)
        self.assertFalse(prev.intersection(o["restaurant"] for o in r["options"]))
    def test_bug003_select_second(self):
        r=self.ask("Нас 2, бюджет 9000 тенге, хочу обед");self.check_options(r,9000,2)
        other=r["options"][1];r=self.ask("2")
        self.assertEqual(r["restaurant"],other["restaurant"])
        self.assertEqual(r["subtotal"],other["subtotal"])
    def test_named_restaurant(self):
        r=self.ask("Хочу десерты в NAN, нас 2, бюджет 10000 ₸");self.check_options(r,10000,2)
        self.assertTrue(all(o["restaurant"]=="NAN Cakes&Bakes" for o in r["options"]))
    def test_excluded_restaurant(self):
        r=self.ask("Хочу что-нибудь кроме Taksim, нас 2, бюджет 12000 тенге");self.check_options(r,12000,2)
        self.assertFalse(any(o["restaurant"]=="Taksim Fast Food" for o in r["options"]))
    def test_sweet_synonyms(self):
        for j,text in enumerate(("Хочу чего-нибудь сладкого на 2 человека до 6000 ₸","маган татти керек 2 адамга 6000 тг","Хочу что-нибудь сладкое к чаю на 2 человека, бюджет 7000")):
            r=self.ask(text,str(j));self.check_options(r,6000 if j<2 else 7000,2)
            for o in r["options"]:self.assertTrue(all(in_category(self.bot.byid[i["id"]],"десерт") for i in o["items"]))
    def test_tea_bundle(self):
        r=self.ask("Хочу чай и десерт на двоих до 10000 ₸");self.check_options(r,10000,4)
        self.assertTrue(all(len(o["items"])==2 for o in r["options"]))
    def test_budget_multiple_numbers(self):
        self.assertEqual(budget_from("Хочу салат на 1 человека, бюджет 4000"),4000)
        r=self.ask("Хочу салат на 1 человека, бюджет 4000");self.check_options(r,4000,1)
    def test_group_mixed(self):
        for j,q in enumerate(("Нас 6, бюджет 30000, двое не едят мясо","Біз 5 адамбыз. Бюджетіміз 25 000 теңге. Екі адам ет жемейді. Бізге тамақ таңдап берші.")):
            r=self.ask(q,str(j));self.check_options(r,30000 if j==0 else 25000,6 if j==0 else 5)
            for o in r["options"]:
                self.assertGreaterEqual(sum(i["qty"] for i in o["items"] if meatless_candidate(self.bot.byid[i["id"]])),2)
            self.assertTrue("оператор" in r["reply"].lower())
    def test_all_vegetarian(self):
        self.ask("Хочу без мяса");self.ask("3");r=self.ask("30000");self.check_options(r,30000,3)
        for o in r["options"]:
            self.assertTrue(all(meatless_candidate(self.bot.byid[i["id"]]) for i in o["items"]))
    def test_food_safety(self):
        for j,q in enumerate(("У меня аллергия на арахис","Не переношу яйца","Без молочных продуктов")):
            r=self.ask(q,str(j));self.assertEqual(r["stage"],"done");self.assertEqual(self.orders[-1]["kind"],"dietary")
    def test_ai_parser_mock(self):
        with patch("engine.extract",return_value={"restaurant":None,"cuisine":None,"terms":["десерт"],"mood":"sweet","restriction":None,"budget":None,"people":None,"meatless_guests":None}) as mocked:
            r=self.ask("Хочу что-нибудь необычное для двоих до 7000 тенге")
            self.check_options(r,7000,2);self.assertTrue(r["model_used"]);mocked.assert_called_once()
    def test_no_model_for_private_input(self):
        with patch("engine.extract") as mocked:
            r=self.ask("мой телефон +7 700 100 00 00")
            mocked.assert_not_called()
        self.assertFalse(ai.safe_intent_text("адрес улица Тестовая"))
    def test_ai_result_validated(self):
        result={"budget":9999999999,"people":-1,"restaurant":"fake","cuisine":"fake","terms":["десерт","фантазия"],"mood":"magic","restriction":None,"meatless_guests":1,"language":"ru"}
        response={"choices":[{"finish_reason":"stop","message":{"content":json.dumps(result)}}]}
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test"}),patch("ai.request",return_value=response):
            data=ai.extract("Хочу что-нибудь сладкое")
        self.assertEqual(data["terms"],["десерт"]);self.assertIsNone(data["budget"]);self.assertIsNone(data["restaurant"])
    def test_voice_mock(self):
        with patch("ai.request",return_value={"text":"Хочу десерт"}) as p:
            self.assertEqual(ai.transcribe(b"fakeaudio","audio/webm;codecs=opus"),"Хочу десерт")
            self.assertIn(b"fakeaudio",p.call_args.args[1])
        with self.assertRaises(ValueError):ai.transcribe(b"fake","image/png")
if __name__=="__main__":unittest.main()
