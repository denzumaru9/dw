# DW-native review-only patch proposals

`dw_engine/native_patch.py` provides a bounded IEC-6 patch proposal primitive.

## Contract

- Accepts exactly one normalized repository-relative file path and caller-supplied original/proposed UTF-8 text.
- Requires the SHA-256 of the original text to match an explicit expected precondition; stale content is rejected.
- Rejects absolute paths, Windows drive/backslash paths, traversal components, NUL bytes, oversized content, and no-op changes.
- Emits a unified diff for one named file only.
- Reapplies the diff to the supplied original text entirely in memory and requires byte-for-byte-equivalent UTF-8 text output.
- Parses proposed Python source for syntax validity; this is parsing only, not execution or semantic verification.
- Returns a review-only proposal. It does not read repository files, write files, apply patches to the working tree, execute generated code, access the network, or call a model.

## Limits

This is not yet a repository-aware patcher. The caller must obtain the base content and expected hash from a trusted snapshot. It does not resolve merge conflicts, inspect symbols, validate multi-file consistency, run tests, or guarantee semantic correctness. A valid diff is only a structurally applicable candidate and must pass separate review and verification before any application.
