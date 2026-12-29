# Two questions · evaluation plan

## Decision and timing

In the preceding [reprint study](REPRINTS.md), a single question formed by
joining two questions often lacked support in any one passage. This
motivates a separate, optional check. Does showing the best distinct
matches for each part help recover **both** labeled paragraphs within
the same four inspections? Does a question whose target has been removed
still prompt a suggestion for that part?

This is a secondary study. Freeze this text, the policy, the evaluator,
the scorer, and the existing study and reprint locks before scoring the
remaining titles. Use the same code on both panels with no intermediate
tuning. No fitting, saved preferences, native library or local browsing
data. Publish only numeric traces and title and question ID hashes in
the local source package. No changes to the original promotion gates.

## Material

* Use only the two [pinned SQuAD 1.1 files](SOURCES.md). As in the
  [reprint plan](REPRINT_PROTOCOL.md), exclude all development titles
  from training, require at least ten paragraphs and sort by SHA-256
  of title. Skip the first 320 eligible titles already used. Keep the
  remaining 120 in order. Check all titles against previous panels.
  Partition into 30 consecutive groups of four. Treat the first 15
  groups as the first panel and the last 15 as confirmation.
* Reuse the same first eight paragraphs per article and the same
  selection of three questions per article by ID hash, partner
  assignment, six unordered pairs, and alternating question order
  (zero-based group plus pair parity). Keep each question's first
  158 characters, join with one space, two vertical bars and one
  space to make the split explicit. This supplies **identical text**
  to every policy. Keep the answer locations aligned to A and B after
  reversal. Count replaced line breaks, clipped paragraphs, questions
  and answer spans. A label is the containing paragraph, even if clipped.
  Retain all blocked or missing cases as zeros. No backfill.
* Run with four distinct articles (32 passages), with a second copy
  of each (64), and with **both** copies of B's article withdrawn (48).
  The last is a diagnostic control. No policy gets the labels, article
  mapping or removal indicator. There are 90 question pairs in each
  panel, repeated across the three conditions. These probes are not
  records of people asking naturally paired questions.
* Use one deterministic Cortex analysis per condition, with no state
  adjustments. Each method sees its exact graph and returned passages.
  Apply the normal source and query checks. No ranking of extra sources.
  Give every policy four steps, allow early stops and no external action.
  Verify candidate counts, text spans and source generations.

## Policies

1. Joint Original, Cortex rank, Coverage first and Distinct rank
   with the usual joint support gate. No forced inspections.
2. Split controls receive the **same two independently scored lists**
   as the optional desktop strategy. Each list uses Cortex order over
   the same original candidates. Require the ordinary support criterion
   for each individual row and at least two matched terms when a question
   has two or more. Cap content terms at the shared 32. Use no automatic
   query expansion or learned scores. Unsupported parts remain empty.
3. As simple split controls, take A before B, skipping wording groups
   already visited, or alternate starting with A without skipping
   repeated groups. Never inspect the same row twice. Fall through to
   the other side if one side cannot offer a row.
4. Two questions uses the desktop policy. Alternate A and B, skipping
   visited wording groups. Spend a remaining step on the other side
   only when the preferred one cannot supply a match. Independently
   reconstruct the split decisions from each list.

## Outcomes and interpretation

* Primary outcome is retrieving both distinct labeled paragraph locations
  in the repeated condition. A reprint may stand for its original only
  once. Include all 90 cases per panel in the denominator. Report pair
  successes at two and four steps, total target hits, steps spent, early
  stops, exact repeated locations, original support abstentions, split
  match availability and blocked cases for each condition. The withdrawn
  control instead measures recovery of A and how often B receives a
  candidate despite its labeled article being absent. Also check single
  copies. A match with missing B may be relevant elsewhere. It cannot
  be evidence of a correct answer.
* Compare the desktop split strategy to **each** of the four joint and
  two split controls. In each panel resample 15 whole groups with
  replacement 4,000 times using Python Random(401715), restarting the
  stream per panel. Reuse the same draws across methods and conditions.
  Report paired mean differences in joint success with nearest-rank
  2.5% and 97.5% limits. Intervals are descriptive and unadjusted.
* Only describe an improvement over joint inspection in this task
  if the repeated condition gains at least five percentage points
  against every joint control with paired lower bound above zero in
  **both** panels, no decrease in single-copy joint success against
  the best joint method, and B offers on at most 10% of accepted
  withdrawn controls in each panel. No superiority claim over a split
  control unless separately supported in both panels. If any criterion
  fails, retain the failure and label the optional mode experimental.
  The support check is lexical. It cannot certify truth, attribution,
  lack of other evidence or completeness of an article.
* Regardless of outcome leave the joint support rule, source filters,
  default order and default inspection policy unchanged. The comparison
  concerns inspection count. A split adds two deterministic ranking
  passes and an explicit confirmation. Report additional cost separately.
  It must not run automatically or on the GUI thread.
