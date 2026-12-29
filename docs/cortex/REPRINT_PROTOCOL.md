# Two targets in a stack of reprints

## Post-study protocol

The first study used fictional reports to evaluate next-passage decisions.
The public study looked for one paragraph in one article. Neither directly
measured recovery of two labeled public passages when multiple selected
articles are reprints. This secondary check asks that narrower question.
The titles and individual questions are independently written. The pairing,
distractors and duplicate copies are constructed for this check. There are
no behavior observations or factual judgments.

This design follows the original results. It is separate from the frozen
promotion study. Before evaluating it, count eligible titles, fix this
protocol and the executable inputs, and verify the original study lock.
Use no personal data, model fitting, new weights or label-driven selection.

## Sources

* Use the two [pinned SQuAD 1.1 files](SOURCES.md). Apply the same title
  exclusions, minimum ten paragraphs and ascending SHA-256 title order as
  the first study. From the training file exclude every dev title and
  skip the first 64 eligible titles used earlier. Only count eligibility
  before the protocol. The count after these exclusions was 376.
* Take the next 256 titles without replacement. In order, make 64 groups
  of four. Use groups 1–32 for the first panel and 33–64 for confirmation.
  Evaluate both in one run without an intervening decision. No source
  article may cross groups. Check disjointness against the first study.
* For each article take the first eight paragraphs. Replace each CR or LF
  with a space for the single-paragraph capture. Keep the first 1,600
  characters and trim boundary whitespace. Keep the article title with
  underscores replaced by spaces and use neutral test origins.
* Take the first three answered questions from those eight paragraphs
  in ascending SHA-256 order of question ID. Each article gets three
  partners in ascending order. Assign its three questions in that order.
  Test all six unordered article pairs. Concatenate the two questions
  with one space, truncating each at 159 characters. Alternate which
  partner goes first by the parity of zero-based group and pair indices.
* The label is the original paragraph containing the answer for each
  question. Score locations, including clipped locations. Count clips and
  hidden answer spans. A missing required input, disallowed article or
  rejected question costs zero for every affected case. Do not bypass
  a filter or replace a blocked family. No answer text enters the policy.
* Each query runs once with four articles and once with a verbatim second
  copy of each on a different test origin. This gives 32 or 64 candidate
  locations. Do not tell the ranker the duplicate or target mapping.
  Keep the same query, 4-inspection cap and articles across conditions.
  Compare methods only on identical inputs. The repeated condition also
  increases candidate count and can shift the deterministic rank itself.

## Decisions and outcomes

Run the checked desktop worker in deterministic Cortex order, without
preferences. Hold the graph and feature information fixed for each method.
Refresh offers from the same prefix of previous inspections that method
chose, without any reward signal. Include the following controls.

1. Original lexical order.
2. Greedy Cortex rank.
3. Cortex rank, skipping wording groups already seen. This simple
   additional comparator uses the same graph groups as Coverage first.
4. Coverage first.
5. The pinned experimental selector using the same Cortex ranking. This
   isolates the selection decision. It is distinct from the original
   composed C1 result, which used PICO ordering.

Primary analysis uses the actual inspection controls. Each refuses
insufficient evidence, limits itself to four choices and can finish
early. The new comparator also requires a matched term. Use the Lab's
coverage fallback if the selector proposes a repeat or an unrelated
passage. Separately, compare four forced decisions on the same data
without the support/match checks. Use the unguarded offer scores for
that secondary control, including the Coverage first priority function.
For the distinct comparator spend remaining slots in rank order if
every group has been visited. Never use the forced control in the app.

The primary outcome is finding **both** labeled locations within four
inspections under the repeated condition, with credit for either copy.
Choosing both copies of the same location earns at most one hit. The
denominator includes all six questions per group, even when blocked.
Also report labeled locations recovered, both found by step two, exact
repeated locations chosen, mean inspections spent, source rejections
and support abstentions. Count exact copy links recovered and verify
offsets, identities and selected locations. No correctness inference
about semantic contradictions or source independence follows.

For each panel independently, average the six outcomes within each group,
then average the 32 group values. Use 4,000 matched resamples of whole
groups with replacement, generated using Python Random(401714) separately
in each panel, with the same resample indices for each contrast. Report
the nearest-rank 2.5% and 97.5% quantiles of paired differences in joint
success. Include coverage versus rank, distinct versus both rank and
coverage, and selector versus the three deterministic alternatives. Report
also the change from single to repeated input within each method. No
subgroup picking, training or automatic model promotion follows. Intervals
are descriptive and unadjusted for multiple comparisons. Gains here
alone cannot establish a better default, real user satisfaction or
generalization to unrelated tasks.
