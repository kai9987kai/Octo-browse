# OctoBrowse 4.3 evaluation plan

This plan predates the feature implementations and their comparison runs.
The reference is the published [4.2 tree](https://github.com/kai9987kai/Octo-browse/commit/e613b7e69ada838a673bcc2e53610017af14bef3).
All fixtures are original, fictional and local. Tests use temporary profiles.

## Compatibility

Keep all 839 tests and the original test files, public signatures, menu
actions, commands, shortcuts, saved formats and optional feature defaults.
Compare the live inventories against the reference. Reuse the 4.2 matrix and
report missing runs, failures and retries. Run the existing Linux-independent
Ruff checks, both package coverage floors, migration checks, offline browser
exercises, and validation of the older Windows and research records. Record
the specific Python, Qt and OS combinations used.

## Phrase Timeline

Use saved order, even when timestamps tie or run backwards. Check every
occurrence against the original Unicode text, including repeated strings,
multi-code-point folds and whitespace runs. Require exact offsets and counts
against an independent, slow exhaustive matcher on small inputs. A substring
of a single character's case expansion is not a separate occurrence.
Count non-overlapping matches independently for A and B. Never compare
versions across sources. Report changes in observed wording without
claiming that either account is true.

Compare reading the same SQLite collection as a full snapshot and as a
stream. Use the same query, library, ordering, digest work and output in
both paths. Run both orders twice, keep every pair, and measure elapsed
time separately from peak Python allocations. Include a small collection
and a 12-million-character one. Require identical full outputs. The target
is at least 50% less peak Python allocation at the large size. This says
nothing about operating-system caches or total process memory.

## Transfer review

On the same board, compare Latest, Match quotes, Keep changes and all copies
with the extra copies proposed by the review. Include manual subsets. Use
an independent enumeration of adjacent observed statuses as the reference.
Count a transition only when both original adjacent versions are present.
Record omitted latest copies, missing pairs, affected quote changes and
additional copies. Require zero false assurances about a missing transition,
no changes to checked choices until explicitly applied, and zero losses of
selected items after additions. Never infer an edit from an unchecked cell.
These are mechanical retention checks. Human detection rates remain unknown.

### Optional copy budget

Given fixed checked copies and a limit on additions, maximize the sum of
quotation status changes carried by intact adjacent pairs. Break ties by
more latest copies, fewer additions, fewer additional text characters and
then later positions in the collection. Never count an unknown status or
connect across sources. Evaluate all 64 initial selections in the tram
lesson and every feasible extra-copy limit. Also evaluate 32 generated
interleaved histories (seed 4307, two sources, four editions each, three
quotes per source), with every starting selection and budget. Use direct
enumeration as the oracle. Compare one-at-a-time greedy addition and
latest-first at equal limits. Require exact agreement with the oracle
including ties and report losses as well as wins. The objective measures
status retention and deliberately makes no claim about truth or importance.

## Workspace planning

Compare the existing Open Alongside behavior with adding missing occurrences
of the same saved addresses. Check counts against a multiset reference,
including duplicate addresses, query and fragment differences, private
lookalikes, sleeping tabs and split pairs. Record requests avoided as the
number of tab opens avoided, never an estimate of network traffic. Require
no changes to pre-existing tab identities or active page state and no
automatic opening from preview. Test stale plans before applying them.

Keep raw browsing data out of reports. Record limitations with the results.
No speed or usability conclusion follows from a passing correctness test.

### Repeated addresses across different splits

Added before testing an alternative to the first draft of the planner.
When one address participates in more than one saved pair, matching the
first occurrence can leave both pairs incomplete. Keep the minimum number
of missing occurrences fixed. Among those choices maximize complete new
splits for **All missing** without extra copies. Keep individual checkboxes
authoritative thereafter. Compare with matching first in saved order and
matching single tabs first (the first draft), and require exact agreement
on the objective with exhaustive enumeration of feasible missing positions.
The two matching rules are controls for a new feature. Version 4.2 offers
Open Alongside, which adds the entire list.

Enumerate all 729 six-position workspaces over three addresses. For each,
use two layouts (three splits, or two splits and two singles) and all ten
multisets of zero, one or two already-open tabs over those addresses.
Record all 14,580 decisions, ties, wins, losses and tab counts. Also run
the 50-tab limit on fixed loop, chain, cycle, star, dense and disconnected
fixtures and 500 seeded mixtures (seed 4319). Use known optima on the fixed
fixtures. Report peak and p95 time on this machine separately from correctness.
Keep the short interactive computation below 100 ms p95 on the 50-tab panel.

## Additional compatibility measurements

Added after the feature tests and before the paired 4.2 / 4.3 measurements.
Use the unchanged startup, library and Saved Pages benchmark programs in
fresh processes. Check the trusted 4.2 tree against the application and
test inventory first. Use a temporary home and disposable test profiles.

Run one startup pair with empty bytecode caches and six warm pairs.
Reverse which version goes first after each pair. Measure through the
identity check on the loaded dashboard, recording import, construction and
post-show time. Run six alternating pairs of the original 5,000-record
library workload in both FTS5 and LIKE modes. Require identical result
digests and counts. Finally run two alternating pairs of the full
12-million-character Saved Pages backup check, including password protection,
reopen, repeat import and undo. Require equality between the decoded plain
and protected backups, exact round trips, zero repeat additions and zero
remaining copies after undo. Compare the plain archive digests separately.

Keep all timings and report descriptive medians. These are compatibility
checks on one machine with other activity possible. There is no performance
promotion threshold, and no speedup claim about existing features.

## Read-only comparison of two backups

This additional source utility is evaluated separately from the desktop app.
Within each saved source, require exact identity of every archived field
and capture time. Compare multiplicities and also the longest common
subsequence of versions. Repetition cannot turn one saved record into two
matches. A partial group of indistinguishable copies must be labelled as
such. Do not assign original database IDs to archive rows.

Before using the utility on real files, check every pair of sequences of
length zero through four over three symbols against direct enumeration
of common subsequences. Check the fictional transfer on disk in plain,
protected and mixed combinations. Require identical comparison output
and unchanged input files. Check malformed data, a wrong password, output
collisions, terminal handling, report escaping and omission of identifying
fields by default. Use temporary fixtures, with no connection to a profile.

## Follow-up after the first compatibility run

The first run overlapped other validation work. Its median totals for
17 Unicode LIKE searches were 1,372 ms on the baseline and 1,573 ms on
the preview, despite identical implementation files and result hashes.
The median increase *within pairs* was 3.6%. This discrepancy prompted
one additional measurement, specified after the first results were seen.

After the source matrix and Windows packaging jobs finish, repeat all
seven startup, six search and two backup pairs once, without running
other project benchmarks at the same time. Use the same programs, order,
environment and interpreter. Keep both runs, including outliers. Compare
all result and archive hashes again. For search, add the four group times
within each backend and alphabet before computing medians. Report both
the separate medians and the median of paired relative changes. Treat
both runs as descriptive. This follow-up has no promotion threshold and
cannot isolate scheduler, cache, power or emulation effects.

## Capacity exercise

This additional integration check uses one fictional source with 250
copies of exactly 48,000 characters. Put one of two alternating times at
the end of each version. Use descending timestamps to distinguish saved
order from clock order. Check every citation, every timeline row and all
249 adjacent changes. Track the two times as separate board quotations.

With an empty starting selection and k extra copies allowed, at most
max(0, k − 1) adjacent pairs can survive. A contiguous sequence achieves
that bound. Each pair has two changed quotations. The latest contiguous
block is the unique optimum after tie breaks for positive k. Require this
result at all 251 limits. Write the full backup and a 125-copy selection,
verify ordered overlap and default report omissions, then undo both
temporary restores. Keep this deterministic check separate from timings.
