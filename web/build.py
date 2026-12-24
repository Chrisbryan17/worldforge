"""Build the static evidence viewer directly from measured JSON artifacts."""
from pathlib import Path
import json
p=Path(__file__).resolve().parents[1]
r=json.loads((p/"artifacts/benchmark.json").read_text());t=json.loads((p/"artifacts/demo-trace.json").read_text())
keys=("world_count","simulated_days","total_world_events","total_world_orders","reference_passed","valid_alternate_passed","negative_rejected","model_runs","passed","check_count","worlds")
data={"report":{k:r[k] for k in keys},"trace":t}
(p/"web/data.js").write_text("window.WF_DATA="+json.dumps(data,separators=(",",":"),ensure_ascii=True)+";\n")
