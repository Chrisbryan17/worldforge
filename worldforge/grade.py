"""Goal-based independent evaluator, not an exact action-sequence matcher."""
from .audit import audit,hashobj
from collections import Counter
import json
def business(x):
    ledger=Counter()
    for r in x["ledger"]:ledger[(r["day"],r["account"])]+=r["delta"]
    keys={"meta":"k","products":"id","customers":"id","staff":"id","orders":"id","pos":"id","tasks":"order_id"}
    out={t:sorted(x[t],key=lambda r:r[k]) for t,k in keys.items()}
    out["projection"]=sorted([{"order_id":r["order_id"],"status":r["status"]} for r in x["projection"]],key=lambda r:r["order_id"])
    out["ledger_balances"]=[[day,account,amt] for (day,account),amt in sorted(ledger.items()) if amt]
    return out
def grade(contract,submission):
 try:
    base=contract["base"];n=len(base["events"]);sub= submission["events"];suffix=sub[n:]
    a=audit(submission);allowed=set(contract["allowed_ops"]);orders=set(contract["order_scope"]);pos=set(contract["po_scope"])
    by_message={v["id"]:v for v in submission["outbox"]}
    # Permit permutations and split payments, but not actions on unrelated records or privileged faults.
    scope=True
    for e in suffix:
      k=e["kind"];p=json.loads(e["args"])
      scope &= k in allowed
      if k=="dispatch":scope &= p["message"] in by_message and by_message[p["message"]]["order_id"] in orders
      elif "order" in p:scope &= p["order"] in orders
      elif "po" in p:scope &= p["po"] in pos
      else:scope=False
    checks={"independent_integrity":a["valid"],"initial_event_prefix":sub[:n]==base["events"],"source_world_bound":{r["k"]:r["v"] for r in submission["meta"]}=={r["k"]:r["v"] for r in base["meta"]},"semantic_goal":business(submission)==contract["goal"],"all_integrations_reconciled":not a.get("drift",["unknown"]) and not a.get("pending",["unknown"]),"mutation_scope":bool(scope),"action_budget":0<len(suffix)<=contract["operation_budget"]}
    return {"task_id":contract["task_id"],"reward":int(all(checks.values())),"checks":checks,"drift":a.get("drift",[]),"conservation_errors":a.get("errors",[]),"committed_actions":len(suffix)}
 except (KeyError,IndexError,ValueError,TypeError,AttributeError):return {"task_id":contract.get("task_id","unknown"),"reward":0,"checks":{"submission_valid":False}}
