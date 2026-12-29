"""Authoritative catalog. No generated menu items, prices or ingredients."""
from __future__ import annotations
from dataclasses import dataclass
import csv, json, re, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    s = s.translate(str.maketrans("әғқңөұүіһё", "агкноууихе"))
    return " ".join(re.findall(r"[a-zа-я0-9]+", s))

@dataclass(frozen=True)
class Restaurant:
    name: str
    cuisine: str
    cuisine_kk: str
    aliases: tuple[str, ...]
    locations: tuple[tuple[str, int, int], ...]  # address, opening and closing minutes

    @staticmethod
    def _serves(location, now: datetime, at: datetime):
        # A restaurant that closed at 01:00 may have opened the previous day.
        _, opening, closing = location
        base = now.replace(hour=0, minute=0, second=0, microsecond=0)
        for d in (-1, 0):
            start = base + timedelta(days=d, minutes=opening)
            end = base + timedelta(days=d, minutes=closing + (1440 if closing <= opening else 0))
            if start <= now < end and start <= at < end:
                return True
        return False

    def branch_status(self, location, now, ready):
        return self._serves(location, now, now), self._serves(location, now, ready)

    def available(self, now: datetime, at: datetime | None = None):
        """Check now AND target time within the same service interval."""
        return next((loc[0] for loc in self.locations if self._serves(loc, now, at or now)), None)


def _read_branches():
    # Use the same addresses and overnight intervals in checkout and in the directory.
    def minutes(value):
        h, m = map(int, value.split(":"))
        return h * 60 + m
    source = Path(__file__).parent / "data" / "menu.json"
    entries = json.loads(source.read_text(encoding="utf-8-sig"))["restaurants"]
    return {
        r["name"]: tuple((b["address"], minutes(b["opens"]), minutes(b["closes"]))
                         for b in r["branches"])
        for r in entries
    }


_BRANCHES = _read_branches()
RESTAURANTS = (
 Restaurant("Taksim Fast Food","турецкий фастфуд: донеры, дурумы, пиде","түрік фастфуды: донер, дурум, пиде",("taksim","таксим","донер","дурум","пиде","турецк","фастфуд"),_BRANCHES["Taksim Fast Food"]),
 Restaurant("Wok Point","паназиатская кухня: вок, рамен, роллы","паназиялық ас: вок, рамен, ролл",("wok point","wok","вок поинт","вок","рамен","роллы","азиат","азия","суши"),_BRANCHES["Wok Point"]),
 Restaurant("Friday","халал-фастфуд: курица, шницели, роллы","халал фастфуд: тауық, шницель, ролл",("friday","фрайдей","фрайди","шницель","курица","тауык"),_BRANCHES["Friday"]),
 Restaurant("NAN Cakes&Bakes","кафе-пекарня: завтраки, турецкая и европейская кухня","наубайхана: таңғы ас, түрік және еуропалық ас",("nan cakes","nan","нан","пекарн","завтрак","тангы ас","торт","выпечка"),_BRANCHES["NAN Cakes&Bakes"]),
 Restaurant("AFSONA","узбекская кухня: плов, лагман, манты, мангал","өзбек асханасы: палау, лағман, манты",("афсона","afsona","плов","палау","узбек","озбек","лагман","манты","мангал"),_BRANCHES["AFSONA"]),
 Restaurant("Afsona Family","семейный ресторан, детское меню","отбасылық мейрамхана, балалар мәзірі",("afsona family","афсона фэмили","афсона фемили","семейный","детское","бала","отбасы"),_BRANCHES["Afsona Family"]),
 Restaurant("Sarqyt","национальная казахская кухня","ұлттық қазақ асханасы",("sarqyt","сарқыт","саркыт","бешбармак","бесбармак","бесбармақ","казахск","казакша","казак ас","казак тагам"),_BRANCHES["Sarqyt"]),
 Restaurant("Traveler's Coffee","кофейня: кофе, завтраки, десерты","кофехана: кофе, таңғы ас, десерт",("traveler","travelers coffee","traveler s coffee","тревелер","кофе","кофейн","десерт"),_BRANCHES["Traveler's Coffee"]),
)
REST = {r.name:r for r in RESTAURANTS}

def resolve_rest(value):
    s=norm(value)
    if not s: return None
    exact={norm(r.name):r.name for r in RESTAURANTS}
    exact.update({"taksim":"Taksim Fast Food","taksim fastfood":"Taksim Fast Food","wok":"Wok Point","nan":"NAN Cakes&Bakes","nan cakes bakes":"NAN Cakes&Bakes","afsona":"AFSONA","афсона":"AFSONA","sarqyt":"Sarqyt","саркыт":"Sarqyt","friday":"Friday","travelers coffee":"Traveler's Coffee","traveler coffee":"Traveler's Coffee","traveler s coffee":"Traveler's Coffee"})
    if s in exact:return exact[s]
    for k,v in sorted(exact.items(),key=lambda x:-len(x[0])):
        if len(k)>3 and (s.startswith(k+" ") or s.endswith(" "+k)):return v
    return None

@dataclass(frozen=True)
class Item:
    id: str
    restaurant: str
    name: str
    price: int
    category: str = ""
    portion: str = ""
    composition: str = ""
    spicy: str = ""
    description: str = ""
    spicy_note: str = ""
    source_url: str = ""
    @property
    def accessory(self):
        return any(x in norm(self.category+" "+self.name) for x in ("напит","десерт","салат","чай","кофе","айран","кола","лимонад","суын","сусын","шай","coffee","drink","dessert","salad"))

def get(row, *names):
    fields = {norm(k).replace(" ",""):v for k,v in row.items()}
    for key in names:
        v = fields.get(norm(key).replace(" ",""))
        if v is not None and v != "":return v
    return ""

def value_str(v):
    if isinstance(v,list):return ", ".join(map(str,v))
    if isinstance(v,dict):return json.dumps(v,ensure_ascii=False)
    return "" if v is None else str(v).strip()

def price_int(value):
    if isinstance(value,bool):return None
    if isinstance(value,(int,float)):return int(value) if value>0 and int(value)==value else None
    s=str(value).replace(" ","").replace("\u00a0","").replace("₸","").replace("тг","").replace("тенге","").replace("KZT","").replace("kzt","").strip()
    if re.fullmatch(r"\d+(?:[.,]0+)?",s):return int(float(s.replace(",",".")))
    return None

def load_catalog(path: Path):
    """Use official IDs and fields; generic flat/nested fallback for alternate formats."""
    if path.suffix.lower()==".json":
        data=json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data,dict) and isinstance(data.get("menu"),list):
            items=[]
            for row in data["menu"]:
                r=resolve_rest(row.get("restaurant"))
                p=price_int(row.get("price_kzt"))
                if not r or not p or not row.get("name") or not row.get("id"):
                    raise ValueError(f"Некорректная строка базы: {row.get('id')}")
                items.append(Item(str(row["id"]),r,row["name"],p,row.get("category",""),value_str(row.get("portion")),value_str(row.get("composition")),value_str(row.get("spiciness")),value_str(row.get("description")),value_str(row.get("spiciness_note")),value_str(row.get("source_url"))))
            if len({x.id for x in items})!=len(items):raise ValueError("Повторяются ID меню")
            return items

    rows=[]
    def walk(obj, restaurant=None, category=""):
        if isinstance(obj,list):
            for node in obj:walk(node,restaurant,category)
        elif isinstance(obj,dict):
            rest_value=get(obj,"restaurant","restaurant_name","restaurantName","brand","ресторан","заведение","restaurant_id")
            r=resolve_rest(rest_value) or restaurant
            title=get(obj,"name","название","title")
            if any(isinstance(v,(list,dict)) for v in obj.values()):
                r=resolve_rest(title) or r
            cat=value_str(get(obj,"category","category_name","категория","раздел")) or category
            if title and not resolve_rest(title) and not cat and any(k in obj for k in ("items","products","dishes")):
                cat=value_str(title)
            name=get(obj,"item_name","dish_name","product_name","menu_item","dish","блюдо","позиция","name","название","title","наименование")
            price=price_int(get(obj,"price","price_kzt","price_tenge","цена","стоимость","цена тг","цена тенге","цена ₸"))
            if r and name and price:
                rows.append((r,value_str(name),price,cat,value_str(get(obj,"portion","weight","size","volume","порция","вес","выход","граммовка","portion_size")),value_str(get(obj,"composition","ingredients","description","состав","описание")),value_str(get(obj,"spicy","spiciness","острота","острое","is_spicy"))))
            for k,v in obj.items():
                if isinstance(v,(list,dict)):
                    walk(v,resolve_rest(k) or r,cat)
    if path.suffix.lower()==".csv":
        with path.open(encoding="utf-8-sig",newline="") as f:
            sample=f.read(4096); f.seek(0)
            try:dialect=csv.Sniffer().sniff(sample,delimiters=",;\t")
            except csv.Error:dialect=csv.excel
            walk(list(csv.DictReader(f,dialect=dialect)))
    else:
        walk(json.loads(path.read_text(encoding="utf-8-sig")))
    seen=set(); items=[]
    for r,name,price,cat,portion,comp,spicy in rows:
        key=(r,name,price,portion,cat)
        if key in seen: continue
        seen.add(key); items.append(Item(str(len(items)+1),r,name,price,cat,portion,comp,spicy))
    if not items:raise ValueError("Нет распознанных позиций: проверьте структуру и ключи исходного файла.")
    return items

def aktobe_now():
    return datetime.now(timezone(timedelta(hours=5)))

def delivery_cost(total,zone):
    threshold=15000 if zone=="outside" else 7000
    return (0,True,threshold) if total>=threshold else (600,False,threshold)

def money(n):
    return f"{int(n):,}".replace(","," ")+" ₸"
