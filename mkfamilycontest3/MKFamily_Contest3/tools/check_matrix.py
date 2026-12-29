"""Additional deterministic coverage for service times, portions, caps and prices.

Run from the project directory with python tools/check_matrix.py.
"""
import os
import sys
from pathlib import Path
from itertools import product
from datetime import timedelta
from collections import Counter

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
os.environ.update(OPENAI_API_KEY="",DELIVERY_HOURS_MODE="common")
from test_engine import TestBot
from catalog import REST, norm
from engine import item_matches, safe_not_spicy
from recommendation import cuisine_match

foods={"бешбармак":"бешбармак", "плов":"плов", "донер":"донер", "азиатское":"азиат",
       "казахскую кухню":"казах", "роллы":"роллы", "детское меню":"детское", "десерт":"десерт"}


def run():
    if not __debug__:raise SystemExit("Run without -O")
    t=TestBot()
    t.setUp()
    stats=Counter()
    cases=product([11,17,21,23],foods.items(),[2,6,12],[500,7000,15000,40000])
    for j,(hour,(food,term),count,limit) in enumerate(cases):
        t.now=t.now.replace(hour=hour,minute=0)
        msg=f"Хотим {food}, нас {count} чел., бюджет {limit} ₸, без острого"
        key=str(j)
        r=t.ask(msg,key)
        stats['cases']+=1
        assert not r['cart'] and not r['subtotal'],(j,msg)
        if r['minimum_budget']:
            new=r['minimum_budget']
            b=t.ask('увеличить',key)
            assert b['awaiting_budget'] and b['budget']==limit and not b["cart"],(j,msg,b)
            r=t.ask('до '+str(new),key)
            stats['raised']+=1
            assert r['options'],(j,msg,r)
            limit=new
        assert not (r['cart'] or r['subtotal'] or t.orders),(j,msg)
        if not r['options']:
            # Late at night no open venue has a qualifying mild doner.
            assert hour==23 and term=="донер" and "открытых" in r["reply"],(j,msg,r['reply'])
            stats['unavailable']+=1
            continue
        assert (r['people'],r['budget'])==(count,limit) and len(r['options'])<=2,(j,msg,r)
        for o in r['options']:
            stats['offers']+=1
            items=o['items']
            assert REST[o['restaurant']].available(t.now,t.now+timedelta(hours=1)),(j,msg)
            assert sum(int(x['qty']) for x in items)>=count,(j,msg)
            assert sum(t.b.byid[x['id']].price*x['qty'] for x in items)==o['subtotal']<=limit,(j,msg)
            for x in items:
                item=t.b.byid[x['id']]
                assert item.name==x['name'] and item.price==x['price'] and item.restaurant==o['restaurant'],(j,msg,item)
                assert safe_not_spicy(item),(j,msg,item.name)
                if term=="детское":
                    assert "детское" in norm(item.category),(j,msg,item)
                elif term in ("азиат","казах"):
                    assert cuisine_match(item,term),(j,msg,item)
                else:
                    assert item_matches(item,[term]),(j,msg,item.name)
    print(dict(stats), "orders",len(t.orders),"OK")


if __name__=="__main__":run()
