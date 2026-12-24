"""Tenant-bound local JSON interface. Distinct views represent system boundaries."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
from .engine import World,Reject,SCHEMAS
from threading import RLock
import argparse,json,sqlite3
from pathlib import Path
SYSTEMS={"crm":"projection","operations":"orders","stock":"products","procurement":"pos","accounting":"ledger","scheduling":"tasks","integration":"outbox","customers":"customers","staff":"staff"}
def handler(world,public):
 tenant=public["tenant"]
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def send(self,obj,status=200):
   b=json.dumps(obj,allow_nan=False).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
  def do_GET(self):
   p=urlsplit(self.path);q=parse_qs(p.query)
   if p.path=="/health":return self.send({"ok":True,"synthetic":True})
   if p.path=="/api/task":return self.send(public)
   if p.path=="/api/tools":return self.send({"write_tools":SCHEMAS,"read_systems":list(SYSTEMS),"tenant":tenant,"request_schema":{"tenant":"exact task tenant","kind":"tool name","args":"object","request":"unique key","version":"optional expected version"}})
   if p.path=="/api/export":return self.send(world.export())
   if p.path=="/api/state":
    try:
     if q.get("tenant",[None])!=[tenant]:return self.send({"error":"tenant mismatch"},403)
     system=q.get("system",[""])[0];t=SYSTEMS.get(system)
     if not t:return self.send({"error":"unknown system"},404)
     lim=int(q.get("limit",["100"])[0]);off=int(q.get("offset",["0"])[0])
     if not 1<=lim<=250 or off<0 or off>100000:return self.send({"error":"invalid pagination"},400)
     identity=q.get("id",[None])[0]
     keys={"projection":"order_id","tasks":"order_id","ledger":"ref"}
     with world.lock:
      if identity is None:
       total=world.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
       rows=[dict(r) for r in world.db.execute(f"SELECT * FROM {t} ORDER BY rowid LIMIT ? OFFSET ?",(lim,off))]
      else:
       key=keys.get(t,"id");total=world.db.execute(f"SELECT count(*) FROM {t} WHERE {key}=?",(identity,)).fetchone()[0]
       rows=[dict(r) for r in world.db.execute(f"SELECT * FROM {t} WHERE {key}=? ORDER BY rowid LIMIT ? OFFSET ?",(identity,lim,off))]
      version=world.db.execute("SELECT count(*) FROM events").fetchone()[0]
      return self.send({"system":system,"version":version,"total":total,"rows":rows,"next_offset":off+lim if off+lim<total else None})
    except (ValueError,TypeError):return self.send({"error":"bad query"},400)
   return self.send({"error":"not found"},404)
  def do_POST(self):
   if self.path!="/api/action":return self.send({"error":"not found"},404)
   try:
    n=int(self.headers.get("Content-Length","0"))
    if not 0<n<=32768 or self.headers.get_content_type()!="application/json":raise Reject("bounded JSON required")
    def strict(pairs):
     d={}
     for k,v in pairs:
      if k in d:raise Reject("duplicate JSON key")
      d[k]=v
     return d
    b=json.loads(self.rfile.read(n),object_pairs_hook=strict,parse_constant=lambda _:(_ for _ in ()).throw(Reject("bad JSON constant")))
    if type(b) is not dict or set(b)-{"tenant","kind","args","request","version"} or not {"tenant","kind","args","request"}<=set(b):raise Reject("invalid schema")
    if b["tenant"]!=tenant:return self.send({"error":"tenant mismatch"},403)
    return self.send(world.run(b["tenant"],b["kind"],b["args"],b["request"],b.get("version")))
   except (Reject,ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError) as e:return self.send({"error":str(e)[:180]},409)
 return Handler
def main():
 p=argparse.ArgumentParser();p.add_argument("--db",required=True);p.add_argument("--public",required=True);p.add_argument("--port",type=int,default=8766);args=p.parse_args()
 if not Path(args.db).is_file():p.error("prepare database first")
 t=json.loads(Path(args.public).read_text());w=World(args.db)
 if w.meta("tenant")!=t["tenant"]:p.error("wrong world")
 s=ThreadingHTTPServer(("127.0.0.1",args.port),handler(w,t));print(f"WorldForge tools: http://127.0.0.1:{args.port}",flush=True)
 try:s.serve_forever()
 except KeyboardInterrupt:pass
 finally:s.server_close();w.close()
if __name__=="__main__":main()
