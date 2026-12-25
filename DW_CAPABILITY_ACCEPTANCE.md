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

## Paired DW-native vs Qwen benchmark

The frozen paired task set is `benchmarks/dw_native_qwen_v2.json`. Both
tracks are scored against the same twelve task IDs, prompts, statements, and
expected criteria. In addition to conservative task intake and structured
planning, five cases test extraction of explicit English/Indonesian dependency
and conflict statements. DW-native receives task IDs and unparsed statements,
not precomputed text relations. Unknown or ambiguous statements remain
unparsed; they are never silently converted into dependencies or conflicts.

The text parser supports a deliberately small set of explicit relation forms
such as "test depends on build", "build must happen before test", "test
bergantung pada build", and "offline bertentangan dengan cloud". This is
bounded rule-based extraction, not general semantic interpretation. The
benchmark separately records the unparsed statements so conservative refusal
is visible rather than counted as a guessed answer.

Run the native benchmark acceptance suite with:

```bash
python -m unittest discover -s tests -p 'test_dw_paired_benchmark_acceptance.py' -v
```

Attribution rules:

- **DW-native:** `model_calls=false` and `network_access=false` are mandatory;
  the tests invoke DW's deterministic parser and structured problem-analysis
  algorithms directly.
- **Qwen-only:** `model_calls=true` and a non-empty `config.model_id` are
  mandatory. The model identity, commit, suite hash, environment, and evidence
  reference must accompany each completed run.
- **Hybrid:** must be labeled separately and cannot be counted as native.
- A paired comparison is valid only when both result sets cover the exact same
  frozen task IDs. The suite hash changes if a prompt or scoring rubric changes.

The benchmark acceptance tests use synthetic Qwen rows only to verify
comparison arithmetic and metadata validation; **they are not performance
results**. Real local paired evidence for v2 completed on commit
`95dc99d7f8dd8f2509aeea78c9eee918bab8cad8` (Actions run
`51787676047`): DW-native scored **12/12**, while local
`qwen2.5-coder:1.5b-instruct-q5_0` scored **2/12**. The five text-relation
cases scored DW-native **5/5** and Qwen **2/5**; the paired result was 10 DW
wins, 2 ties, and 0 Qwen wins. Qwen made twelve loopback-only model calls;
external network access was disabled. These results apply only to this frozen
suite and model configuration. They do not establish arbitrary free-form
semantic reasoning, unrestricted problem decomposition, or general
intelligence.


## Held-out natural-language challenge v3

`benchmarks/dw_native_qwen_heldout_v3.json` is a separate eight-case challenge whose English relation phrases were not used in v2. It covers indirect prerequisite wording, temporal sequencing, blocking conditions, conditional release, an exclusion/conflict statement, and one genuinely ambiguous coordination statement. The expected relations are held only in the scoring rubric; they are not inserted into DW's native requirement inputs.

The paired runner accepts `DW_PAIRED_BENCHMARK_SUITE` so the same local-only Qwen adapter and scoring code can execute v2 and v3 without changing the implementation. The local-inference workflow runs both suites against the same commit and uploads separate evidence files. DW-native is expected to leave unsupported phrases unparsed; those are scored as misses when the rubric requires a semantic relation. This makes the capability gap visible instead of granting credit for safe refusal.

The native acceptance test verifies that the seven novel relations are not fabricated and remain explicitly unparsed, while the ambiguous statement remains unparsed as well. This is a fail-closed safety result, not a claim that DW understands those seven paraphrases. The paired v3 result must be reported independently from v2; neither score establishes general intelligence or broad language understanding.

## Inspectable DW self-model

DW exposes a read-only `self_awareness.describe_self` Brain capability and
`Runtime.describe_self()`. The report is assembled from the canonical identity
contract and the Brain's registered capability descriptors. It distinguishes
DW-native operations from model-assisted conversation/inference, reports
authority boundaries, and states known limitations. This is operational
introspection, not evidence of subjective experience or human-like
consciousness. A registered capability is not proof that it is available or
successful in every runtime.

## Native coding acceptance

`tests/test_dw_self_model_and_coding_acceptance.py` validates the bounded
typed-IR Python synthesizer with arithmetic, collection aggregation, conditional
logic, execution checks, and rejection of unapproved calls/identifiers. This
proves constrained code generation from a structured IR; it does not yet prove
that DW can translate arbitrary natural-language coding requests into correct
programs without model assistance.

## Fresh held-out natural-language v4

`benchmarks/dw_native_qwen_heldout_v4.json` adds seven fresh cases for wait
conditions, gating, negative sequencing, finalized-contract sequencing,
post-migration release, Indonesian incompatibility, and ambiguity. The same
suite is run through DW-native and the configured local Qwen comparator. Only
explicit relations receive credit; the ambiguous statement must remain
unparsed. Report v4 separately from v2/v3 and do not aggregate their scores.
