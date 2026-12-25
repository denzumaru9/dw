# DW Capability Acceptance

## Purpose

This suite measures what the DW runtime itself can demonstrably do, while
keeping model-generated language reasoning separate. It is not a benchmark of
Qwen or another named model, and a passing result does not mean DW has
independent general intelligence.

## Evidence classes

- **DW-native:** deterministic behavior implemented by DW code, such as
  dependency planning, consent-gated memory, durable task state, bounded
  recovery decisions, and conservative task-intake parsing.
- **Model-assisted:** a response produced after DW assembles context and calls
  its configured local inference adapter. The model supplies the language
  generation and open-ended reasoning in this path.
- **Not yet proven:** a capability for which no meaningful acceptance evidence
  exists. In particular, independent open-ended natural-language reasoning,
  novel problem decomposition without model assistance, semantic contradiction
  detection in arbitrary prose, and autonomous self-correction of DW's own
  reasoning are not established by these suites.

## Acceptance coverage

Run both suites:

```bash
python -m unittest discover -s tests -p 'test_dw_capability_acceptance.py' -v
python -m unittest discover -s tests -p 'test_dw_native_intake_acceptance.py' -v
```

The capability suite covers:

1. Dependency-aware task ordering and cycle detection (DW-native).
2. Structured problem decomposition, prerequisite ordering, and inspectable
   decision reasons (DW-native).
3. Detection of explicitly declared requirement conflicts (DW-native); semantic
   contradiction detection in arbitrary natural-language descriptions remains
   unproven.
4. Owner-consented knowledge persistence across Runtime recreation and
   physical deletion (DW-native).
5. Refusal to store knowledge without explicit consent (DW-native).
6. Task-ledger retry, completion, and evidence persistence across instances
   (DW-native).
7. Bounded recovery classification and protected-work escalation (DW-native).
8. Conversation history and retrieved-knowledge context assembly using a
   deterministic test inference double (model-assisted boundary only).

The native-intake suite separately covers:

1. Explicit Indonesian implementation requests and target-path extraction.
2. Read-only review/explanation requests remaining non-writing.
3. Ambiguous target mentions remaining non-writing.
4. Negated implementation requests not granting write permission.
5. Preservation of explicit acceptance language.
6. Rejection of parent-directory traversal in target paths.

These intake tests validate a small, deterministic rule-based boundary. They
are not evidence of general semantic understanding or autonomous reasoning.

## Interpretation

Green suites mean these bounded native mechanisms behave as specified. They
do **not** mean the system independently understands arbitrary language,
reasons like a human, or can solve any new task. The conversation test
intentionally uses a test double and never grades its answer as DW-native
intelligence.

Live local-model conversation testing must be reported separately and labeled
**model-assisted**. Any future native reasoning component needs its own
explicit algorithm, inputs/outputs, falsifiable acceptance cases, and evidence
that it—not the language model—produced the decision.
