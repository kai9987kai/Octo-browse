# OctoBrowse 4.2 evaluation plan

Reference commit `99f891294b1cf374139e90ce1c193bd3cb85b0db`, tag `v4.1`.
Freeze the comparisons below before the first benchmark. All data is local
and synthetic. No benchmark collects a user's browsing, feedback or notes.

## Presence and transfer

1. Preserve all 706 unit cases and all original scripts. Check public
   signatures, legacy shortcuts, settings fields, previous profile upgrades,
   saved versions, backup exchanges and the disabled Cortex path.
2. Use the same version order, URLs, saved text and board citations in each
   arm. Per-cell ground truth is the complete 4.1 `QuoteMatcher` observation,
   including repeated text, anchors and whitespace. Incomplete scans must
   expose unchecked cells. Only exact and unambiguous spacing matches count.
3. Compare the existing two-copy Board Review, full Quote History per
   quotation and the new board-wide scan. Count quotations located anywhere,
   latest-copy agreement, preparations of a page for matching and wall time.
   A quote in a prior copy is never evidence of its presence today.
4. Compare retaining every related copy, the latest copy per address,
   taking the last strongest match per quotation, greedy coverage and bounded
   optimization. Require exact support when available, otherwise a unique
   spacing match. Report coverage, number of copies, characters and ties.
   Never call an interrupted or truncated search optimal. Verify small
   instances with independent exhaustive enumeration. A compact selection
   must cover all known supported quotations, use no more copies than either
   full-coverage heuristic and never include an unrelated source.
5. Fixed seed 42017. Generate 96 independent histories of 3–10 captures and
   1–12 quotations, including gaps, reappearances, duplicates, actual spacing
   changes, repeated wording, multilingual text and non-monotonic clocks.
   Add controls for no source, unrelated addresses, local notes, drift,
   cancellation and exhausted budgets. Keep every case, even ties and losses.
   Results measure selection on these fixtures, not human comprehension.

## Release gates

Use disposable profiles. Check that no restore silently overwrites an edit
or deletes a local item, that unselected material stays out of transfers and
that interrupted writes remain recoverable. Exercise the standard and private
boundaries, bad passwords, capacity, stale selections and undo. No ranking
or model promotion is part of this experiment. Keep original study files
and 4.1 validation records unchanged. Separate actual local measurements,
tested Windows packages, remote CI and publication status.
