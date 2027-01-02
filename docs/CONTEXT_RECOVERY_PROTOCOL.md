# Context Recovery Protocol

**Status:** Runtime checkpoint integration implemented; full operational acceptance remains pending  
**Scope:** DW engineering sessions, autonomous runs, and interrupted work recovery  
**Normative rule:** A recovery decision must be based on current repository evidence, not conversational recollection alone.

## 1. Purpose

Context Recovery Protocol (CRP) prevents loss of engineering continuity when a chat session, agent process, runner, or execution environment is interrupted; when relevant conversation history is no longer in the active context; or when a new operator must resume existing work.

CRP preserves the state needed to continue work safely. It does not attempt to preserve every conversation message, replace source control, or treat an AI-generated summary as authoritative.

## 2. Core invariants

1. **Repository first:** Current repository state, commit history, tests, and explicit owner decisions outrank stale summaries.
2. **No guessing:** Unknown, stale, conflicting, or unverified facts must be labelled as such.
3. **Recover before acting:** An agent must complete the recovery procedure before implementation, merge, deployment, or other consequential work.
4. **Evidence-linked state:** Claims about implementation and acceptance must point to commits, PRs, test runs, artifacts, or owner decisions.
5. **Append history, do not rewrite it:** Checkpoint updates preserve prior checkpoints or an audit trail.
6. **Least privilege:** Recovery must never grant new permissions or bypass existing authorization boundaries.
7. **Secrets excluded:** Checkpoints must not contain credentials, tokens, private keys, session cookies, or other secrets.
8. **Explicit acceptance:** A completed implementation is not automatically an accepted roadmap phase.

## 3. Checkpoint contents

Each checkpoint records the following fields:

| Field | Required content |
|---|---|
| Project identity | Repository, project name, purpose, and default branch |
| Roadmap state | Active phase/subphase and source file that defines it |
| Implementation state | Completed, partial, blocked, and not-started work |
| Integration state | Contracts and modules connected; remaining integration gaps |
| Git state | Current base commit, working branch, relevant PRs and head commits |
| Validation evidence | Exact commands/workflows, run IDs, results, and timestamps |
| Acceptance state | Accepted phases and pending owner acceptance, with evidence |
| Decisions | Explicit owner-approved decisions and their scope |
| Boundaries | Actions requiring separate approval; prohibited changes |
| Next action | One concrete next task, prerequisites, and expected evidence |
| Unknowns | Unverified facts, conflicts, and missing evidence |
| Updated metadata | UTC timestamp, checkpoint format version, and author/agent |

Do not store full chat transcripts by default. Store concise decisions and durable engineering facts with references to their original evidence.

## 4. Suggested checkpoint document

The initial implementation may use Markdown so humans can inspect and edit it easily. A machine-readable companion can be added later if automation requires it.

Suggested location: `docs/checkpoints/ACTIVE.md`  
Suggested history location: `docs/checkpoints/archive/`

Example structure:

```yaml
checkpoint_version: 1
project:
  name: DW
  repository: denzumaru9/dw
  default_branch: main
  purpose: Deterministic engineering worker
roadmap:
  authority: roadmap_execution.json
  active_phase: null
  accepted_phases: []
  status: needs_repository_verification
git:
  base_commit: null
  working_branch: null
  pull_requests: []
implementation:
  completed: []
  partial: []
  blocked: []
integration:
  completed: []
  gaps: []
validation:
  - command_or_workflow: null
    run_id: null
    commit: null
    result: unknown
    timestamp_utc: null
acceptance:
  pending_owner_decisions: []
decisions: []
boundaries:
  separate_approval_required: []
  prohibited: []
next_action:
  description: Verify repository and roadmap state before resuming
  prerequisites: []
  expected_evidence: []
unknowns: []
metadata:
  updated_at_utc: null
  author: null
```

The example is a schema illustration, not a statement of DW's current roadmap or repository status. Populate values only after inspecting current sources.

## 5. Recovery procedure

Run these steps in order whenever work resumes after a context interruption, a new session, or an uncertain handoff.

### Step 1 — Locate the latest checkpoint

- Read the active checkpoint and the latest archived checkpoint.
- Record its timestamp and referenced base commit.
- Treat it as a navigation aid, not as proof that its facts remain current.

### Step 2 — Inspect the repository

- Confirm repository identity and default branch.
- Read the current branch and HEAD commit.
- Inspect uncommitted changes when a local workspace is available.
- Inspect open PRs and their head/base commits relevant to the task.
- Check whether the checkpoint's referenced commits still belong to the current history.

### Step 3 — Reconcile roadmap state

- Read the authoritative roadmap execution file and relevant roadmap documents.
- Preserve active phase, authorization queue, and acceptance metadata unless an explicit owner decision or valid repository change authorizes an update.
- Do not infer phase acceptance from merged code or green CI alone.

### Step 4 — Reconcile validation evidence

- Check the latest relevant workflow runs for the exact commit under consideration.
- Distinguish queued, in-progress, failed, cancelled, skipped, and successful results.
- Inspect test output for failures and warnings that affect the task.
- A successful run on an older commit does not validate newer changes.

### Step 5 — Resolve conflicts

Use this precedence order:

1. Explicit, latest owner decision within its stated scope.
2. Actual current repository and runtime state.
3. Authoritative roadmap and policy files in the repository.
4. Current validation and acceptance evidence.
5. Latest checkpoint.
6. Conversation summaries or recollection.

If two high-priority sources conflict and the conflict changes permissions, security, acceptance, deployment, or destructive behavior, stop and request owner clarification.

### Step 6 — Produce a recovery summary

Before implementation, prepare a concise internal or user-visible summary containing:
- verified current state and commit;
- relevant roadmap state;
- evidence that passed and failed;
- differences from the checkpoint;
- unresolved questions or risks;
- the next safe action.

Do not repeat already verified facts as assumptions. Mark anything not checked as unverified.

### Step 7 — Resume and checkpoint

- Continue only from the reconciled state.
- Update the checkpoint after a meaningful implementation/validation milestone, before a handoff, and before ending a long-running task.
- Link each update to the resulting commit, PR, or workflow evidence.
- Preserve the previous checkpoint in the archive or version history.

## 6. Checkpoint lifecycle

A checkpoint should be created or refreshed:

- after a roadmap phase or sub-phase milestone;
- after a PR is opened, updated, merged, or closed;
- after acceptance or a material validation result;
- after a runtime, provider, or architecture decision;
- before a session or autonomous run is handed off;
- after recovery discovers that the previous checkpoint is stale or contradictory.

Avoid writing a checkpoint after every minor command. Checkpoints should capture durable state, not operational noise.

## 7. Security and authorization

CRP is a continuity mechanism, not an authorization mechanism.

- Never put secrets or personal credentials in checkpoint files, logs, prompts, or examples.
- Record only the name and scope of a secret reference, never its value.
- Do not broaden repository permissions, workflow permissions, token scopes, or runtime privileges during recovery.
- Critical security, authentication, authorization, privilege, CI privilege, production/deployment, destructive-operation, and paid-infrastructure changes require separate explicit owner approval where project policy requires it.
- If a checkpoint appears to authorize an action that current policy or a newer owner instruction disallows, follow the newer and stricter instruction.
- Do not use recovered context to bypass normal validation, acceptance, or approval gates.

## 8. Integration plan

This document defines the protocol. It does not claim that an automated checkpoint writer or recovery engine already exists.

Implementation status:

1. **Documentation baseline:** Complete. This protocol is linked from the repository README.
2. **Machine-readable schema and validation:** Complete. The versioned checkpoint API validates required sections, rejects credential-like keys and unsafe paths, enforces private checkpoint directories/files, and preserves previous checkpoint bytes in a private archive.
3. **Repository integration:** Implemented. Runtime snapshots are built from freshly observed Git state, roadmap execution metadata, and task-ledger status. Raw task/request text and credentials are not copied into checkpoints.
4. **Recovery integration:** Implemented in the Runtime startup recovery path and the bounded Runtime/roadmap task lifecycles. Recovery compares commit, branch, working-tree cleanliness, and active roadmap phase. Stale running tasks remain failed/blocked and are never automatically replayed.
5. **Operational acceptance:** Pending. The exact merged commit must pass full regression, lifecycle integration tests, and acceptance for clean resume, stale checkpoint, missing checkpoint, changed HEAD/branch/worktree, interrupted task handling, and secret exclusion. Conflict resolution against newer owner decisions remains a separately tracked acceptance case.

The implementation uses the existing Runtime, TaskLedger, roadmap dispatcher, and checkpoint store; it does not introduce a second task or memory owner. It does not change roadmap execution or acceptance metadata, grant permissions, or authorize automatic task replay.

## 9. Acceptance criteria

The protocol implementation is acceptable only when tests demonstrate that:

- a fresh checkpoint can be created from verified repository evidence;
- a stale checkpoint is detected when HEAD or PR state has changed;
- missing evidence remains explicitly unknown rather than being guessed;
- a newer owner decision supersedes an older conflicting checkpoint within its scope;
- roadmap active/accepted state is preserved unless explicitly authorized to change;
- failed or in-progress CI is never represented as passed;
- secrets are excluded or redacted from generated checkpoints;
- recovery produces a concrete, evidence-linked next action;
- a resumed task cannot bypass existing authorization and acceptance gates;
- checkpoint creation and recovery are integrated into the actual DW execution lifecycle, not merely tested as isolated utilities.

## 10. Operational rule

**If context is incomplete, stop before making consequential changes. Recover the checkpoint, verify the repository, reconcile the roadmap and tests, then continue.**

A missing checkpoint is a recoverable condition: reconstruct state from the repository and evidence, clearly label unknowns, and create a new checkpoint only after verification.
