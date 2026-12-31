# OctoBrowse 4.4 evaluation plan

The reference is [the published 4.3 tree](https://github.com/kai9987kai/Octo-browse/commit/30fb06c5616f21e774218cd444bdce6aa32583f7).
This plan was written before the implementation and comparison runs. All
examples are fictional. No browsing profile, personal data or remote page
is needed. Keep unsuccessful trials and explain restrictions on the results.

## Compatibility

Retain all 925 tests and existing test files, including the earlier
inventory checks. Compare callable signatures, menus, features, commands,
shortcuts, storage formats and optional defaults. Use byte-checked copies
and temporary profiles. Keep the 90% core and 80% UI coverage gates. Run
the offline exercises on the reference and candidate, including historical
profile upgrades, split panes, Cortex, backups, restoration and undo. Add
a round trip through 4.3 and 4.4. Document missing platforms and any
packaging failures.

## Number Trails

Measure a specific reading task. Given the same two adjacent editions of
one source, the same literal field name and the same field boundaries, can
a change in value be distinguished from an equivalent way of writing it?
Use a deterministic, exhaustive panel of short, independently labelled
pairs. Keep source order even when clocks tie or go backwards. Include
positive, negative, zero and fractional values, changes of units, same
digits with different scales and different digits with the same quantity.
Include minutes and hours, grams and kilograms, metres and kilometres,
percentages, clock readings and currency. Compare three rules.

1. Compare the visible field strings.
2. Compare just the decimal numbers, ignoring the units.
3. Compare compatible quantities with exact arithmetic.

Report every arm's counts of correct, incorrect and withheld decisions,
false changes and missed changes. Separate unit changes from same-unit
controls. Exclude no case from a panel after observing the results.
Use an independent reference with rational arithmetic. Do not count an
abstention as correct on comparable pairs. The target is fewer wrong
answers than both baselines on the mixed-unit panel, zero errors on
the unambiguous controls and exact original text spans throughout.

Test a separate safety panel with absent and repeated fields, incompatible
dimensions and currencies, ranges, unknown units, malformed numbers,
out-of-range times and ambiguous punctuation. Require no automatic
comparison in these cases. Do not bridge a gap. A manual comparison
must identify the two readings chosen. A time on a clock is a displayed
reading without a date. It cannot establish an elapsed travel time.
The panel tests a declared syntax. It does not measure real-world
comprehension, publisher independence or the truth of a number.

## Saved scope and resources

Build a 12,000,000-character collection at the existing limits. Compare
a full snapshot followed by selection with a read-only stream restricted
to the same addresses. Use the same scan, fields, exact citations, logical
order and output checks. Exercise a sparse selection and the whole library.
Run both orders twice on the same local SQLite file, timing separately
from peak Python allocations. Report all pairs, including slower controls.
Target at least 50% lower peak Python allocations on the sparse selection.
Count how many page bodies are actually unpacked. Check bounded retention
and cancellation on dense repetitions. Do not extrapolate Python
allocations to total process memory or general browsing speed.

## Link Basket

Use a deterministic panel with duplicates, explicit default ports, empty
and nonempty queries and fragments, multiple schemes, sleeping tabs,
private tabs and reserved addresses. Compare the missing destinations with
an independent list of expected navigations. Require exact equality, no
silent truncation and no automatic visits. Recheck the target set at the
moment of opening. Exercise a synthetic loopback server with counters,
form values, Find state, split panes, navigation during review, settings
failure, a full workspace list and reversible edits. Verify no private
data reaches a workspace, the system clipboard or an offline report.
Run extraction and export examples without API keys or network access.

## Release checks

Use current local tools on supported platforms. Verify source, metadata,
archive checksums and the application inputs in the Windows manifest.
Check fingerprints of previous releases after the work. Report installer
inspection separately from Windows installation. Publishing is outside
the local development task.
