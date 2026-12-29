"""Catalog-only ranking and constrained basket optimization (v2)."""
from collections import Counter
import re
from catalog import norm

CATEGORY_TERMS={
 "десерт":("десерт","пахлава","сладости к чаю","сладкие завтраки"),
 "напиток":("напит","лимонад","авторский чай"),
 "салат":("салат",), "суп":("суп",), "завтрак":("завтраки","боул брекфест"),
 "роллы":("роллы","японская кухня"),"вок":("воккер",),
}
def in_category(item,term):
    c=norm(item.category)
    return any(norm(x) in c for x in CATEGORY_TERMS.get(term,()))
def meal_candidate(i):
    c=norm(i.category)
    return not i.accessory and not any(x in c for x in ("соус","гарнир","хлеб","выпечка","закуск","снеки","сладости","пахлава","блюда на компанию","сладкие завтраки"))
def meatless_candidate(i):
    """Tentative only; missing ingredients and cross-contact always require staff confirmation."""
    name=norm(i.name); descr=norm(i.description+" "+i.composition)
    if not descr:return False
    if re.search(r"мяс|говядин|свинин|куриц|курин|цыпл|индей|баран|конин|бекон|ветчин|колбас|рыб|лосос|семг|тунц|кревет|краб|кальмар|мидии|анчоус|пепперони|фарш|сосиск|шашлык|кебаб|донер|мясном|курином",name+" "+descr):return False
    # Explicit descriptions of recognizable vegetable/egg/cheese dishes, no speculative ingredient inference.
    return bool(re.search(r"маргарит|грибн|омлет|овощн|греческий салат|салат греческий|капрезе|сырники|хумус",name) and re.search(r"овощ|гриб|яйц|моцарел|томат|базилик|сыр|творог|перец|нут",descr))
def compact_lines(cart,byid):
    return "; ".join(f"{byid[i].name} ×{q}" for i,q in cart.items())
def build_basket(pool,people,budget,veg=0,mode="balanced",byid=None):
    """At least one dish per guest, exact integer arithmetic. Reserve the cheapest legal
    choice for every remaining guest before choosing a more varied/premium item."""
    if not pool or people<1 or veg<0 or veg>people:return None
    base=sorted(pool,key=lambda i:(i.price,i.id))
    special=[i for i in base if meatless_candidate(i)] if veg else base
    if veg and not special:return None
    groups=[special]*veg+[base]*(people-veg)
    minimum=sum(g[0].price for g in groups)
    if budget is not None and minimum>budget:return None
    cap=budget if budget is not None else minimum+people*700
    target=minimum if mode=="economy" else min(cap,max(minimum,int(cap*(.82 if mode=="balanced" else .99))))
    remaining=target;cart=Counter()
    for index,eligible in enumerate(groups):
        reserve=sum(g[0].price for g in groups[index+1:])
        available=remaining-reserve
        share=remaining//(len(groups)-index)
        choices=[i for i in eligible if i.price<=available]
        if not choices:return None
        fair=[i for i in choices if i.price<=share] or choices[:1]
        if mode=="economy":picked=fair[0]
        else:
            # Do not make a 20-person order impossible to read. Prefer up to four distinct dishes.
            distinct_limit=min(4,people)
            picked=max(fair,key=lambda i:(i.id in cart if len(cart)>=distinct_limit else i.id not in cart,i.price,-len(i.name),i.id))
        cart[picked.id]+=1;remaining-=picked.price
    return dict(cart)

def tea_bundle(pool,people,budget,minimum=False):
    sweets=sorted([i for i in pool if in_category(i,"десерт")],key=lambda x:(x.price,x.id))
    drinks=sorted([i for i in pool if in_category(i,"напиток") and any(x in norm(i.name) for x in ("чай","кофе","латте","капучино","эспрессо","американо"))],key=lambda x:(x.price,x.id))
    if not sweets or not drinks:return None
    pairs=[(a,b) for a in sweets for b in drinks if (budget is None or (a.price+b.price)*people<=budget)]
    if not pairs:return None
    cap=(budget//people if budget is not None else pairs[0][0].price+pairs[0][1].price+600)
    target=0 if minimum else cap*.83
    a,b=min(pairs,key=lambda pair:(abs(pair[0].price+pair[1].price-target),pair[0].id,pair[1].id))
    return {a.id:people,b.id:people}


def cuisine_match(i, cuisine):
    """A shared restaurant brand isn't evidence for the cuisine of every dish."""
    n = norm(i.name)
    if cuisine == "азиат":
        return (i.category in ("Воккер", "Японская кухня", "Азия")
                or i.restaurant == "Wok Point" and i.category in ("Роллы", "Чикен", "Супы")
                or bool(re.search(r'\b(?:рамен|том ям|вок|воккер|суши|сомян|фунчоза|токпокки)\b', n)))
    if cuisine == "казах":
        return i.category in ("Супы", "Горячие блюда", "Блюда из печи", "Блюда на мангале")
    return True


def asian_pair(menu, budget, safe):
    """Prefer complementary rice and noodle dishes, then portion size and variety."""
    items = [i for i in menu if i.category in ("Воккер","Супы") and safe(i)]
    def rank(pair):
        a,b = pair
        rice = sum("рис" in norm(i.name).split() for i in pair)
        weight = sum(int(m[1]) if (m:=re.match(r"(\d+)\s*г",i.portion)) else 0 for i in pair)
        return (rice!=1, a.category!=b.category, abs(a.price+b.price-budget*.85), -weight, a.id, b.id)
    choices = ((a,b) for j,a in enumerate(items) for b in items[j+1:] if a.price+b.price<=budget)
    pair = min(choices, key=rank, default=None)
    if pair:
        return {i.id:1 for i in sorted(pair,key=lambda i:-i.price)}
