# WorldForge

**A procedural, stateful business-world compiler and independent semantic evaluation engine.**

SalonGym demonstrated a single business. WorldForge generalizes it into a configurable multi-system company with an order-to-cash cycle, procure-to-pay cycle, inventory reservations, CRM projection, service scheduling, and an asynchronous integration outbox. Agents work through business-shaped tools and get judged against independently replayed transactions and intended world state, rather than matching response wording.

![Measured evidence viewer](artifacts/worldforge-desktop.png)

## Core architecture

- Six declarative verticals: salon, florist, commercial HVAC service, commerce, creative agency, catering. Each has independently generated fictional staff, clients, price catalogue, stock and daily demand.
- Generate a new business from vertical, seed and day horizon; 90-day experiments are included, maximum 119-day plan plus task extension to day 120.
- Tenant-bound SQLite write transactions: version compare-and-swap, idempotent request ID, event hash chaining, reservation availability, staff capacity, accounts receivable/payable and balanced monetary events.
- Separate query surfaces for CRM, operations, inventory, procurement, accounting, scheduling, integration, customers and staff. The actual agent API supports pagination and exact record queries. It never exposes grading or trusted fault tools.
- Inject controlled lost integration messages and stale CRM projections inside the trusted fixture compiler. The agent must reconcile them without changing source records or posting money.
- Semantic goal verifier compares intended business state and independently reconstructed accounting, distinguishes unrelated side effects, and allows valid alternative payment splits and independent task ordering.
- Procedural tasks are generated on demand from seeds instead of hand-authoring one fixture per case. Future blind use must keep private seed selection, task contracts and evaluator outside agent access.


## Verified results (local synthetic runs)

| Evidence | Result |
|---|---:|
| Independently audited and exactly replayed 90-day worlds | 12 across 6 verticals |
| Total simulated business days | 1,080 |
| Committed world events | 58,391 |
| Customer orders | 9,360 |
| Double-entry ledger lines | 57,362 |
| Individual independent world audit checks | 195,971 |
| Procedurally generated reference tasks | 192/192 |
| Tested alternate solutions accepted | 72/72 |
| Adversarial and no-op controls rejected | 1,344/1,344 |
| Benchmark checks passed | 1,691/1,691 |
| Multi-system HTTP integration checks | 18/18 |
| Model scorecard harness checks | 3/3 |
| Rendered trace viewer checks | 10/10 |
| Foundation model calls | 0 |

The individual world-audit check counter is a count of executed checks, not a count of unique tasks. World event, order and ledger counts are summed across the 12 distinct 90-day runs, not their exact replay copies. [Raw benchmark receipt](artifacts/benchmark.json), [API smoke](artifacts/api-smoke.json), [recorded demonstration trace](artifacts/demo-trace.json), [scorecard smoke](artifacts/scorecard-smoke.json), [UI audit](artifacts/ui-audit.json).

## Quick start: live tools

Python 3.11+, standard library:

```sh
python -m worldforge.cli prepare hvac cross_system --seed 817 --agent-dir ./agent-run --verifier-dir ./trusted-run
python -m worldforge.api --db agent-run/world.sqlite --public agent-run/task.json
```

Prepare separate non-nested agent and evaluator directories. Run agent API on loopback port 8766 (no public production service). Query:

```sh
curl -fsS http://127.0.0.1:8766/api/task
curl -fsS http://127.0.0.1:8766/api/tools
curl -fsS 'http://127.0.0.1:8766/api/state?tenant=hvac-817&system=operations&id=target-order'
```

POST to `/api/action` with `tenant`, `kind`, `args`, a unique `request`, and actual current `version`. The tool API is JSON, not a claim of compatibility with a specific proprietary RL platform.

After the run export the result:

```sh
curl -fsS http://127.0.0.1:8766/api/export > result.json
python -m worldforge.cli grade --contract trusted-run/contract.json --result result.json
```

Evaluator executes no candidate program. It consumes a state/event export, independently replays it and compares it with a private target state and scoped operation budget.

## Reproduce evidence

```sh
python -m worldforge.bench artifacts/benchmark.json
PYTHONPATH=. python tests/api_smoke.py
python -m worldforge.demo_trace
python web/build.py
```

Open `web/index.html` to browse measured world summaries and step through one actual recorded multi-system recovery trace. The evidence UI uses real JSON receipts; it is a trace viewer, not a live-agent demo. For agent interaction use the local HTTP API above. Optional browser QA is `PYTHONPATH=. python tests/browser_cdp.py /path/to/chromium artifacts` with installed websocket-client.

For external submissions, `python -m worldforge.scorecard --label LABEL --contracts /trusted/contracts --results /submitted/results --output report.json` calculates scores by vertical with Wilson intervals and penalizes missing tasks. The caller label is not identity verification.

See [independent verifier architecture](docs/ARCHITECTURE.md) and [evaluation and security boundaries](docs/DEPLOYMENT.md). All examples are synthetic. This is an independent evaluation-only source-available portfolio project, not affiliated with Mercor, a client, or an actual enterprise system. No model pass rate or leaderboard position claimed.
