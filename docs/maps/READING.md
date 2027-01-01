# Which saved editions should I read?

This follow-up is recorded before implementing or evaluating the planner.
The first complete 4.5 unit run covered 1,110 tests, including timing
and stale-page handling. Keep all those tests and the full 4.4 baseline.

## The question

Given **one user's interval and exact paragraph selection**, can a reader
inspect fewer saves and still see every uninterrupted state of each
selected paragraph? A state here is its count in a save. Zero counts
are evidence too. A second goal is to see each supported adjacent
reversal in the original two saves where the order changes.

Keep the first and last save. For each selected paragraph, require at
least one visit to each maximal consecutive run of the same count.
For every pair of adjacent saves in which the paragraph reverses
relative order with at least one other uniquely present paragraph,
require both saves. The other paragraph need not match the filter.
The existing endpoint comparison needs no extra saves. A plan neither
adds nor removes data. There is no claim about topics, reading time,
trustworthiness or a change between unsaved versions.

## Proposed rule and checks

Each interior run is a closed interval of possible visits. Each required
side of a reversal is a one-save interval. At each deadline keep the
constraint with the latest start. Visit the end of the earliest uncovered
interval, then continue. Store an interval explaining each choice.
For a change to one stop, hold all other stops fixed and offer exactly the
replacement editions that keep every constraint satisfied. Do not assume
two independent substitutions are jointly valid.

Use the following finite panel, including every case, without a random
seed. For lengths 2 through 5 enumerate every sequence of six edition
types. Each edition contains an unchanged filler, then one of the
sequences **empty**, **A**, **B**, **A B**, **B A** or **A A B**.
Each letter stands for a separate paragraph. Try the available individual
paragraphs A and B as well as both together if both occur at least once.
Read order directly from the original lists. Enumerate every subset of
interior saves independently and test it against the uncompressed
requirements. Compare the suggested plan with the smallest valid subset.
Exercise all single-stop replacements in every minimum solution.

Compare inspecting all saves, inspecting just the endpoints and
inspecting the same number as the planner at equally spaced positions
including both ends. Round halfway positions toward the later save.
Report full coverage, stop counts, how often fewer than all saves suffice,
and how often equally spaced choices suffice. A win over a spacing rule
on these constructed cases would say nothing about a reader's actual needs.

Require zero missed requirements, non-minimal answers, incorrect
explanations or wrongly offered or refused single replacements. Count
every tested case and preserve any failure as a development result.
Also exercise long repeated and sparse inputs, cancellation, stale
results, the actual dialog, resizing and the route back to a missing
occurrence. No model, network, automatic navigation or deletion.
