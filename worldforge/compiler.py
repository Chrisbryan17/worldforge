"""Generate complete multi-system companies from declarative industry specs."""
from .engine import World,read_spec,sha
import random,json
from collections import Counter

def compile_world(vertical,seed=42,days=90,path=":memory:",tenant=None):
    if not 1<=days<=119:raise ValueError("days 1..119")
    spec=read_spec(vertical);tenant=tenant or f"{vertical}-{seed}"
    w=World(path,tenant,vertical,seed,spec);rng=random.Random(seed);n=0;snapshots=[]
    def act(k,**a):
        nonlocal n;n+=1;r=f"p{n:07d}";w.run(tenant,k,a,r);return r
    def sync(order):act("reconcile",order=order)
    def buy(sku,q,d,i):
        pid=f"po-{d:03d}-{i:02d}";act("create_po",po=pid,sku=sku,qty=q);act("receive_po",po=pid);act("settle_po",po=pid)
    for day in range(1,days+1):
      if day>1:act("advance_day",day=day)
      skus=spec["products"]
      for i,p in enumerate(skus):
        if p["kind"]=="stock":
          stock=w.row("products",p["id"])
          if stock["onhand"]<40:buy(p["id"],90,day,i)
      for j in range(spec["daily_orders"]):
        p=rng.choice(skus);oid=f"o-{day:03d}-{j:03d}";qty=1 if p["kind"]=="service" else rng.randint(1,4)
        staff=f"s{1+j%spec['staff']:03d}" if p["kind"]=="service" else "";customer=f"c{rng.randint(1,spec['customers']):04d}"
        r=act("create_order",order=oid,customer=customer,sku=p["id"],qty=qty,due=day,staff=staff)
        # Some updates delivered immediately, others out of order. Reconcile is authoritative.
        if rng.randrange(3)==0:act("dispatch",message=r)
        if p["kind"]=="stock":act("reserve",order=oid)
        if rng.randrange(12)==0:
          act("cancel",order=oid);sync(oid);continue
        act("fulfill",order=oid);act("invoice",order=oid)
        if rng.randrange(4)==0:
          half=p["price"]*qty//2;act("pay",order=oid,amount=half);act("pay",order=oid,amount=p["price"]*qty-half)
        else:act("pay",order=oid,amount=p["price"]*qty)
        if rng.randrange(20)==0:act("refund",order=oid,amount=min(500,p["price"]*qty))
        sync(oid)
      if day%10==0 or day==days:
        x=w.export();snapshots.append({"day":day,"events":len(x["events"]),"sha256":sha(x)})
    return w,snapshots
