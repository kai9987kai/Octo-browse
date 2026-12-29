# Desktop follow-up for mixed scripts

The initial change helped ordinary prose. Mixed-script passages took
154.0–164.8 ms p95 for the deterministic ranker. A subsequent exploratory
microbenchmark suggested that repeated tokenization, independent cue
scans and a slow path for dates contribute to this gap.

This second, post-study engineering check uses the unchanged 40-pair
protocol from [the first decision](serving-first.md). It reuses the same
benchmark script, cases, execution order, reference and engineering gates.
Keep the original slow results and the first optimization in the record.

In addition, require a lower median paired time on mixed-script ranking
for both deterministic runs and the native model, and agreement with all
new boundary, date and Unicode cases in all four local test environments.
A 100 ms p95 target still applies to rank-only times. Report every miss.
No threshold, weight, learning rule, official split or grading metric
changes. These timings are for this host, including x64 emulation.

The second implementation uses the same static generation approach with
additional word-boundary and prefix checks. Publication, tagging and
promotion of research models remain separate decisions.
