# Comparing orders and sharing the two question scans

Record this engineering decision before timing the follow-up. The earlier
worker timings and two-question results stay in the record, including
105.02 ms p95 for two extra passes on mixed scripts. The original data,
unseen panels, scores, model decision, 100 ms rank target and both
inspection protocols are fixed. No training, tuning of relevance or
selection of new evaluation questions is planned.

## Contracts

* **Compare rankings** reads the existing result. Compare the Original,
  deterministic, experimental and currently shown positions with full
  independent analyses. PICO may run only by explicit request or reuse
  a successful result. Abstention and unavailable cases keep the PICO
  column empty. Returning must preserve the question, order, citations,
  manual comments, unsaved edit, preference state and inspection trail.
* **Separate questions** may share tokenization across the two sides.
  Both must keep the exact original ranks including hidden nonmatches
  and stable ties. Use only the current 1–64 passages. No broader pool,
  extra persisted state, inferred labels, training, model calls or
  weakened source checks. Keep the frozen implementation directly runnable.
* Require identical emitted match tuples on the 540 old public conditions,
  a fixed seeded stress set including difficult ties, and the existing
  tests. Compare exact citation identity and row positions. Reject stale
  results and mismatched observations. Preserve cancellation throughout.
  Reuse of previous data tests implementation parity only.

## Timing decision

Use the pinned 64-passage standard, long and mixed-script workloads and
the query from the previous two-question cost probe. Use two warmups
and 40 pairs per workload. Alternate which path runs first and retain
every time. Compare the complete additional plan from the same original
analysis. Measure peak traced Python allocations in separate calls.

Only switch the desktop two-question implementation if exact parity
holds, the median paired duration falls at least 20% relative to the
median reference on each workload, each new p95 is below its paired
reference, and the peak traced bytes stay within 10% of the reference.
Report every p95 above 100 ms. One shared host and a few fixtures do
not establish a universal bound. Measure a tie-heavy repeated-content
case separately as a diagnostic. Include the cost of a rank comparison
from an existing result and compare it to a full analysis on the same
question. These timings exclude widget layout and interaction.

If the proposed path misses these criteria, leave the original in
place and retain the failed measurements. Keep the active-order reset
and the new read-only comparison as separate operations.
