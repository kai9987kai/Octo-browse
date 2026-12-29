# OCTO-CORTEX research protocol 1

Locked on 28 December 2026, before scoring the held-out or confirmation
panels. The adjacent lock records the SHA-256 of this document. A second
freeze covers code, fixtures and model bytes before the first evaluation.
Any correction after that point requires a ledger entry. Keep the original
result and identify which comparisons are exploratory.

## Scope and decisions

The reference is the unpublished OctoBrowse 4.0 source archive
`d8f3920ff778cc9b1862169579171618666f43f97c484cfb5e8afbb3ac9dcfb6`.
Queries and candidate documents are supplied explicitly. No personal
profile, browser event stream or API request may supply training data.

* B0 uses the existing local `lexical_relevance_score` on the original
  bounded chunks. Ties keep input order. Also check unchanged FTS5 and
  LIKE library behavior separately. A selected set of sources is not the
  whole library.
* B1 uses a transparent lexical rank with inverse document frequency,
  length normalization, term coverage, phrase and proximity cues.
* C0 combines B1 with an independently trained, stateless, four-class
  55-input PICO v1 GRU policy. Compare the training reference, packed
  Python reference, and actual C99 inference when available.
* C1 adds a next-inspection selector. Compare original order, greedy
  relevance, coverage-first and a learned, compact marginal-utility rule.
* C2 and C3 add either simple decay or a bounded, learned preference
  update. Adaptation follows explicit delayed feedback. These layers
  change a different decision from first-pass relevance. Score both the
  decisions and the composed ordering where feedback is available.
* Run an offline metadata ablation and a state ablation. Citation identity,
  source hygiene and exact offsets are always mandatory, even when the
  ranker cannot see a metadata feature.

The default order remains Original. Experimental ranking requires opt-in.
Do not promote learned ordering unless its mean nDCG@10 beats the strongest
simple method by at least **0.03**, the 95% paired lower bound exceeds zero
on both the test and fresh confirmation panels, and all parity, latency,
citation and privacy gates pass. A simple method remains available if the
model loses. Report all seeds and panels, including ties and losses.
A learned evidence selector or update must beat its strongest simple control
with a positive paired lower bound, with no loss in the adverse regime.
Otherwise keep that variant in research only or behind a separate explicitly
experimental choice. Never claim that these synthetic policies predict the
preferences of actual users or that disagreement establishes truth.

## Frozen inputs

* Use original generated field reports. Seed **4017** fixes the corpus
  and fit. Use separate source families for training, development,
  test and confirmation. No training on the public panels. Use different
  identifiers and entities across splits. Assess multilingual passages,
  stale versions, duplicates, differences in numbers, dates and negation,
  ambiguous language, irrelevant pages and instruction-like page text.
* For an independent reading-comprehension check use the official
  [SQuAD 1.1 distribution](https://rajpurkar.github.io/SQuAD-explorer/)
  by [Rajpurkar et al.](https://aclanthology.org/D16-1264/).
  Wikipedia contributors supplied articles and crowdworkers wrote questions.
  The distribution is [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
  Use the local, unmodified files from the Stanford project. The repository
  distributes code, hashes and aggregates. Article text and questions stay
  out of the product and receipts.
* Public test uses the first **64** eligible families after sorting by
  SHA-256 of the UTF-8 title from `train-v1.1.json`. Omit titles present in
  the separate `dev-v1.1.json` confirmation set. Public confirmation
  uses **all** eligible dev families. Keep families with at least 10
  paragraphs. Take the first 64 paragraphs and the first 8 annotated
  questions in SHA-256 order of question ID whose supporting paragraph
  is included. Keep document order for all policies. The annotated
  paragraph has relevance one. Others have relevance zero even when they
  might answer the question too. This is a location benchmark only.
* `train-v1.1.json` SHA-256 is
  `3527663986b8295af4f7fcdff1ba1ff3f72d07d61a20f487cb238a6ef92fd955`.
  `dev-v1.1.json` SHA-256 is
  `95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9`.
  Validate byte hashes first. Access public text only in the offline
  evaluation process. Downloads are an explicit preparation step.

## Estimation

A query and candidate pool, capture time, inspection budget and all
available observations are identical between methods. Limit rankers to
64 candidates. Report nDCG@10 using exponential gain and log2 discount,
MRR@10 and evidence recall@5. On graded synthetic data, grades 2 and 3
count as relevant. Score abstention separately on queries with and without
support. Report time to first useful item as an inspection count with
failures charged budget + 1 and give actual CPU-host execution times
separately. Average by source family first. Resample paired family
differences with replacement **2,000** times with seed **4017** and
report percentile intervals. The two public files are distinct question
and article panels from the same dataset, not independent field deployments.

For graph inspection, allow four selections from the same visible pool.
Report distinct relevant facts or facets recovered and duplicated work.
Label number, date and negation pairs as candidates, measure precision
and recall against explicit labels and include unrelated numbers as
negative controls. Require 100% of returned citations to resolve to
the exact source fingerprint, generation and character span. Mark stale
and missing sources unavailable.

Use matched synthetic schedules for static, decaying, learned and
ablated feedback policies. Include delayed and reordered events, gaps,
bursts of wrong feedback and preference changes. The observed event
stream is exogenous and identical for every method. Report probability
error, calibration, regret against the latent preferred choice, recovery
after changes, retention under gaps and update cost. Do not train on
evaluation schedules. Preserve adverse outcomes.

## Engineering gates

* Run all 519 baseline methods and all 25 original workflow checks for
  each supported Windows configuration. Compare the actual command,
  feature and shortcut inventory, settings and migrations against 4.0.
* Require all deterministic safety and privacy tests to pass. An invalid,
  absent or incompatible native backend must leave a usable local ranker.
  Model checks include shape, dtype, bounds, finiteness, schema, checksum
  and corruption. A packed decision mismatch on a published golden vector
  blocks promotion. Record full-panel mismatches too.
* A model payload of at most 16 KiB is a goal. Target p95 below **100 ms**
  for 64 passages after extraction, including features in the measurement.
  Report cold and warm starts separately, operating system, interpreter,
  extraction scope, sample count, payload, process RSS, traced peak and
  backend working memory. Compare the baseline search, split and backup
  flows with the subsystem off. Do not infer native ARM64 support from
  Windows x64 emulation.
