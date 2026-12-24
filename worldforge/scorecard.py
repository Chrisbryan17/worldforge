"""Aggregate externally supplied agent results against separately held contracts.

No candidate code execution or model secrets. A caller labels a submission
set; the label is not proof of the actual model used.
"""
import json,math,argparse
from pathlib import Path
from collections import defaultdict
from .grade import grade
def wilson(k,n,z=1.959963984540054):
    if not n:return [0,1]
    p=k/n;den=1+z*z/n;center=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0,center-half),min(1,center+half)]
def aggregate(label,contracts,results):
    if not isinstance(label,str) or not 0<len(label)<=100:raise ValueError("label")
    groups=defaultdict(list); missing=[];rows=[]
    for c in contracts:
      tid=c["task_id"]
      if tid not in results:missing.append(tid);r={"task_id":tid,"reward":0,"checks":{"missing_submission":False}}
      else:r=grade(c,results[tid])
      rows.append(r);groups[tid.split("-",1)[0]].append(r["reward"])
    def line(r):
      n=len(r);k=sum(r);return {"passed":k,"total":n,"rate":k/n if n else None,"wilson95":wilson(k,n)}
    return {"submission_label":label,"identity_verified":False,"overall":line([r["reward"] for r in rows]),"by_vertical":{k:line(v) for k,v in sorted(groups.items())},"missing":missing,"unexpected_submission_ids":sorted(set(results)-{c["task_id"] for c in contracts}),"results":rows}
def main():
 p=argparse.ArgumentParser();p.add_argument("--label",required=True);p.add_argument("--contracts",required=True);p.add_argument("--results",required=True);p.add_argument("--output",required=True);a=p.parse_args()
 c=[json.loads(f.read_text()) for f in sorted(Path(a.contracts).glob("*.json"))];ids=[x["task_id"] for x in c]
 if not ids or len(ids)!=len(set(ids)):p.error("contract IDs must be nonempty and unique")
 r={f.stem:json.loads(f.read_text()) for f in Path(a.results).glob("*.json")}
 out=aggregate(a.label,c,r);Path(a.output).write_text(json.dumps(out,indent=2)+"\n");print(json.dumps(out["overall"]))
if __name__=="__main__":main()
