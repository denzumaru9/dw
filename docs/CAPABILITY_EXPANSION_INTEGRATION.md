# Capability expansion integration

This integration brings only two additive, deterministic capabilities from the
`tesdw` capability lab into the DW runtime:

- `mechanical_engineering`: a bounded SI calculation set (force, stress,
  kinetic energy, pressure, and power). Results are educational and are not a
  certified engineering design.
- `historical_market_analysis`: descriptive statistics over observations
  supplied by the caller. It has no exchange/network access, trading operation,
  or investment-advice behavior.

Both are bound through the existing Unified Brain registry and invocation path.
They reuse the already-authorized generic `analyze_problem` operation so no new
operation was added to the fail-closed authority allowlist and no authorization
policy was widened.
They introduce no new state owner, external service, model download, optional
package, or paid resource.

The following lab components were not copied because DW already has equivalent
runtime-owned capabilities or because they would introduce unnecessary authority
or dependencies:

- Qwen inference: existing explicit local/provider inference boundary.
- STT/TTS: existing modality-specific media runtime adapters.
- LangGraph orchestration: existing Brain, ObjectiveEngine, TaskLedger,
  workflow, checkpoint, and recovery composition.
- Mem0/Graphiti: existing consent-aware knowledge store, engineering journal,
  ledger, and recovery; a second memory database would violate state ownership.
- OpenHands: DW already has confined execution and native engineering paths;
  adding a separate agent executor needs a distinct sandbox/security acceptance.
- Networking: existing authenticated DW gateway research path; no generic
  arbitrary-host client is added.
- Social APIs/MCP: requires separate OAuth, credential, scope, and publishing
  authorization design.
- Bandit: DW already has static analysis and quality validation; no duplicate
  security scanner dependency is added.
- Market analysis remains strictly historical/read-only; no crypto exchange,
  wallet, trading, or order execution is included.

Validation: `tests/test_capability_expansion_runtime.py` checks direct
calculation behavior and both Unified Brain operation bindings.
