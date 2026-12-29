# Evaluation details frozen before the first held-out run

Read this with [protocol 1](PROTOCOL.md). This appendix specifies operational
details and retains the original promotion rules. Calibration and development
were completed in isolation. There is one corpus seed and one set of weights.
No test or confirmation outcome was used to select an implementation.

## Retrieval and provenance

* Use the 32 stored paragraph positions for each synthetic query in frozen
  source order. Each selection has eight documents. Assess three questions
  with evidence and one deliberately absent question per family. Exclude the
  absent question only from metrics requiring a relevant answer. Count
  abstention on all four. A content-token match with at least half coverage
  or a literal phrase is the common support rule.
* Use SQuAD 1.1 exactly as selected in the protocol. Each article is one
  captured text, with at most 64 original paragraphs separated by two
  newlines. Keep at most the first 1,600 Unicode characters per paragraph
  and 320 per question. Count cutoff cases, including annotated answers
  that no longer fit. Keep their original labels. A source or question
  rejected by the same input guard incurs zero retrieval credit, with a
  separate rejection count. Retain all eligible families, even if no credit
  is earned. No public answer text, offsets or labels are features.
* B0 calls the existing lexical function. B1 is the fixed transparent score
  in `features.py`. C0 blends 68% B1 with 32% expected grade divided by 3,
  with the second term scaled by the lesser of 1 and twice query coverage.
  C0 uses native packed inference when available, with the stateless packed
  Python oracle as an offline check. If support is insufficient the product
  abstains to B1. Compute logits for all rows in the study so even abstained
  decisions enter the parity totals. The float reference uses the fitted
  float32 parameters with double arithmetic. Compare a separate C0 run with
  the ten provenance inputs set to zero. Never alter the underlying citation.
* Score exponential graded gains at 10. For first rank, reciprocal rank
  and recall, relevant means grade 2 or 3, or the single annotated public
  paragraph. An item beyond the top 10 costs 11 inspections. Record all
  paired gains, ties and losses. Use NumPy `default_rng(4017)` and linear
  percentile interpolation for 2,000 family bootstrap draws. Compare C0
  with the stronger mean of B0 and B1 in each panel. All four panels must
  clear the effect gate. Public checks are independently authored location
  tasks from one collection, with incomplete relevance labels.
* Verify all original, sorted, ablated, float and composed citations. Check
  candidate identity equality, recompute document hashes and source slices,
  and challenge each document with a changed generation. Count citations per
  returned list. The same quote can occur more than once across methods.
* The [38 labeled pairs](../../research/cortex/pairs.py) are an independent
  set of original examples, covering numbers, dates, negation, harmless
  differences and repeated text. Score detection on all pairs and by type.
  A flag prompts inspection. It makes no claim about the truth of either page.

## Four inspections and adaptation

Each inspection arm sees identical offers. Spend four distinct passage
choices, including low-value or duplicate inspections. Original and greedy
use B0 and C0 respectively. Coverage first uses the fixed marginal score.
The production panel additionally stops if no distinct matching text is
left. C1 uses a 26-coefficient logistic selector trained on the training
families only. The no-state control holds its initial offer features fixed
while excluding already inspected positions. Each choice gets credit for
a new relevant labeled facet. Count repeated wording separately. Charge
five steps if no useful item is inspected. Compare distinct facets and
also append all unselected passages in rank order for composed retrieval
metrics. The browser leaves the original list accessible.

Use 96 separate calibration streams per regime for the twelve integer
update rates. Each held-out panel contains 64 streams per regime. Each
stream has 480 predictions on eight cue keys. Deliver feedback *after*
that tick’s prediction. A fixed delay costs 12 ticks, reordered events lag
0–18 ticks, gap streams omit 40 ticks per phase and independently drop 22%
outside gaps. Arrivals after the horizon remain unobserved. Reverse latent
preferences during the middle 160 ticks in change and burst streams. In the
burst regime flip 30 consecutive explicit votes per phase. Each control
receives exactly the same events. The ablation resets slow state after
each update. The throughput measurement times the joint two-rule update.

Convert signed scores to probabilities by `0.5 + score / 254`. Report
expected Brier loss, mean squared probability error, ten-bin calibration
error against the simulator’s probabilities, and expected two-choice
regret. Ties have half-credit. Recovery is the number of ticks to eight
consecutive readings with at least six of eight signs correct, capped at
161 on failure. Compare the 16 ticks preceding gaps with the last 16 ticks
of gaps. Measure post-burst accuracy during the next 24 ticks. Compare
paired mean regret against both simple alternatives in each panel, including
bursts. Combined C2 and C3 use simple and experimental snapshots immediately
before ticks 80, 240 and 400 in the matching family’s change stream, for the
count, date and cause questions respectively. The simulated preferences
are independent of passage labels. Topic preference and factual relevance
are different targets.

## Timing and decisions

Run the same structure on 64 ordinary paragraphs and on 64 maximum-size
paragraphs. Include lexical scoring and features in ranking. Also report
the graph and full worker separately. After two warm-up cycles rotate
order across 40 ordinary and 10 maximum-size measurements. Report median,
nearest-rank p95 and maximum. OS working set, Python traced allocations,
C work structure and FFI buffers have different scopes and must not be
added together. Windows x64 under emulation is the only native target
assessed here.

A learned component needs a positive paired advantage over the strongest
simple control in both panels for its own target without an adverse loss.
In addition the ranker requires the protocol’s effect, parity, safety and
latency gates. A failure in any required panel blocks promotion. No outcome
changes Original ordering or turns learning on by default.
