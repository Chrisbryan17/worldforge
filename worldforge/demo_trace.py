"""Generate a small reproducible cross-system trace from an actual world run."""
from .tasks import compile_task
from .audit import audit
from .grade import grade
from pathlib import Path
import json
def build_trace():
 p,c,w,steps=compile_task("salon","cross_system",817)
 def view(action,receipt=None):
    x=w.export(); a=audit(x);by={o["id"]:o for o in x["orders"]};pro={r["order_id"]:r for r in x["projection"]};pos={r["id"]:r for r in x["pos"]}
    return {"action":action,"receipt":receipt,"version":len(x["events"]),"target_order":{k:by["target-order"][k] for k in ("status","price","paid","refunded")},"crm_order":pro.get("target-order",{}).get("status","missing"),"target_service":{k:by["target-service"][k] for k in ("status","price","paid","refunded")},"crm_service":pro.get("target-service",{}).get("status","missing"),"supplier_po":pos["target-po"]["status"],"drift":a["drift"],"pending":len(a["pending"]),"balances":a["balances"],"grade":grade(c,x)}
 trace=[view("Initial world: integration failure, unpaid supplier, pending service")]
 for i,(k,args) in enumerate(steps):
    r=w.run(p["tenant"],k,args,f"trace-{i:02d}");trace.append(view(k.replace("_"," ")+" · "+str(args.get("order",args.get("po",""))),r))
 w.close()
 return {"task":p,"steps":trace}
if __name__=="__main__":Path("artifacts/demo-trace.json").write_text(json.dumps(build_trace(),indent=2)+"\n")
