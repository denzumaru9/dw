# Phase 1.C — Local Neural Embedding Backend

## Decision

DW now has an optional local neural embedding backend for cross-session memory reranking:

- Model: `intfloat/multilingual-e5-small`.
- Runtime: FastEmbed with ONNX Runtime on CPU; no hosted inference endpoint.
- Vector size: 384 dimensions; model card lists 94 languages and MIT licensing.
- Intended role: semantic candidate ranking only. Existing owner/session filters, completed-turn pairing, deduplication, freshness, conflict handling, provenance, and deterministic fallback remain authoritative.

The backend is optional and is not installed by the base `requirements.txt`. See the [model card](https://huggingface.co/intfloat/multilingual-e5-small) and [FastEmbed documentation](https://qdrant.tech/documentation/embeddings/fastembed/).

## Explicit setup

Model preparation is an operator-initiated online action. DW runtime itself never downloads model files.

```bash
python -m pip install -r requirements-embeddings.txt
export DW_SEMANTIC_EMBEDDING_CACHE="$HOME/.cache/dw/fastembed"
python -c 'from fastembed import TextEmbedding; import os; TextEmbedding(model_name="intfloat/multilingual-e5-small", cache_dir=os.path.expanduser(os.environ["DW_SEMANTIC_EMBEDDING_CACHE"]), local_files_only=False)'
```

After the cache has been populated and verified, enable it explicitly. The model instance is cached within a process so repeated retrieval calls in that process do not reload it:

```bash
export DW_SEMANTIC_EMBEDDINGS_ENABLED=true
export DW_SEMANTIC_EMBEDDING_THREADS=2
```

To return to the deterministic-only path:

```bash
unset DW_SEMANTIC_EMBEDDINGS_ENABLED
```

The runtime constructs FastEmbed with `local_files_only=True`. A missing package, missing model cache, invalid vector, or inference error falls back to the deterministic lexical/concept/subword scorer; it does not initiate a download, contact a hosted model provider, or fail the Terminal reply.

## Integration and boundaries

The optional scorer is called by the existing `_retrieve_cross_session_memory()` function in `dw_engine/terminal_runner.py`. It uses E5 query/passage embedding modes, then blends neural similarity with the existing deterministic score and freshness. The model is not a generator and does not write, summarize, or authorize memory. It does not change the D1/mailbox storage contract or create a second memory owner.

## Reproducible retrieval benchmark

A fixed, versioned Indonesian/English fixture is stored at `tests/fixtures/phase1c_retrieval_corpus.json`. It contains eight queries and labelled candidate documents. Run the deterministic baseline without installing the optional dependency:

```bash
python scripts/benchmark_phase1c_retrieval.py --mode deterministic
```

After installing the optional package and populating the model cache, compare both modes:

```bash
python scripts/benchmark_phase1c_retrieval.py --mode both --cache-dir "$DW_SEMANTIC_EMBEDDING_CACHE" --threads 2
```

The report includes macro precision@3, recall@3, MRR, nDCG@3, irrelevant share@3, per-query latency, first-query warmup, CPU time, neural cold-load time, and peak process RSS. The script uses `local_files_only=True`; it fails if the cache is not ready and never downloads model files. This fixture is a small regression corpus, not a representative production benchmark. Expand and freeze it with owner-approved real-world anonymized examples before using its metrics as a completion gate. The current GitHub Actions Terminal runner is one-shot, so its process cache does not persist between separate user requests: neural model cold-load cost may therefore recur on every request. Do not enable neural reranking in the hosted Terminal path until that cold-start cost is measured and accepted or the runtime is made persistent.

## Acceptance still required

Implementation wiring and unit tests do not complete Sub-phase 1.C. Before marking it complete, run the same fixed, versioned Indonesian/English retrieval corpus against deterministic-only and neural-enabled modes and report:

- precision@k, recall@k, MRR and nDCG;
- paraphrase and cross-language retrieval;
- false-positive rate on unrelated queries;
- conflict-group correctness, provenance, owner/session isolation and freshness;
- cold-start model load time, warm query latency, CPU and peak memory (captured by the benchmark script);
- graceful fallback when the package/model cache is absent or corrupt.

Do not promote the neural backend to default until measured quality improves without unacceptable latency or resource cost. No model weights are committed to this repository.
