# World generation and verification

The reusable unit is a whole synthetic company, not a task directory:

1. Select a declarative business specification (catalogue, service/stock type, staff and customers, daily demand).
2. Seed the planner to compile a temporally coherent sequence of orders, procurement, fulfillment, invoices, payments, cancellations and periodic refunds. Record multiple exact day-boundary state hashes.
3. Run the transaction engine. It materializes business tables and an asynchronous order-status projection using a transactional outbox.
4. Create a scenario at a seeded day boundary or after a deliberate integration fault. The chosen task contains only a public goal and initial fingerprint. The trusted environment retains the reference goal state and scope.
5. Agent queries the necessary systems and invokes the typed tools, which cannot mutate outside their transactional interface or use the trusted fault injector.
6. An independent evaluator replays submitted actions using independent code and the trusted vertical specification, verifies event linkage, compares materialized entities and accounting conservation, then compares the requested final world state with the goal and checks scope and bounded action count.

The cross-disciplinary analogy is distributed transaction reconciliation and fault injection in reliability engineering. In an evaluation, a correct-looking dashboard is not proof of a correct financial or operational outcome. The authoritative source, downstream projections, pending messages and economic conservation must agree. Lost messages and stale states are expected fixture conditions; the evaluation distinguishes a legitimate faulted world from tampering, and requires repair before reward.

## Semantic equivalence

The comparator ignores incidental message IDs, exact transaction ordering within independent chains and the number of split payments. It compares actual orders, purchase orders, scheduling, products, all reference entities, CRM projection statuses and ledger movements grouped by account/day. The independent replay checks ledger line origin, resulting entity consistency and valid transitions. The contract additionally binds the exact pre-task event prefix, trusted world metadata, allowed operations, permitted entity IDs, and maximum action count. An extra valid operation on another PO fails even when financially balanced.

Tested alternate paths: two valid partial payments instead of one, and reversing independent integration/procurement vs service chains. This is bounded semantic equivalence, not completeness over every possible business strategy. All allowed task effects are exact synthetic contracts without real-world financial advice.

## Explicit nonclaims

No live LLM inferred in the released tests. No authentic ERP or payment vendor integration. No confidential company data. No human-validated occupational realism or difficulty calibration. No hostile-code multi-tenant sandbox certification. The public task generator is inspectable; use unshared seeds and trusted contracts for separate held-out evaluation.
