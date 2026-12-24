import json,urllib.request,urllib.error,threading
from http.server import ThreadingHTTPServer
from worldforge.tasks import compile_task
from worldforge.api import handler
from worldforge.grade import grade
def main():
 p,c,w,steps=compile_task("hvac","cross_system",817);t=p["tenant"]
 server=ThreadingHTTPServer(("127.0.0.1",0),handler(w,p));th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 root=f"http://127.0.0.1:{server.server_port}"
 def req(path,obj=None):
    try:
      r=urllib.request.Request(root+path,data=json.dumps(obj).encode() if obj is not None else None,headers={"Content-Type":"application/json"})
      with urllib.request.urlopen(r,timeout=5) as o:return o.status,json.load(o)
    except urllib.error.HTTPError as e:return e.code,json.load(e)
 checks={}
 try:
    checks["public_task_only"]=req("/api/task")== (200,p)
    checks["grade_route_absent"]=req("/api/grade",{})[0]==404
    checks["fault_tool_absent"]="fault_drop" not in req("/api/tools")[1]["write_tools"]
    checks["cross_tenant_read_denied"]=req("/api/state?tenant=other&system=crm")[0]==403
    checks["cross_tenant_write_denied"]=req("/api/action",{"tenant":"other","kind":"reconcile","args":{"order":"target-order"},"request":"unauth"})[0]==403
    checks["query_pagination"]=req(f"/api/state?tenant={t}&system=operations&limit=4")[1]["next_offset"]==4
    checks["separate_crm_drift_visible"]=req(f"/api/state?tenant={t}&system=crm&id=target-order")[1]["rows"]==[]
    checks["source_paid"]=req(f"/api/state?tenant={t}&system=operations&id=target-order")[1]["rows"][0]["status"]=="paid"
    b=req("/api/export")[1]
    checks["initial_fail"]=grade(c,b)["reward"]==0
    v=p["starting_version"]
    checks["stale_atomic"]=req("/api/action",{"tenant":t,"kind":"reconcile","args":{"order":"target-order"},"request":"stale","version":0})[0]==409 and req("/api/export")[1]==b
    for i,(k,a) in enumerate(steps):
       status,result=req("/api/action",{"tenant":t,"kind":k,"args":a,"request":f"tool-{i}","version":v+i});checks[f"step_{i+1}"]=status==200 and result["version"]==v+i+1
    checks["semantic_task_pass"]=grade(c,req("/api/export")[1])["reward"]==1
 finally:server.shutdown();server.server_close();w.close();th.join(timeout=2)
 assert all(checks.values()),checks
 return {"passed":sum(checks.values()),"total":len(checks),"checks":checks}
if __name__=="__main__":print(json.dumps(main(),indent=2))
