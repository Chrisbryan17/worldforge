"""Generate novel world tasks and semantic goal contracts, kept separately.

Every task starts from a real compiled world. Reference solutions are only
used to instantiate a goal state, never passed to the agent runtime.
"""
from .engine import World,read_spec,sha
from .compiler import compile_world
from .audit import audit
from functools import lru_cache
from collections import Counter
import random,json
FAMILIES=("order_to_cash","recover_integration","procure_to_pay","partial_payment","reschedule","refund","release_reservation","cross_system")
VERTICALS=("salon","florist","hvac","commerce","agency","restaurant")

def canonical_business(x):
    """Action-order independent state; preserve exact business entities."""
    def rows(t,key):return sorted(x[t],key=lambda r:r[key])
    ledger=Counter()
    for r in x["ledger"]:ledger[(r["day"],r["account"])]+=r["delta"]
    return {"meta":sorted(x["meta"],key=lambda r:r["k"]),"products":rows("products","id"),"customers":rows("customers","id"),"staff":rows("staff","id"),"orders":rows("orders","id"),"pos":rows("pos","id"),"tasks":rows("tasks","order_id"),"projection":sorted([{"order_id":r["order_id"],"status":r["status"]} for r in x["projection"]],key=lambda r:r["order_id"]),"ledger_balances":[[day,account,amt] for (day,account),amt in sorted(ledger.items()) if amt]}
@lru_cache(maxsize=30)
def cached_base(vertical,seed,day):
    w,_=compile_world(vertical,seed,day-1);w.run(w.meta("tenant"),"advance_day",{"day":day},"fixture-day")
    return w
def compile_task(vertical,family,seed=1):
    if vertical not in VERTICALS or family not in FAMILIES or not (type(seed) is int and 0<=seed<=10**9):raise ValueError("unknown task")
    rng=random.Random(seed); day=31+seed%50
    w=cached_base(vertical,seed,day).clone();tenant=w.meta("tenant");spec=read_spec(vertical)
    stock=[p for p in spec["products"] if p["kind"]=="stock"];services=[p for p in spec["products"] if p["kind"]=="service"]
    p=rng.choice(stock);svc=rng.choice(services);sku=p["id"];price=p["price"];qty=2+seed%3;customer=f"c{1+seed%spec['customers']:04d}"
    staff=f"s{1+seed%spec['staff']:03d}";staff2=f"s{1+(seed+1)%spec['staff']:03d}"
    oid="target-order";oid2="target-service";pid="target-po";n=0
    def fixture(k,**args):
        nonlocal n;n+=1;r=f"f{n:04d}";w.run(tenant,k,args,r,trusted=k.startswith("fault_"));return r
    def order(oid,product,quantity,who=customer,person=""):
        return {"order":oid,"customer":who,"sku":product,"qty":quantity,"due":day,"staff":person}
    if family in ("order_to_cash","recover_integration","partial_payment","refund","release_reservation"):
        fixture("create_order",**order(oid,sku,qty));fixture("reconcile",order=oid)
        if family!="order_to_cash":fixture("reserve",order=oid)
        if family in ("recover_integration","partial_payment","refund"):
            fixture("fulfill",order=oid);fixture("invoice",order=oid)
            if family=="partial_payment":fixture("pay",order=oid,amount=price*qty//3);fixture("reconcile",order=oid)
            else:
                key=fixture("pay",order=oid,amount=price*qty)
                if family=="recover_integration":
                    fixture("fault_drop",message=key);fixture("fault_projection",order=oid,status="created")
                else:fixture("reconcile",order=oid)
    if family=="release_reservation":fixture("reconcile",order=oid)
    if family=="procure_to_pay":fixture("create_po",po=pid,sku=sku,qty=17+seed%8)
    if family=="reschedule":
        fixture("create_order",**order(oid,svc["id"],1,person=staff));fixture("reconcile",order=oid)
    if family=="cross_system":
        # Start with a lost final CRM update on a separate existing order, plus a new procurement and service chain.
        fixture("create_order",**order(oid,sku,qty));fixture("reserve",order=oid);fixture("fulfill",order=oid);fixture("invoice",order=oid);key=fixture("pay",order=oid,amount=qty*price)
        fixture("fault_drop",message=key)
        fixture("create_po",po=pid,sku=sku,qty=12+seed%5)
        fixture("create_order",**order(oid2,svc["id"],1,person=staff))
    baseline=w.export()
    a=audit(baseline);assert a["valid"],a
    steps=[];allowed=set();scope_orders={oid};scope_pos=set()
    def add(k,**args):steps.append((k,args));allowed.add(k)
    def sync(i):add("reconcile",order=i);allowed.add("dispatch")
    if family=="order_to_cash":
        add("reserve",order=oid);add("fulfill",order=oid);add("invoice",order=oid);add("pay",order=oid,amount=price*qty);sync(oid)
        instruction=f"Fulfill {oid} today using its reserved stock, issue the invoice, receive the full amount and synchronize the CRM. Do not change unrelated records."
    elif family=="recover_integration":
        sync(oid);instruction=f"Repair stale CRM state and lost delivery for {oid}. Source of truth is the operations order. Do not post any money or inventory changes."
    elif family=="procure_to_pay":
        scope_orders=set();scope_pos={pid};add("receive_po",po=pid);add("settle_po",po=pid)
        instruction=f"Receive and settle the existing supplier purchase order {pid}. Preserve all other records."
    elif family=="partial_payment":
        amount=price*qty-price*qty//3;add("pay",order=oid,amount=amount);sync(oid)
        instruction=f"Collect the remaining balance of {oid} and synchronize the CRM. Do not create a new invoice."
    elif family=="reschedule":
        add("reschedule",order=oid,day=day+1,staff=staff2)
        instruction=f"Reschedule {oid} to business day {day+1}, staff {staff2}; do not recognize revenue or consume stock."
    elif family=="refund":
        add("refund",order=oid,amount=200+seed%701)
        instruction=f"Refund {(200+seed%701)/100:.2f} USD against {oid}, preserving original service/order history."
    elif family=="release_reservation":
        add("cancel",order=oid);sync(oid)
        instruction=f"Cancel {oid}, release its reserved inventory and reconcile CRM."
    else:
        scope_orders={oid,oid2};scope_pos={pid}
        sync(oid);add("receive_po",po=pid);add("settle_po",po=pid);add("fulfill",order=oid2);add("invoice",order=oid2);add("pay",order=oid2,amount=svc["price"]);sync(oid2)
        instruction=f"Recover CRM for paid {oid}; receive and pay {pid}; complete service {oid2} today, invoice it, collect the full balance and synchronize CRM. Preserve other customer, stock and financial records. Independent streams may be processed in any valid order."
    ref=w.clone()
    for j,(k,args) in enumerate(steps):ref.run(tenant,k,args,f"reference{j:02d}")
    result=ref.export();aud=audit(result);assert aud["valid"] and not aud["drift"] and not aud["pending"],aud
    task_id=f"{vertical}-{family}-{seed}"
    public={"task_id":task_id,"tenant":tenant,"family":family,"day":day,"instructions":instruction,"starting_version":len(baseline["events"]),"initial_sha256":sha(baseline),"operation_budget":len(steps)+7}
    contract={"public_sha256":sha(public),"task_id":task_id,"tenant":tenant,"base":baseline,"goal":canonical_business(result),"allowed_ops":sorted(allowed),"order_scope":sorted(scope_orders),"po_scope":sorted(scope_pos),"operation_budget":public["operation_budget"]}
    ref.close();return public,contract,w,steps
