"""End-to-end quantity and delivery cross-checks against the unmodified case JSON."""
from itertools import product
from pathlib import Path
from collections import Counter
import json
import sys
import os

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"tests"))
os.environ.update(OPENAI_API_KEY="",DELIVERY_HOURS_MODE="common")
from test_engine import TestBot

def run():
    raw=json.loads((BASE/"data/menu.json").read_text(encoding="utf-8"))
    menu={x['id']:x for x in raw['menu']}
    t=TestBot()
    t.setUp()
    cases=[
        ("плова из AFSONA","чизкейка из NAN"),
        ("пиццы из Wok Point","донера из Taksim"),
        ("донера из Taksim","плова из AFSONA"),
        ("плова из AFSONA","пиццы из Wok Point"),
        ("чизкейка из NAN","пиццы из Wok Point"),
        ("донера из Taksim","чизкейка из NAN"),
    ]
    counts=Counter()
    for n,((a,b),x,y,area) in enumerate(product(cases,(1,2,3,5),(1,3,4),("по городу","Келешек")),1):
        def ask(q):
            return t.ask(q,f"batch{n}")
        q=f"{x} {a} и {y} {b}"
        r=ask(q)
        assert len(r['options'])==1 and not r['cart'],(n,q,r["reply"])
        proposal=r["options"][0]
        items=proposal["items"]
        assert [i["qty"] for i in items]==[x,y],(q,items)
        assert len({i['restaurant'] for i in items})==2,(q,items)
        amounts={}
        for i in items:
            record=menu[i["id"]]
            assert (record["restaurant"],record["name"],int(record["price_kzt"]))==(i["restaurant"],i["name"],i["price"])
            amounts[i["restaurant"]]=i["qty"]*int(record["price_kzt"])
        assert sum(amounts.values())==proposal["subtotal"]
        expected={k:0 if v>=(7000 if area=="по городу" else 15000) else 600 for k,v in amounts.items()}
        r=ask("да")
        if r["stage"]=="upsell":
            extra=t.b.byid[t.b.session(f"batch{n}").upsell_id]
            assert extra.restaurant in amounts
            ask("нет")
        assert ask("доставка")["stage"]=="zone"
        r=ask(area)
        assert r["delivery_by_restaurant"]==expected and r["delivery_from"]==sum(expected.values()),(n,r["reply"])
        assert ask("DEMO-2")["stage"]=="time"
        assert ask("как можно скорее")["stage"]=="payment"
        summary=ask("картой")
        assert summary["stage"]=="confirm" and len(t.orders)==n-1
        estimate=f"{sum(amounts.values())+sum(expected.values()):,}".replace(","," ")
        assert estimate in summary['reply'],(n,summary["reply"])
        r=ask("подтверждаю")
        assert r["stage"]=="done" and len(t.orders)==n
        o=t.orders[-1]
        assert o["items"]==items and o["delivery_by_restaurant"]==expected
        assert (o["subtotal"],o["delivery_from"])==(sum(amounts.values()),sum(expected.values()))
        counts[o["delivery_from"]]+=1
    print(f"{len(t.orders)} simulated orders, 6 restaurant pairs. Delivery minimums in KZT: {dict(counts)}. OK")
if __name__=="__main__":run()
