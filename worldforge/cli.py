"""Generate isolated agent and evaluator bundles with novel chosen seeds."""
import argparse,json,os
from pathlib import Path
from .engine import World,canon
def main():
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest="command",required=True)
 q=sub.add_parser("prepare");q.add_argument("vertical");q.add_argument("family");q.add_argument("--seed",required=True,type=int);q.add_argument("--agent-dir",required=True);q.add_argument("--verifier-dir",required=True)
 q=sub.add_parser("grade");q.add_argument("--contract",required=True);q.add_argument("--result",required=True)
 a=p.parse_args()
 if a.command=="prepare":
    from .tasks import compile_task
    pub,contract,w,_=compile_task(a.vertical,a.family,a.seed)
    agent,verify=Path(a.agent_dir).resolve(),Path(a.verifier_dir).resolve()
    if agent==verify or agent in verify.parents or verify in agent.parents:raise SystemExit("separate non-nested runtimes required")
    for folder in (agent,verify):folder.mkdir(mode=0o700,parents=True,exist_ok=False);os.chmod(folder,0o700)
    dst=World(agent/"world.sqlite");w.db.backup(dst.db);dst.close();w.close()
    (agent/"task.json").write_text(canon(pub)+"\n");(verify/"contract.json").write_text(canon(contract)+"\n");os.chmod(verify/"contract.json",0o600)
    print(json.dumps(pub,indent=2))
 else:
    from .grade import grade
    r=grade(json.loads(Path(a.contract).read_text()),json.loads(Path(a.result).read_text()));print(json.dumps(r,indent=2));raise SystemExit(0 if r["reward"] else 1)
if __name__=="__main__":main()
