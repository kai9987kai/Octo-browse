# Desktop performance follow-up

This is a post-study engineering check. The earlier paired experiment
missed the 100 ms target on long passages. A prototype on ASCII text
already suggested that tokenization was expensive. Accuracy, however,
must stay the same. The study lock, training, held-out decisions and
initial timing results remain unchanged.

## Decision before collecting the 40-pair timings

Use one warmed interpreter per backend. Run 40 reference and desktop
pairs for each method, following two unmeasured warm-up pairs. Alternate
execution order and rotate methods. Include all measurements, with no
trimming. Test the locked short and long timing workloads and one mixed
script variant with the same length as the long workload. Use exactly
64 passages after extraction. Mark missing native ranking as unavailable.
Report rank-only and full-worker latency separately. Peak Python allocations
use a separate, untimed trace.

Only use the faster implementation in the worker if all tested features,
source identities, rankings, edges, quotes, fallback decisions and
cancellation points agree. Require lower paired median time on the two
existing rank-only workloads, no more than a 5% median slowdown on the
mixed workload, and no more than 10% growth in traced peak worker bytes.
Report all 100 ms p95 misses even if the median improves. A single host
does not establish a general speed guarantee. No learned policy is being
reconsidered for promotion.

Recheck the original tests, all packaged targets available here and the
profile matrix after any change. Failure to meet an engineering gate keeps
the first reviewed implementation available for comparison.
