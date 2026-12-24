# Controlled DW Self-Development

This mode is an experimental, owner-invoked workflow for testing DW against its
own repository. It does not change the normal external-target workflow.

## Invocation

From a clean checkout of the dedicated branch `feat/controlled-self-development-mode-ci`,
with the local model server already running on loopback:

```bash
DW_EXTERNAL_AI_ENABLED=false \
DW_CODING_PROVIDER=local \
DW_LOCAL_MODEL_URL=http://127.0.0.1:11436/v1/chat/completions \
python -m dw_engine.workflow run --root "$PWD" --self-development \
  --task "Describe one bounded engineering improvement to implement"
```

The command requires all of the following:
- the explicit `--self-development` flag;
- canonical Git origin `denzumaru9/dw`;
- the dedicated branch `feat/controlled-self-development-mode-ci`;
- a clean source checkout;
- `DW_EXTERNAL_AI_ENABLED=false`;
- `DW_CODING_PROVIDER=local`;
- a local chat-completions URL on loopback.

## Isolation and output

The trusted runner creates a detached disposable Git worktree at the exact source
commit. DW generates changes only inside that worktree. The runner checks every
changed path against a narrow allowlist, then runs deterministic validation and
the deterministic quality gate. The worktree is removed after the run.

A successful run exports a patch and JSON evidence under the private
`~/.dw/targets/` state directory. It does not apply the patch to the source
checkout, create a source commit, push, open or merge a pull request, or deploy.
The owner must inspect and explicitly decide what happens to the exported patch.

## Initial scope

Allowed targets are existing tracked files under `docs/` and `tests/`, plus
these non-control-plane implementation modules:
- `dw_engine/clarification.py`
- `dw_engine/conversation.py`
- `dw_engine/evolution.py`
- `dw_engine/knowledge.py`
- `dw_engine/reasoning.py`
- `dw_engine/search.py`

The following remain blocked: authentication and authorization, identity,
governance, execution policy, workflow/runner/pipeline controls, secrets and
credentials, dependency manifests and lockfiles, CI workflows, Android,
services, deployment, production configuration, and all unlisted paths.
New files, deletes, renames, and mode changes are not accepted by the generator.

## Acceptance

A run is accepted only if:
1. owner invocation and local-provider constraints pass;
2. all generated paths pass the self-development allowlist;
3. the actual HEAD-relative diff is non-empty;
4. `git diff --check`, Python compilation, and the full standard-library test suite pass;
5. deterministic quality checks pass;
6. the evidence journal verifies.

Independent review is not a mandatory gate for this workflow. A configured
reviewer may still be used by other workflows. Failed, missing, or timed-out
deterministic checks remain blocked.

This mode is not a production capability. It must not be used to alter critical
security boundaries, credentials, CI privileges, production systems, or paid
infrastructure.
