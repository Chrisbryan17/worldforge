# Deployment boundaries and held-out tests

Use one world database per isolated evaluation run. Only give the agent runtime engine/API code, the selected world specification, prepared database and public task JSON. Keep compiler and reference/goal generator, independent verifier, trusted contract and verification artifacts outside the agent sandbox. The `/api/export` output is untrusted, even if it contains a self-consistent hash chain. The evaluator anchors its original prefix and recomputes economic state; hash chains are not signatures.

The demonstration API binds 127.0.0.1. A trusted harness should route tool calls into an isolated process or container with CPU, RAM, disk, wall time and network limits. Grant only the synthetic world service, not a shell with access to verifier files. The API's tenant checks are application-level protection, not OS process isolation against hostile agents. Do not publicly expose unprotected developer API ports.

The source is evaluation-only. No third-party tools need account access. All operations create invented records, prices and balances. Model calibration should be conducted separately with preregistered held-out seeds, fixed tool budgets, a no-op and one or more non-learning controls, actual model versions and invocation receipts, repeated seeds, independent replay and a separately reported confidence interval.

To scale: schema-specific domain adapters, multiple collaborating agents with disjoint permissions, clock and outbox adversarial scheduling, real client retry policies, and property-based task generation can be added without coupling to a particular LLM provider. Those extensions are design directions, not already demonstrated results.
