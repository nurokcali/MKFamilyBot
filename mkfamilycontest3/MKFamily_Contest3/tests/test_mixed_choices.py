"""Regression tests for bilingual headcounts and option selection."""
import unittest
import test_engine as base

REQUEST = "екы адамга за 5000тг"


class MixedChoices(unittest.TestCase):
    def setUp(self):
        self.bot = base.TestBot()
        self.bot.setUp()

    def proposal(self, sid, message=REQUEST):
        result = self.bot.ask(message, sid)
        self.assertEqual((result["stage"], result["people"], result["budget"]),
                         ("proposal", 2, 5000))
        self.assertFalse(result["cart"])
        self.assertEqual(len(result["options"]), 2)
        for item in result["options"]:
            self.assertLessEqual(item["subtotal"], 5000)
            self.assertEqual(sum(x["qty"] for x in item["items"]), 2)
        return result["options"]

    def test_spellings(self):
        for who in ["екы адамга", "ЕКІ АДАМҒА", "еки адамга", "эки адамга", "на двоих"]:
            for limit in ["за 5000тг", "за 5 000 ₸", "5к", "5 мын", "бес мың"]:
                message = who + " " + limit
                with self.subTest(message=message):
                    self.proposal(message, message)

    def test_followup(self):
        self.assertEqual(self.bot.ask("до 5000 тг")["stage"], "people")
        self.proposal("test", "екы адамга")

    def test_cart(self):
        for number, choices in enumerate([
            ["первый вариант", "1", "1-й вариант", "бірінші нұсқаны аламын",
             "первый вариант доставка к 20:30", "вариант 1 на 20:30",
             "бірінші нұсқа жеткізу 20:30", "первый вариант, самовывоз в 21:00"],
            ["второй вариант", "2", "екінші нұсқа", "беру второй вариант",
             "второй вариант, доставка к 20:30", "2 к 20:30", "2 вариант самовывоз"]
        ]):
            for text in choices:
                with self.subTest(text=text):
                    expected = self.proposal(text)[number]
                    result = self.bot.ask(text, text)
                    self.assertEqual(result["cart"], expected["items"])
                    self.assertEqual(result["subtotal"], expected["subtotal"])
                    if "20:30" in text:
                        self.assertEqual(self.bot.b.session(text).pending["time"], "20:30")
                    if "доставка" in text or "жеткізу" in text:
                        self.assertEqual(result["stage"], "zone")
                    if "самовывоз" in text:
                        self.assertIn(result["stage"], ("time", "payment"))
                    self.assertFalse(self.bot.orders)

    def test_no_accidental_choice(self):
        for text in ["первый вариант?", "первый вариант с доставкой?", "1 или 2",
                     "первый или второй", "не первый вариант с доставкой", "3", "9"]:
            with self.subTest(text=text):
                options = self.proposal(text)
                result = self.bot.ask(text, text)
                self.assertEqual(result["options"], options)
                self.assertFalse(result["cart"])
                self.assertFalse(self.bot.b.session(text).pending)
