"""Demo order queue. Only anonymized order data and fixed fictional addresses."""
import sqlite3, json, threading
from collections import Counter
from pathlib import Path
from contextlib import closing
class OrderStore:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, created TEXT, payload TEXT NOT NULL)")
    def save(self,payload):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO orders VALUES (?,?,?)",(payload["id"],payload["created"],json.dumps(payload,ensure_ascii=False)))
    def list(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            return [json.loads(x[0]) for x in db.execute("SELECT payload FROM orders ORDER BY created DESC LIMIT 200")]
    def status(self,order_id):
        """Return only a state flag, with the key held in the server-side dialog."""
        with closing(sqlite3.connect(self.path)) as db:
            row=db.execute("SELECT payload FROM orders WHERE id=?", (order_id,)).fetchone()
            return json.loads(row[0]).get("status") if row else None

    def update(self,id,status):
        if status not in ("new","accepted","closed"):return False
        with closing(sqlite3.connect(self.path)) as db, db:
            row=db.execute("SELECT payload FROM orders WHERE id=?",(id,)).fetchone()
            if not row:return False
            payload=json.loads(row[0]);payload["status"]=status
            db.execute("UPDATE orders SET payload=? WHERE id=?",(json.dumps(payload,ensure_ascii=False),id))
            return True

    def analytics(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            all_orders=[json.loads(row[0]) for row in db.execute("SELECT payload FROM orders")]
        placed=[x for x in all_orders if x.get("kind")=="order"]
        total=sum(x.get("subtotal",0) for x in placed)
        top=Counter();restaurants=Counter();status=Counter()
        dates=Counter()
        for o in placed:
            restaurants[o.get("restaurant") or "Не указан"]+=1
            status[o.get("status","new")]+=1
            dates[str(o.get("created",""))[:10]]+=1
            for i in o.get("items",[]):top[(i.get("restaurant",""),i["name"])]+=i.get("qty",0)
        return {"orders":len(placed),"consultations":len(all_orders)-len(placed),"subtotal_sum":total,"average_order":round(total/len(placed)) if placed else 0,
                "top_items":[{"restaurant":r,"name":n,"qty":q} for (r,n),q in top.most_common(8)],"by_restaurant":restaurants.most_common(),"status":dict(status),"by_date":sorted(dates.items())[-14:]}

    def remember(self,sid,oid):
        import hashlib
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS profiles (profile TEXT, oid TEXT UNIQUE)")
            db.execute("INSERT OR IGNORE INTO profiles VALUES (?,?)",(hashlib.sha256(sid.encode()).hexdigest(),oid))

    def lookup(self,sid):
        import hashlib
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS profiles (profile TEXT, oid TEXT UNIQUE)")
            rows=db.execute("SELECT payload FROM orders JOIN profiles ON orders.id=profiles.oid WHERE profile=? ORDER BY profiles.rowid DESC LIMIT 20",(hashlib.sha256(sid.encode()).hexdigest(),))
            return [{i["id"]:i["qty"] for i in json.loads(row[0])["items"]} for row in rows]
