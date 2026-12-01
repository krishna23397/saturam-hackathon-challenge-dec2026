# CH05 - Intermediate Product Findings

## Measured results

| Configuration | Recall@5 | MRR@5 | Average latency |
|---|---:|---:|---:|
| A0 Naive RAG | 76.25% | 0.7258 | 79.9 ms |
| A1 Structure-aware | 76.25% | 0.7300 | 57.9 ms |
| A2 Catalog indexing | 90.00% | 0.9000 | 42.7 ms |
| A3 Hybrid retrieval | 95.00% | 0.9125 | 47.0 ms |
| A4 Cross-encoder | 91.25% | 0.8875 | 456.8 ms |

## Product decisions

PD-01: Knowledge coverage is a primary quality driver.
Catalog indexing improved overall recall by 13.75
percentage points.

PD-02: Hybrid retrieval improved recall by another
5 percentage points.

PD-03: Cross-encoder reranking reduced recall by
3.75 percentage points and increased latency by
approximately 9.72 times relative to A3.

PD-04: Preserve reranking as a configurable capability.
Evaluate it again after context-aware query rewriting.

## Observed regressions

- G32: Recall decreased from 1.0 to 0.5.
- G37: Recall decreased from 1.0 to 0.0.
- G38: Relevant evidence remains missing.
- G40: Relevant evidence remains missing.

## Limitations

- Source-derived 40-question benchmark.
- No independent human validation yet.
- A0 includes cold initialization.
- A1-A4 exclude warm-up.
- Retrieval metrics do not establish answer faithfulness.
- Root-cause hypotheses require trace inspection.
- No external LLM inference calls in A0-A4.
