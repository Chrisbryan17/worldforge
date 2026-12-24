"""A deliberately bounded business world with separate operational projections.

One world owns one SQLite database. All writes are transactional, idempotent
and tenant-bound. Trusted-only fault injection is not included in agent tools.
"""
from __future__ import annotations
import sqlite3,json,hashlib,threading,re
from datetime import date,timedelta
from pathlib import Path
from collections import defaultdict
def canon(o):return json.dumps(o,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(o):return hashlib.sha256(canon(o).encode()).hexdigest()
class Reject(ValueError):pass
def need(x,msg):
    if not x:raise Reject(msg)
def ident(s):return isinstance(s,str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",s) is not None
def number(v,lo=0,hi=10**8):return type(v) is int and lo<=v<=hi
SCHEMAS={
 "create_order":("order","customer","sku","qty","due","staff"),
 "reserve":("order",),"fulfill":("order",),"invoice":("order",),
 "pay":("order","amount"),"refund":("order","amount"),
 "cancel":("order",),"create_po":("po","sku","qty"),"receive_po":("po",),"settle_po":("po",),
 "advance_day":("day",),"dispatch":("message",),"reconcile":("order",),"reschedule":("order","day","staff")
}
TRUSTED={"fault_drop":("message",),"fault_projection":("order","status")}
DDL="""
CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
CREATE TABLE products(id TEXT PRIMARY KEY,label TEXT,kind TEXT,price INTEGER,cost INTEGER,opening INTEGER,onhand INTEGER,reserved INTEGER);
CREATE TABLE customers(id TEXT PRIMARY KEY,name TEXT);
CREATE TABLE staff(id TEXT PRIMARY KEY,name TEXT);
CREATE TABLE orders(id TEXT PRIMARY KEY,customer TEXT,sku TEXT,qty INTEGER,due INTEGER,staff TEXT,status TEXT,price INTEGER,cost INTEGER,paid INTEGER,refunded INTEGER);
CREATE TABLE pos(id TEXT PRIMARY KEY,sku TEXT,qty INTEGER,status TEXT,cost INTEGER);
CREATE TABLE ledger(ref TEXT,account TEXT,delta INTEGER,day INTEGER);
CREATE TABLE tasks(order_id TEXT PRIMARY KEY,day INTEGER,staff TEXT,status TEXT);
CREATE TABLE projection(order_id TEXT PRIMARY KEY,status TEXT,seq INTEGER);
CREATE TABLE outbox(id TEXT PRIMARY KEY,order_id TEXT,status TEXT,seq INTEGER,state TEXT);
CREATE TABLE events(seq INTEGER PRIMARY KEY,request TEXT UNIQUE,kind TEXT,args TEXT,day INTEGER,prev TEXT,hash TEXT);
"""
TABLES=("meta","products","customers","staff","orders","pos","ledger","tasks","projection","outbox","events")
def read_spec(name):
    data=json.loads((Path(__file__).resolve().parents[1]/"worlds"/"verticals.json").read_text())
    return data[name]
class World:
 def __init__(self,path=":memory:",tenant="demo",vertical="salon",seed=1,spec=None):
    self.db=sqlite3.connect(str(path),check_same_thread=False,isolation_level=None);self.db.row_factory=sqlite3.Row;self.lock=threading.RLock()
    if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone():
      spec=spec or read_spec(vertical);need(ident(tenant),"invalid tenant")
      self.db.executescript(DDL)
      for k,v in {"tenant":tenant,"vertical":vertical,"seed":str(seed),"day":"1","spec":canon(spec)}.items():self.db.execute("INSERT INTO meta VALUES (?,?)",(k,v))
      self.db.executemany("INSERT INTO customers VALUES(?,?)",[(f"c{i:04d}",f"Synthetic customer {i:04d}") for i in range(1,spec["customers"]+1)])
      self.db.executemany("INSERT INTO staff VALUES(?,?)",[(f"s{i:03d}",f"Synthetic staff {i:03d}") for i in range(1,spec["staff"]+1)])
      for p in spec["products"]:
        opening=0 if p["kind"]=="service" else 100
        self.db.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,0)",(p["id"],p["label"],p["kind"],p["price"],p["cost"],opening,opening))
 def one(self,q,args=()):
    x=self.db.execute(q,args).fetchone();return dict(x) if x else None
 def meta(self,k):return self.db.execute("SELECT v FROM meta WHERE k=?",(k,)).fetchone()[0]
 def row(self,table,id):
    need(table in ("products","customers","staff","orders","pos","outbox"),"invalid table")
    r=self.one(f"SELECT * FROM {table} WHERE id=?",(id,));need(r is not None,"unknown "+table);return r
 def ledger(self,r,day,*lines):
    need(sum(a for _,a in lines)==0,"unbalanced journal");self.db.executemany("INSERT INTO ledger VALUES(?,?,?,?)",[(r,acct,a,day) for acct,a in lines])
 def message(self,seq,r,order,status):self.db.execute("INSERT INTO outbox VALUES(?,?,?,?,?)",(r,order,status,seq,"pending"))
 def set_status(self,oid,status,seq,r):
    self.db.execute("UPDATE orders SET status=? WHERE id=?",(status,oid));self.message(seq,r,oid,status)
 def slot(self,staff,day,exclude=""):
    self.row("staff",staff)
    count=self.db.execute("SELECT count(*) FROM tasks WHERE staff=? AND day=? AND status='scheduled' AND order_id<>?",(staff,day,exclude)).fetchone()[0]
    need(count<4,"staff capacity exceeded")
 def apply(self,kind,a,r,seq,day):
    d=self.db
    if kind=="advance_day":
      need(type(a["day"]) is int and a["day"]==day+1 and day<120,"advance one day")
      need(d.execute("SELECT count(*) FROM tasks WHERE status='scheduled' AND day<?",(a["day"],)).fetchone()[0]==0,"unresolved prior service")
      d.execute("UPDATE meta SET v=? WHERE k='day'",(str(a["day"]),));return
    if kind=="create_order":
      need(ident(a["order"]) and not self.one("SELECT id FROM orders WHERE id=?",(a["order"],)),"duplicate order")
      self.row("customers",a["customer"]);p=self.row("products",a["sku"]);q=a["qty"]
      need(number(q,1,20) and number(a["due"],day,120),"invalid quantity or due day")
      staff=a["staff"]
      if p["kind"]=="service":
        need(q==1 and ident(staff),"service requires staff and qty1"); self.slot(staff,a["due"])
        d.execute("INSERT INTO tasks VALUES(?,?,?,?)",(a["order"],a["due"],staff,"scheduled"))
      else:need(staff=="","stock order has no staff")
      d.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,0,0)",(a["order"],a["customer"],a["sku"],q,a["due"],staff,"created",p["price"]*q,p["cost"]*q))
      self.message(seq,r,a["order"],"created");return
    if kind in ("reserve","fulfill","invoice","pay","refund","cancel","reschedule","reconcile"):
      oid=a["order"];o=self.row("orders",oid);p=self.row("products",o["sku"]);st=o["status"];q=o["qty"]
      if kind=="reserve":
        need(st=="created" and p["kind"]=="stock","reserve stock created order only")
        need(p["onhand"]-p["reserved"]>=q,"stock unavailable")
        d.execute("UPDATE products SET reserved=reserved+? WHERE id=?",(q,p["id"]));self.set_status(oid,"reserved",seq,r);return
      if kind=="fulfill":
        need((p["kind"]=="stock" and st=="reserved") or (p["kind"]=="service" and st=="created"),"order not fulfillable")
        need(o["due"]==day,"fulfill on scheduled due date")
        if p["kind"]=="stock":
          need(p["reserved"]>=q and p["onhand"]>=q,"reservation shortfall")
          d.execute("UPDATE products SET reserved=reserved-?,onhand=onhand-? WHERE id=?",(q,q,p["id"]))
          self.ledger(r,day,("cogs",o["cost"]),("inventory",-o["cost"]))
        else:
          d.execute("UPDATE tasks SET status='completed' WHERE order_id=?",(oid,))
          self.ledger(r,day,("service_cost",o["cost"]),("cash",-o["cost"]))
        self.set_status(oid,"fulfilled",seq,r);return
      if kind=="invoice":
        need(st=="fulfilled","invoice requires fulfillment")
        self.ledger(r,day,("receivable",o["price"]),("revenue",-o["price"]))
        self.set_status(oid,"invoiced",seq,r);return
      if kind=="pay":
        need(st in ("invoiced","partpaid") and number(a["amount"],1,o["price"]-o["paid"]),"invalid receipt")
        amt=a["amount"];d.execute("UPDATE orders SET paid=paid+? WHERE id=?",(amt,oid))
        self.ledger(r,day,("cash",amt),("receivable",-amt))
        self.set_status(oid,"paid" if o["paid"]+amt==o["price"] else "partpaid",seq,r);return
      if kind=="refund":
        need(st=="paid" and number(a["amount"],1,o["paid"]-o["refunded"]),"invalid refund")
        d.execute("UPDATE orders SET refunded=refunded+? WHERE id=?",(a["amount"],oid))
        self.ledger(r,day,("refunds",a["amount"]),("cash",-a["amount"]));return
      if kind=="cancel":
        need(st in ("created","reserved"),"order no longer cancellable")
        if st=="reserved":d.execute("UPDATE products SET reserved=reserved-? WHERE id=?",(q,p["id"]))
        if p["kind"]=="service":d.execute("UPDATE tasks SET status='cancelled' WHERE order_id=?",(oid,))
        self.set_status(oid,"cancelled",seq,r);return
      if kind=="reschedule":
        need(st in ("created","reserved") and number(a["day"],day,120),"invalid schedule")
        if p["kind"]=="service":
          self.slot(a["staff"],a["day"],oid);d.execute("UPDATE tasks SET day=?,staff=? WHERE order_id=?",(a["day"],a["staff"],oid))
        else:need(a["staff"]=="","stock order has no staff")
        d.execute("UPDATE orders SET due=?,staff=? WHERE id=?",(a["day"],a["staff"],oid));return
      if kind=="reconcile":
        latest=self.one("SELECT status,seq FROM outbox WHERE order_id=? ORDER BY seq DESC LIMIT 1",(oid,))
        need(latest is not None and latest["status"]==st,"source state mismatch")
        d.execute("INSERT INTO projection VALUES(?,?,?) ON CONFLICT(order_id) DO UPDATE SET status=excluded.status,seq=excluded.seq",(oid,st,latest["seq"]))
        d.execute("UPDATE outbox SET state='delivered' WHERE order_id=? AND seq<=?",(oid,latest["seq"]));return
    if kind=="dispatch":
      m=self.row("outbox",a["message"]);need(m["state"]=="pending","message not pending")
      p=self.one("SELECT seq FROM projection WHERE order_id=?",(m["order_id"],))
      if not p or p["seq"]<m["seq"]:
        d.execute("INSERT INTO projection VALUES(?,?,?) ON CONFLICT(order_id) DO UPDATE SET status=excluded.status,seq=excluded.seq",(m["order_id"],m["status"],m["seq"]))
      d.execute("UPDATE outbox SET state='delivered' WHERE id=?",(m["id"],));return
    if kind=="create_po":
      p=self.row("products",a["sku"]);need(p["kind"]=="stock" and number(a["qty"],1,500) and ident(a["po"]) and not self.one("SELECT id FROM pos WHERE id=?",(a["po"],)),"invalid purchase order")
      d.execute("INSERT INTO pos VALUES(?,?,?,?,?)",(a["po"],p["id"],a["qty"],"ordered",p["cost"]*a["qty"]));return
    if kind in ("receive_po","settle_po"):
      p=self.row("pos",a["po"])
      if kind=="receive_po":
        need(p["status"]=="ordered","already received")
        d.execute("UPDATE products SET onhand=onhand+? WHERE id=?",(p["qty"],p["sku"]))
        self.ledger(r,day,("inventory",p["cost"]),("payable",-p["cost"]))
        d.execute("UPDATE pos SET status='received' WHERE id=?",(p["id"],));return
      need(p["status"]=="received","PO not payable")
      self.ledger(r,day,("payable",p["cost"]),("cash",-p["cost"]));d.execute("UPDATE pos SET status='settled' WHERE id=?",(p["id"],));return
    if kind=="fault_drop":
      m=self.row("outbox",a["message"]);need(m["state"]=="pending","only pending fault")
      d.execute("UPDATE outbox SET state='lost' WHERE id=?",(m["id"],));return
    if kind=="fault_projection":
      self.row("orders",a["order"]);p=self.one("SELECT seq FROM projection WHERE order_id=?",(a["order"],));need(p is not None,"projection missing")
      need(a["status"] in ("created","reserved","paid","cancelled","fulfilled","invoiced"),"invalid injected value")
      d.execute("UPDATE projection SET status=? WHERE order_id=?",(a["status"],a["order"]));return
    raise Reject("unknown tool")
 def run(self,tenant,kind,a,request,version=None,trusted=False):
    need(tenant==self.meta("tenant"),"tenant mismatch");need(ident(request),"bad request")
    schema={**SCHEMAS,**(TRUSTED if trusted else {})};need(isinstance(kind,str) and kind in schema and type(a) is dict and set(a)==set(schema[kind]),"tool schema denied")
    with self.lock:
      self.db.execute("BEGIN IMMEDIATE")
      try:
        old=self.one("SELECT * FROM events WHERE request=?",(request,))
        if old:
          need(old["kind"]==kind and old["args"]==canon(a),"request conflict");self.db.execute("COMMIT");return {"version":old["seq"],"hash":old["hash"],"replay":True}
        prev=self.one("SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1");seq=1 if prev is None else prev["seq"]+1
        need(version is None or (type(version) is int and version==seq-1),"stale version")
        day=int(self.meta("day"));hprev="0"*64 if prev is None else prev["hash"];self.apply(kind,a,request,seq,day)
        e={"seq":seq,"request":request,"kind":kind,"args":a,"day":day,"prev":hprev};h=sha(e)
        self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",(seq,request,kind,canon(a),day,hprev,h))
        self.db.execute("COMMIT");return {"version":seq,"hash":h,"replay":False}
      except BaseException:self.db.execute("ROLLBACK");raise
 def export(self):
    with self.lock:
      return {t:[dict(r) for r in self.db.execute(f"SELECT * FROM {t} ORDER BY rowid")] for t in TABLES}
 def clone(self):
    w=World();self.db.backup(w.db);return w
 def close(self):self.db.close()
