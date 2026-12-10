# 07 Research evaluation: design

| ID | Decision | Why |
|---|---|---|
| D7-1 | One metrics function (`research/metrics.py`) used by eval, compare and the experiments | Same denominators everywhere; no per-experiment scoring drift |
| D7-2 | Strategies differ only in `MatchSettings.strategy`, passed through `run_pipeline(match_strategy=...)` | Fair comparison: identical data, settings and downstream code |
| D7-3 | Model strategy offline = "not measured" | The fallback path is the exact strategy; reporting it as "model" would be a fabricated result (GR01) |
| D7-4 | Labelling sample drawn with `random.Random(seed)` over the deduction ids from deductions.csv | Blind: the sample cannot depend on the labels |
| D7-5 | Label scorer rejects rows without labeller and timestamp, and files with a `generated` marker | Requirement: actual human labels only |
| D7-6 | Per-stage timing recorded by the runner (`PipelineRun.timings`) | Tracing-driven optimisation needs measured hotspots first (GR07: baseline before optimising) |
| D7-7 | Injection experiment writes a modified copy under `/tmp` or `runs/`, never touches seed data | Seed data is never edited by hand |
| D7-8 | Decision note rendered from JSON | Only measured numbers can appear |
