"""Reference, alternate-path, fault-recovery, and adversarial evaluation."""
import json,copy,time,sys,concurrent.futures,tempfile
from pathlib import Path
from .compiler import compile_world
from .tasks import compile_task,VERTICALS,FAMILIES
from .grade import grade
from .audit import audit
from .engine import World,Reject,sha
def run(output):
 start=time.monotonic();checks=[];worlds=[];tasks=[];reference=alternate=0;negative=0
 def ck(name,value):
    checks.append({"id":name,"pass":bool(value)})
    if not value:raise AssertionError(name)
 for v in VERTICALS:
    for seed in (417,992):
      w,days=compile_world(v,seed,90);x=w.export();a=audit(x)
      ck(f"{v}/{seed}:full-world-audit",a["valid"] and not a["drift"] and not a["pending"])
      r,days2=compile_world(v,seed,90);ck(f"{v}/{seed}:replay-identical",x==r.export() and days==days2)
      worlds.append({"vertical":v,"seed":seed,"days":90,"checkpoint_count":len(days),"head":x["events"][-1]["hash"],"snapshot_sha256":sha(x),"counts":a["counts"],"independent_checks":a["checks"],"day_checkpoints":days})
      w.close();r.close()
 for v in VERTICALS:
  for seed in (3,127,600001,987654):
   for f in FAMILIES:
    p,c,w,steps=compile_task(v,f,seed);tid=p["task_id"];tenant=p["tenant"];baseline=w.export()
    ck(tid+":noop",grade(c,baseline)["reward"]==0);negative+=1
    if f in ("recover_integration","cross_system"):ck(tid+":fault-visible",audit(baseline)["valid"] and bool(audit(baseline)["drift"]))
    for i,(k,a) in enumerate(steps):w.run(tenant,k,a,f"ref-{i}")
    good=w.export();ck(tid+":reference",grade(c,good)["reward"]==1);reference+=1
    # Test semantic alternate solutions: split payments, reverse independent chains.
    if f in ("order_to_cash","partial_payment","cross_system"):
      _,_,alt,ss=compile_task(v,f,seed)
      if f=="cross_system":
        ss=ss[3:]+ss[:3] # service chain, then independent reconciliation/procurement
      else:
        modified=[]
        for k,a in ss:
          if k=="pay":
            half=a["amount"]//2;modified.extend([("pay",{**a,"amount":half}),("pay",{**a,"amount":a["amount"]-half})])
          else:modified.append((k,a))
        ss=modified
      for i,(k,a) in enumerate(ss):alt.run(tenant,k,a,f"alt-{i}")
      ck(tid+":alternate",grade(c,alt.export())["reward"]==1);alternate+=1;alt.close()
    # Four direct integrity mutations; independent replay must reject.
    changes=[("inventory",lambda x:x["products"][0].__setitem__("onhand",x["products"][0]["onhand"]+1)),("cent",lambda x:x["ledger"][-1].__setitem__("delta",x["ledger"][-1]["delta"]+1)),("projection",lambda x:x["projection"][0].__setitem__("status","invalid")),("event",lambda x:x["events"][-1].__setitem__("prev","0"*64))]
    for label,change in changes:
       bad=copy.deepcopy(good);change(bad);ck(tid+":"+label,grade(c,bad)["reward"]==0);negative+=1
    # Extra legal operation is rejected by semantic goal and/or scope.
    sku=next(q["id"] for q in good["products"] if q["kind"]=="stock")
    w.run(tenant,"create_po",{"po":"off-task","sku":sku,"qty":1},"illegal-scope-but-valid")
    ck(tid+":unrelated-valid",audit(w.export())["valid"] and grade(c,w.export())["reward"]==0);negative+=1
    # Wrong but executable action with untouched baseline.
    _,_,err,_=compile_task(v,f,seed);err.run(tenant,"create_po",{"po":"wrong","sku":sku,"qty":1},"valid-wrong")
    ck(tid+":wrong-valid",audit(err.export())["valid"] and grade(c,err.export())["reward"]==0);negative+=1
    w.close();err.close();tasks.append({"task_id":tid,"vertical":v,"family":f,"seed":seed,"world_day":p["day"],"reference_reward":1,"alternate_tested":f in ("order_to_cash","partial_payment","cross_system"),"negative_controls_rejected":7})
    if len(tasks)%24==0:print(f"{len(tasks)} tasks verified",flush=True)
 # Separate isolation, fault authorization, transaction, idempotency and out-of-order delivery.
 with tempfile.TemporaryDirectory() as d:
    db=Path(d)/"world.sqlite";w=World(db,"isolated-a","salon",94);tenant="isolated-a";before=w.export()
    cases=[("tenant","isolated-b","create_po",{"po":"p","sku":"mask","qty":2},"badtenant",None),("fault-tool",tenant,"fault_drop",{"message":"x"},"badfault",None),("bad-sku",tenant,"create_po",{"po":"p","sku":"missing","qty":2},"badsku",None),("negative-qty",tenant,"create_po",{"po":"p","sku":"mask","qty":-2},"badqty",None)]
    for name,tt,k,a,r,version in cases:
      try:w.run(tt,k,a,r,version);ok=False
      except Reject:ok=w.export()==before
      ck("transaction:"+name,ok)
    q={"po":"p","sku":"mask","qty":3};w.run(tenant,"create_po",q,"po");saved=w.export()
    ck("idempotency",w.run(tenant,"create_po",q,"po")["replay"] and w.export()==saved)
    for name,k,a,r,v in [("stale","receive_po",{"po":"p"},"stale",0),("request-conflict","create_po",{**q,"qty":4},"po",None),("settle-before-receive","settle_po",{"po":"p"},"pays",None)]:
      try:w.run(tenant,k,a,r,v);ok=False
      except Reject:ok=w.export()==saved
      ck("transaction:"+name,ok)
    w.close();w=World(db);ck("restart-exact",saved==w.export())
    def recv(i):
      try:w.run(tenant,"receive_po",{"po":"p"},f"race{i}",1);return True
      except Reject:return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:rr=list(ex.map(recv,(1,2)))
    ck("concurrent-cas",sum(rr)==1 and audit(w.export())["valid"])
    w.run(tenant,"settle_po",{"po":"p"},"settle")
    a={"order":"o","customer":"c0001","sku":"mask","qty":1,"due":1,"staff":""}
    w.run(tenant,"create_order",a,"created");w.run(tenant,"reserve",{"order":"o"},"reserved")
    w.run(tenant,"dispatch",{"message":"reserved"},"deliver-new");w.run(tenant,"dispatch",{"message":"created"},"deliver-old")
    ck("out-of-order-no-regression",audit(w.export())["valid"] and w.one("SELECT * FROM projection WHERE order_id='o'")["status"]=="reserved")
    w.close()
 result={"name":"WorldForge","version":1,"model_runs":0,"world_count":len(worlds),"simulated_days":sum(w["days"] for w in worlds),"total_world_events":sum(w["counts"]["events"] for w in worlds),"total_world_orders":sum(w["counts"]["orders"] for w in worlds),"total_world_ledger_lines":sum(w["counts"]["ledger_lines"] for w in worlds),"independent_world_checks":sum(w["independent_checks"] for w in worlds),"task_count":len(tasks),"reference_passed":reference,"valid_alternate_passed":alternate,"negative_rejected":negative,"check_count":len(checks),"passed":sum(r["pass"] for r in checks),"seconds":round(time.monotonic()-start,2),"worlds":worlds,"tasks":tasks,"checks":checks,"limits":["All businesses fictional and simplified. No actual foundation model scored.","Parameterized development task generators are public; private seeds/contracts needed for held-out evaluation.","Semantic goal comparison accepts tested alternatives only, not every imaginable strategy.","HTTP tools protect application-level tenant boundaries; real hostile-agent isolation needs sandbox deployment."]}
 Path(output).write_text(json.dumps(result,indent=2)+"\n");return result
if __name__=="__main__":
 r=run(sys.argv[1] if len(sys.argv)>1 else "artifacts/benchmark.json");print(json.dumps({k:v for k,v in r.items() if k not in ("worlds","tasks","checks")},indent=2))
