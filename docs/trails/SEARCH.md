# Library search comparison plan

Before editing `octobrowse/library_index.py`, freeze the reference at
`99f891294b1cf374139e90ce1c193bd3cb85b0db` (v4.1). Keep SQL selection,
Unicode normalization, exact/prefix ranking, result counts, original snippets,
source IDs, kind filters, tie order and FTS failure recovery. Store no new
library or profile data. Preserve the original enabled and disabled paths.

* Test both SQLite FTS5 and the explicit LIKE fallback. Compare every
  ordered record to the old algorithm. Include shared and missing terms,
  non-prefix substrings, late winners, reordering, title and URL matches,
  punctuation, accents, combining marks, case expansions, Japanese and
  queries spanning fields. Include raw empty, malformed, short and long
  queries. Use fixed seeds 42021 (records), 42022 (sampling uncertainty).
* Benchmark both versions on the same computer in alternating paired order.
  Use at least six fresh process pairs per path with the same query sets.
  Repeat the existing 17-query workflow on 5,000 records. Separately measure
  common, selective and absent queries on short ASCII and multilingual
  records. Measure Python peak allocation during a query matching long
  snippets. Keep database creation, output comparisons, allocation tracing
  and cache warmup out of timed searches.
* Require full equality. Keep both full workflow medians within 5% of
  reference, and require at least a 15% median reduction for one of them
  with a positive lower paired bootstrap bound or at least a 50% reduction
  in peak Python allocation for broad long-text matches. Retain individual
  samples and disclose slower cases. Do not infer tail guarantees from a
  small number of process pairs. Record any discarded approaches.
* Historical regression gates remain in force. No data migration, external
  service, background indexing or learned relevance change is in scope.
