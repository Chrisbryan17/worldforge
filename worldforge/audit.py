"""Independent relational ledger, event replay and integration reconciliation.

Does not import the simulator. The trusted compiler specification is external
to the submission. Injected faults are reconstructible, but drift is reported.
"""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json,re
def serial(o):return json.dumps(o,sort_keys=True,separators=(",",":"),allow_nan=False)
def hashobj(o):return hashlib.sha256(serial(o).encode()).hexdigest()
def audit(x):
 errors=[];checks=0
 def ck(value,label):
    nonlocal checks;checks+=1
    if not value:errors.append(label)
 try:
    m={r["k"]:r["v"] for r in x["meta"]};spec=json.loads((Path(__file__).resolve().parents[1]/"worlds"/"verticals.json").read_text())[m["vertical"]]
    ck(m["spec"]==serial(spec),"spec binding")
    customers={f"c{i:04d}":{"id":f"c{i:04d}","name":f"Synthetic customer {i:04d}"} for i in range(1,spec["customers"]+1)}
    staff={f"s{i:03d}":{"id":f"s{i:03d}","name":f"Synthetic staff {i:03d}"} for i in range(1,spec["staff"]+1)}
    products={}
    for p in spec["products"]:
      o=0 if p["kind"]=="service" else 100;products[p["id"]]={**p,"opening":o,"onhand":o,"reserved":0}
    orders={};pos={};tasks={};outbox={};proj={};ledger=[];day=1;prior="0"*64;seen=set()
    def post(r,*pairs):ledger.extend({"ref":r,"account":ac,"delta":v,"day":day} for ac,v in pairs)
    def status(oid,new,seq,r):
      orders[oid]["status"]=new;outbox[r]={"id":r,"order_id":oid,"status":new,"seq":seq,"state":"pending"}
    def slot(st,dd,skip=""):
      ck(st in staff,"staff exists")
      ck(sum(t["staff"]==st and t["day"]==dd and t["status"]=="scheduled" and t["order_id"]!=skip for t in tasks.values())<4,"staff capacity")
    for i,e in enumerate(x["events"],1):
      a=json.loads(e["args"]);r=e["request"];k=e["kind"]
      ck(e["seq"]==i and e["prev"]==prior and e["day"]==day and r not in seen and hashobj({"seq":i,"request":r,"kind":k,"args":a,"day":day,"prev":prior})==e["hash"],"event chain")
      prior=e["hash"];seen.add(r)
      if k=="advance_day":
        ck(a["day"]==day+1 and day<120 and not any(t["status"]=="scheduled" and t["day"]<a["day"] for t in tasks.values()),"day advance");day=a["day"]
      elif k=="create_order":
        oid=a["order"];p=products[a["sku"]];q=a["qty"];ck(oid not in orders and a["customer"] in customers and type(q) is int and 1<=q<=20 and day<=a["due"]<=120,"create order")
        if p["kind"]=="service":
          ck(q==1,"service quantity");slot(a["staff"],a["due"]);tasks[oid]={"order_id":oid,"day":a["due"],"staff":a["staff"],"status":"scheduled"}
        else:ck(a["staff"]=="","stock staff")
        orders[oid]={"id":oid,"customer":a["customer"],"sku":a["sku"],"qty":q,"due":a["due"],"staff":a["staff"],"status":"created","price":q*p["price"],"cost":q*p["cost"],"paid":0,"refunded":0}
        status(oid,"created",i,r)
      elif k in ("reserve","fulfill","invoice","pay","refund","cancel","reschedule","reconcile"):
        oid=a["order"];o=orders[oid];p=products[o["sku"]];q=o["qty"];st=o["status"]
        if k=="reserve":
          ck(st=="created" and p["kind"]=="stock" and p["onhand"]-p["reserved"]>=q,"reserve constraints");p["reserved"]+=q;status(oid,"reserved",i,r)
        elif k=="fulfill":
          ck(o["due"]==day and ((p["kind"]=="stock" and st=="reserved") or (p["kind"]=="service" and st=="created")),"fulfill constraints")
          if p["kind"]=="stock":
            ck(p["reserved"]>=q and p["onhand"]>=q,"physical inventory");p["onhand"]-=q;p["reserved"]-=q;post(r,("cogs",o["cost"]),("inventory",-o["cost"]))
          else:tasks[oid]["status"]="completed";post(r,("service_cost",o["cost"]),("cash",-o["cost"]))
          status(oid,"fulfilled",i,r)
        elif k=="invoice":
          ck(st=="fulfilled","invoice constraints");post(r,("receivable",o["price"]),("revenue",-o["price"]));status(oid,"invoiced",i,r)
        elif k=="pay":
          amt=a["amount"];ck(st in ("invoiced","partpaid") and type(amt) is int and 0<amt<=o["price"]-o["paid"],"payment constraints")
          o["paid"]+=amt;post(r,("cash",amt),("receivable",-amt));status(oid,"paid" if o["paid"]==o["price"] else "partpaid",i,r)
        elif k=="refund":
          amt=a["amount"];ck(st=="paid" and type(amt) is int and 0<amt<=o["paid"]-o["refunded"],"refund constraints")
          o["refunded"]+=amt;post(r,("refunds",amt),("cash",-amt))
        elif k=="cancel":
          ck(st in ("created","reserved"),"cancel constraints")
          if st=="reserved":p["reserved"]-=q
          if p["kind"]=="service":tasks[oid]["status"]="cancelled"
          status(oid,"cancelled",i,r)
        elif k=="reschedule":
          ck(st in ("created","reserved") and day<=a["day"]<=120,"reschedule constraints")
          if p["kind"]=="service":
            slot(a["staff"],a["day"],oid);tasks[oid].update(day=a["day"],staff=a["staff"])
          else:ck(a["staff"]=="","stock reschedule staff")
          o.update(due=a["day"],staff=a["staff"])
        else:
          arr=[v for v in outbox.values() if v["order_id"]==oid]
          latest=max(arr,key=lambda v:v["seq"]);ck(latest["status"]==st,"source status")
          proj[oid]={"order_id":oid,"status":st,"seq":latest["seq"]}
          for msg in arr:
            if msg["seq"]<=latest["seq"]:msg["state"]="delivered"
      elif k=="dispatch":
        msg=outbox[a["message"]];oid=msg["order_id"];ck(msg["state"]=="pending","delivery eligibility")
        if oid not in proj or proj[oid]["seq"]<msg["seq"]:proj[oid]={"order_id":oid,"status":msg["status"],"seq":msg["seq"]}
        msg["state"]="delivered"
      elif k=="create_po":
        p=products[a["sku"]];q=a["qty"];ck(p["kind"]=="stock" and type(q) is int and 1<=q<=500 and a["po"] not in pos,"PO constraints")
        pos[a["po"]]={"id":a["po"],"sku":p["id"],"qty":q,"status":"ordered","cost":q*p["cost"]}
      elif k in ("receive_po","settle_po"):
        po=pos[a["po"]];cost=po["cost"]
        if k=="receive_po":
          ck(po["status"]=="ordered","receipt once");products[po["sku"]]["onhand"]+=po["qty"];post(r,("inventory",cost),("payable",-cost));po["status"]="received"
        else:
          ck(po["status"]=="received","settlement once");post(r,("payable",cost),("cash",-cost));po["status"]="settled"
      elif k=="fault_drop":
        msg=outbox[a["message"]];ck(msg["state"]=="pending","fault injection precondition");msg["state"]="lost"
      elif k=="fault_projection":
        ck(a["order"] in proj,"fault projection source");proj[a["order"]]["status"]=a["status"]
      else:errors.append("unknown event")
    ck(str(day)==m["day"],"clock binding")
    mappings={"customers":(customers,"id"),"staff":(staff,"id"),"products":(products,"id"),"orders":(orders,"id"),"pos":(pos,"id"),"tasks":(tasks,"order_id"),"projection":(proj,"order_id"),"outbox":(outbox,"id")}
    for table,(expected,key) in mappings.items():
      v={r[key]:r for r in x[table]};ck(len(v)==len(x[table]) and v==expected,"independent "+table)
    ck(x["ledger"]==ledger,"independent ledger")
    bal=Counter();per=Counter()
    for entry in x["ledger"]:ck(type(entry["delta"]) is int,"integer cents");bal[entry["account"]]+=entry["delta"];per[entry["ref"]]+=entry["delta"]
    ck(sum(bal.values())==0 and all(v==0 for v in per.values()),"double-entry")
    invoices=[o for o in orders.values() if o["status"] in ("invoiced","partpaid","paid")]
    ck(-bal["revenue"]==sum(o["price"] for o in invoices),"revenue conservation")
    ck(bal["receivable"]==sum(o["price"]-o["paid"] for o in invoices),"accounts receivable")
    ck(bal["refunds"]==sum(o["refunded"] for o in orders.values()),"refund conservation")
    ck(-bal["payable"]==sum(p["cost"] for p in pos.values() if p["status"]=="received"),"accounts payable")
    ck(bal["inventory"]==sum((p["onhand"]-p["opening"])*p["cost"] for p in products.values()),"inventory value")
    for p in products.values():
      ck(0<=p["reserved"]<=p["onhand"] and p["reserved"]==sum(o["qty"] for o in orders.values() if o["sku"]==p["id"] and o["status"]=="reserved"),"reservation balance")
    drift=[];pending=[]
    latest={}
    for v in outbox.values():
      if v["order_id"] not in latest or latest[v["order_id"]]["seq"]<v["seq"]:latest[v["order_id"]]=v
      if v["state"]!="delivered":pending.append(v["id"])
    for oid,o in orders.items():
      row=proj.get(oid);last=latest.get(oid)
      if not row or row["status"]!=o["status"] or not last or row["seq"]!=last["seq"]:drift.append(oid)
    return {"valid":not errors,"checks":checks,"errors":sorted(set(errors)),"drift":sorted(drift),"pending":sorted(pending),"counts":{"events":len(x["events"]),"orders":len(orders),"purchase_orders":len(pos),"ledger_lines":len(ledger)},"balances":dict(bal)}
 except (KeyError,IndexError,TypeError,ValueError,AttributeError,OverflowError) as e:return {"valid":False,"checks":checks,"errors":["malformed: "+type(e).__name__]}
