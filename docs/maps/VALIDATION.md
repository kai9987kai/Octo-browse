# OctoBrowse 4.5 · What the checks establish

[Field guide](START.html) · [Walkthrough](README.md) · [Release notes](../../RELEASE_NOTES_v4.5.md) · [Reproduce](#reproduce-the-checks)

**Where this helps.** Two matching notices can hide a change in the
middle. Comparing the first and last paragraph counts missed 1,940
of the 7,640 varying paragraph histories in the constructed examples.
The new reading plans covered all required observations in 27,736 small
cases. At the same number
of visits, evenly spaced choices covered 19,530. In a real split window
on fictional pages, matching passages also reduced median scroll error.
It could bring the reader to the wrong section. An example below misses
by more than 900 CSS pixels.

**Did the old checks pass?** All 1,015 earlier unit tests and 149 new
ones passed in each of four Python and Qt environments. The first
complete runs of the final application had 14 browser check failures
across two environments. All were in earlier checks. Both affected
environments passed all 176 commands on a full repeat with the same
source, tests and time limits. The [first attempts](#first-attempts-with-the-final-application)
remain relevant to anyone evaluating reliability. An initial portable
launch also [timed out at shutdown](#portable-launch-and-temporary-files).

The comparison starts at [4.4](https://github.com/kai9987kai/Octo-browse/commit/a1e8366e4abc8c21ad9f997d15996b29b6a00011),
Git tree `14164d0da9dd8a4168941bb92d921d0b8dd5bd15`. Before editing,
all 712 source files agreed with the 4.4 snapshot. The 4.4 source ZIP
had SHA-256 `ed944045d1cb9056d07b8cb7bad9d38df594341a5eae00906048bc4be2305eea`.
The Windows results come from isolated copies, disposable homes and
synthetic documents. All timings describe this host.

[Application checks](#application-checks) · [Saved pages](#what-did-the-endpoints-hide) ·
[Split scrolling](#how-close-did-the-other-pane-get) · [Failures](#development-record) ·
[Costs](#time-and-memory) · [Packages](#windows-preview)

## Application checks

All measurements used a Snapdragon X Plus machine with eight logical
processors, 16 GB of installed memory and Windows 11 build 28120.
The Python process and application binaries were x64 on an ARM64 host.
The 3.10 interpreter identifies the OS as Windows 10 in the [machine
record](validation.json) with the same build number. All the runs used
that one machine. They cannot establish native ARM64, macOS or Linux
support.

The baseline ran all 114 commands with 1,015 unit tests. The inventory
compared all 135 existing test files, 124 modules, 1,391 signatures and
1,545 public declarations. The 4.4 tests stayed byte-identical. The
comparison found no lost entries or changed declarations. The label
counts below cover the checked inventory. They say little about usability.

| Inventory | 4.4 | 4.5 |
| --- | ---: | ---: |
| Feature labels | 102 | 106 |
| Menu entries | 100 | 104 |
| Palette commands | 91 | 95 |
| Existing shortcuts | 39 | 39 |

All four new commands run on demand. There is no new
profile schema, model or cloud service. The [source record](source-4.5.json)
includes the tests added after 4.4 and reverse changes for the existing
Python inputs. The [compatibility check](../../research/cortex/evolution.py)
walks back through the four earlier 4.x source trees.

### Versions and coverage

The [matrix](validation.json) includes every command, duration and exit
status. A first complete checkpoint included 122 additional tests. The
final candidate added 15 for coordinated visits, nine for settings
writes and three for the Number Trails field list. It keeps all the
earlier tests. Coverage measures executed statements in the Python
packages. Qt, web rendering, native code and scripts within text
strings need separate checks. The suite time below covers the unit
tests. Each row reports the completed run for that environment.

| Source | Python | PyQt | Qt | WebEngine | Commands | Unit tests | Suite (s) | Core | UI |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 4.4 | 3.12.10 | 6.12.2 | 6.12.1 | 6.140.1 | 114 | 1,015 | 179.32 | 97% | 92% |
| 4.5 checkpoint | 3.12.10 | 6.12.2 | 6.12.1 | 6.140.1 | 167 | 1,137 | 152.48 | 97% | 92% |
| 4.5 checkpoint | 3.13.14 | 6.8.1 | 6.8.2 | 6.8.2 | 167 | 1,137 | 129.26 | 97% | 92% |
| 4.5 checkpoint | 3.10.22 | 6.12.2 | 6.12.1 | 6.140.1 | 167 | 1,137 | 217.97 | 97% | 92% |
| 4.5 checkpoint | 3.13.14 | 6.12.2 | 6.12.1 | 6.140.1 | 167 | 1,137 | 156.38 | 97% | 92% |
| 4.5 final | 3.12.10 | 6.12.2 | 6.12.1 | 6.140.1 | 176 | 1,164 | 101.14 | 97% | 92% |
| 4.5 final | 3.13.14 | 6.8.1 | 6.8.2 | 6.8.2 | 176 | 1,164 | 96.92 | 97% | 92% |
| 4.5 final | 3.10.22 | 6.12.2 | 6.12.1 | 6.140.1 | 176 | 1,164 | 116.19 | 97% | 92% |
| 4.5 final | 3.13.14 | 6.12.2 | 6.12.1 | 6.140.1 | 176 | 1,164 | 104.17 | 97% | 92% |

### What was exercised

- Synthetic profiles from 3.7, 3.8 and 3.9 loaded with the checked
  settings, two history visits, three session tabs, one workspace,
  an anchored note and saved pages where supported.
  The 4.0 check included exchanges in both directions. The 4.1 to
  4.4 fixtures each made six stops, including an edit in the older
  version, a merge, a rollback and a return. The local [records](validation.json)
  contain counts and content hashes for the transfers.
- The same runs exercised split navigation and focus, form values,
  per-pane Find, original scroll linking, comparison, text selection,
  reader highlights, undo, board restore, encrypted backups, settings,
  history, recovery, private isolation and the earlier offline lessons.
  The [offline record](offline.json) includes a comparison of the log
  output of each of the 114 original commands. Three transfer wrappers
  were updated for the later version.
- The Page Map and Tab Journey checks covered cancellation, old replies,
  scrolling both ways, app actions and menu access, document replacement,
  repeated history entries, ports, switching to a private tab and skipping
  restricted contexts. The live panes and history tests used synthetic
  content. The address guards are conservative and cannot prove that
  any arbitrary public page is free of sensitive text.
- The [Ridge Line restore](../../examples/check_ridge_workspace.py)
  started with two endpoint saves. It added four, undid those four,
  restored a protected six-save archive and checked the counts report,
  an unsaved draft, an order witness and the earlier Number Trails tool.
  The source backup files stayed intact.
- The [reading exercise](stops.json) tested all 64 subsets on 12 widths,
  including keyboard navigation and printed output. The [field guide](field-guide.json)
  exercised all 13 links and returns, three topic filters and four prints.
  These tests cover both Qt display modes and the portable layout where
  indicated. The offscreen plugin on this machine can draw placeholder
  boxes for characters in Qt widgets. The visual review used the Windows
  plugin. The HTML checks also read the text and document geometry.
- The offline pages reported no outside requests during the measured
  tests. This is a check on specific fixtures. Scrolling a site or
  choosing a history entry in normal use can still load resources.

### Looking beyond exit codes

[The comparison](offline.json) classifies every Python 3.12 command
from 4.4. It uses the same harness on both trees except for three
versioned upgrade checks. The other 111 command lines stayed the same.

| Comparison of captured outputs | Commands |
| --- | ---: |
| Byte identical | 40 |
| Only process, thread or time fields varied | 19 |
| Difference in the Windows diagnostic after normalizing IDs and time | 21 |
| GPU messages after normalizing IDs and time | 14 |
| Additional tests | 1 |
| Coverage totals | 2 |
| Source, version or label inventories | 12 |
| Timing section after equal planning result | 1 |
| Transfer hashes and version labels | 1 |
| New wrapper for the later version | 3 |

Some successful commands included diagnostics. The table counts
commands reporting each message, once per command. See the names
under `graphics_context_diagnostics` and `windows_diagnostics` in
[the full run record](validation.json).

| Run | Python / Qt | Graphics context | Windows 0x8001010d |
| --- | --- | ---: | ---: |
| 4.4 | 3.12.10 / 6.12.1 | 33 | 21 |
| 4.5 | 3.12.10 / 6.12.1 | 52 | 0 |
| 4.5 | 3.13.14 / 6.8.2 | 52 | 0 |
| 4.5 | 3.10.22 / 6.12.1 | 52 | 0 |
| 4.5 | 3.13.14 / 6.12.1 | 52 | 0 |

The same 33 original commands reported the graphics message in every
complete run. The other 19 were new checks. In these complete runs
only 4.4 reported the Windows code.

The offscreen runs disabled GPU use. QtWebEngine still printed
`ContextResult::kFatalFailure` for a graphics context. Python with
`-X faulthandler` also reported Windows exception code `0x8001010d`
in some desktop runs. The processes counted above completed and
returned zero. That alone cannot establish that the diagnostics
are harmless. The failures below are recorded separately.

### Saving settings when a reader holds the file

On Python 3.13 with Qt 6.12, the first run of the 1,137-test checkpoint
hit Windows error 5 during a structured note save. The call to replace
`settings.json` failed. We cannot identify who held that file. A
separate experiment reproduced the same error with a known reader.

In each of the four environments we used three clean copies of
`SettingsStore` and four disposable profiles per copy. The
`settings_writes` section of the [log](validation.json) records Windows
return codes, elapsed times, remaining files and hashes for all 48
cases. Each save used the same synthetic bookmark and default settings.
A stand-in handled credential calls. The brief reader closed after
the first real replace attempt. The lasting reader held its handle
throughout the save.

| Condition | 4.4 and first 4.5 checkpoint | Final 4.5 preview |
| --- | --- | --- |
| No lock | Saved | Saved the same bytes |
| Brief lock | Failed with error 5 and left the temporary file | Second attempt saved identical bytes |
| Lasting lock | Reported failure and left the temporary file | Reported failure, kept the original, cleaned its temporary file |
| Unrelated `settings.tmp` | Consumed the existing file | Left it intact |

The new code stages each save separately in the profile directory.
After a Windows denial with code 5, 32 or 33 the final rename can
wait 10, 25 and 50 ms. With the test reader present for one attempt,
total save time ranged from 13 to 29 ms. With the reader held open
it ranged from 90 to 124 ms. These are single observations in each
environment. A save can block the interface during those waits.
Credential writes are not repeated. Simultaneous changes are not
merged. An interruption of the process or a lock on the temporary
file itself could still leave data on disk. Older temporary files
are never swept.

The [new tests](../../tests/test_settings_writes.py) also check an
incomplete write, JSON encoding failure, a failed first save, two
overlapping writers and non-retryable errors. On Windows the reader
test uses an open file handle. The simulated denials and disk-full
error have separate checks.

In a separate local comparison, 32 profiles per environment included
up to 80 notes and eight tabs, Unicode text, boards, pins, reader
styles, download lists with 103 entries and two simulated credential
storage paths. The initial file and a second save after reopening each
matched 4.4 byte for byte. The two versions each wrote 5,986,248 bytes
across the 128 comparisons. This comparison used the same final
settings code as the packaged preview and did not access a real vault.

## What did the endpoints hide?

The [original plan](PLAN.md) fixes a simple test. Count the exact
paragraph in every save. Keep blank separators out of the paragraph.
Compare order only where both passages occur exactly once in both
compared saves. Two different wordings stay separate. A move down
the page alone is inconclusive because another paragraph might have
been inserted above.

The [independent check](../../examples/check_revisions.py) enumerated
intervals, paired permutations through five paragraphs and edits.
All expected counts, locations and order witnesses agreed in
[19,967 intervals](revisions.json). The 178,402 citations were checked
against the original text, including repeated occurrences.

| Panel | Intervals | Paragraph histories | With varying counts | Missed using end counts | Wrong order flags using index shifts | Missed reversals using index shifts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Short histories | 3,750 | 7,018 | 4,880 | 980 | 600 | 0 |
| Permutations | 15,017 | 74,421 | 0 | 0 | 0 | 6,918 |
| Edits | 1,200 | 5,520 | 2,760 | 960 | 840 | 240 |
| Total | 19,967 | 86,959 | 7,640 | 1,940 | 1,440 | 7,158 |

The two rightmost columns compare an index shift with an actual reversal
of relative order across endpoints, for eligible paragraphs. A paragraph
in the middle can remain at the same index as its neighbours swap sides.
Use [the flags and clock](ORDER.html) to inspect an actual witness.
The [counts view](RETURN.html) can leave source text out of the report.

### What surrounded the gap?

A later [section check](CONTEXT.md) asked whether the nearest stable
boundaries on both sides still enclose the same sequence. It requires
each boundary to appear exactly once in each edition, without a detected
order reversal. This is deliberately conservative. It found two usable
boundaries for just **3,824 of 19,008** reference occurrences in 1,296
histories. It declined the other 15,184. All decisions agreed with
an independent scan. [The results](context.json) cover 15,296 interior
sequences, 2,956 empty sections and 20,460 exact locations. A nearby
change can explain a gap to a reader. Its meaning is left to the reader.

### How many versions must I check?

[Reading plan](READING.md) keeps both endpoints. It needs one stop
in every unbroken run of the same count, including zero, and both
saves at a supported adjacent reversal involving a selected paragraph.
Each requirement is therefore an interval of possible visits. For
intervals ending on the same save, satisfying the one starting latest
satisfies the others too.

Find the uncovered interval that ends first and visit its last save.
Any valid plan needs a stop in that interval. Moving that stop to this deadline
still serves every other remaining interval it served, since their
deadlines are no earlier. Repeating the argument gives a minimum.
The intervals explaining separate added stops are disjoint. A reader
can change one stop at a time. The choices are recomputed after a
change, since two individually valid moves may conflict.

The [exhaustive comparison](reading.json) covers all 9,324 histories
of two to five editions over six paragraph arrangements. A separate
[checker](../../examples/check_reading_plan.py) reads the raw lists
and tries every subset of interior saves for each available selection.
It checked 202,235 subsets, 34,510 minimum solutions and 122,396
single-stop menus, containing 137,516 allowed choices. It found no
mismatch in size, coverage, reasons or available substitutions.

| Rule | Selections fully covered out of 27,736 | Total visits |
| --- | ---: | ---: |
| Endpoints only | 4,510 | 55,472 |
| Even spacing with the same number as the planner | 19,530 | 98,930 |
| Reading plan | 27,736 | 98,930 |
| Every edition | 27,736 | 133,342 |

In 20,907 selections the minimum was smaller than the whole interval.
This saved 34,412 visits across the constructed cases. Another 6,829
required every save. There were several minimum answers in 5,988
selections. [Try choosing stops](STOPS.html) on the six fictional
railway editions. These counts cannot predict a reader’s time savings,
verify the truth of an article or recover an unsaved change.

### Can I include several dates together?

Take six fictional tram notices. A line appears only in v2 and v3.
A second appears in v3 and v4, a third in v4 and v5. Both endpoints
stay on the plan. The three shortest choices for the middle are
**2 and 4**, **3 and 4**, or **3 and 5**. Starting from the last
choice, moving just v3 to v2 would lose the second line. Include v2
and the new preview moves both stops. Include v5 as well and one
more stop becomes necessary.

[Include saves](ROUTES.md) counts complete plans through each edition.
A jump to the next stop is allowed exactly when it skips no complete
required interval. On a path between the two ends, a missed interval
would have to lie inside such a jump. So the shortest allowed paths
give exactly the shortest plans. Count their prefixes and suffixes.
A version belongs to a shortest path when the two distances through it
add up to the minimum. Multiplying the counts gives the number of
such paths. A version on none costs one extra visit, since it can be
added to any valid plan.

The [independent enumeration](../../examples/check_reading_routes.py)
tried every subset of requested interior saves in the first study,
including the empty request. It verified 202,235 requests against
all possible completions. This checked 213,865 shortest answers
and 894,003 single-stop menus. Suggestions retained the most visits
from the current plan. Ties went to the later first difference.

| Strategy on the same 202,235 requests | All requests covered | Visits |
| --- | ---: | ---: |
| Add the requests to the original suggested plan | Yes | 863,501 |
| Find the shortest plan including every request | Yes | 851,113 |

The [results](routes.json) show 12,388 shorter plans and 10,844 requests
with multiple shortest completions. **None** of these two-to-five-save
cases required a joint move to keep the same length. The separate
six-save example above did. Across all 16 request sets from each of
three starting plans, four of 48 needed a coordinated change to stay
at four visits. These deliberately constructed examples say nothing
about how often a real reader would encounter the problem.

At 250 saves the checker placed 82 disjoint runs of length three and one
of length two between the endpoints. The method returned exactly 85
visits and 2 × 3⁸² shortest plans. It stores counts and next stops
instead of enumerating those paths. No marks are inferred from browsing
and no stop is evidence that anyone read a page.

### What if I keep changing my mind?

A supplementary [edit check](../../examples/check_route_edits.py) uses
seed 451007 and six labels in several writing systems. It generated 60
histories per length from six through 12 saves. For each history, it
reconstructed the requirements from individual strings and tested
every possible set of stops. Then it made 12 requests in succession,
including a request for every save followed by clearing the choices.
When an alternative was available the checker also moved a stop.

In 5,040 requests, 2,887 dropped at least one previous request and
964 followed a manual adjustment. All shortest counts, suggested stops,
45,360 per-save counts and 30,325 single-stop menus matched direct
enumeration. All four environments agreed on the inputs and output.
These are additional synthetic checks, separate from the first study.
See `route_edits` in [validation.json](validation.json).

## How close did the other pane get?

The fixed comparison gives the same source point to all methods. The
existing proportional link uses the fraction of the available root
scroll range. The second control fits a single line through the first
and last usable common points. Page Map fits straight segments between
consecutive accepted points, including the scroll limits at each end.
It aims 18% down the destination viewport. The automatic rule uses
unique matching text in page order and needs at least two reachable
interior pairs. It has no access to the test labels.

Measured errors below are absolute distances in CSS pixels at positions
withheld from fitting. Both directions count. The files also report
errors in destination viewports, extremes, unavailable positions and
counts by layout. A pause or refusal never counts as a correct landing.

| Geometry panel | Points | Proportional median / p95 | First and last median / p95 | Matched median / p95 |
| --- | ---: | ---: | ---: | ---: |
| [First layouts](alignment.json), changed automatic | 2,490 | 284.52 / 996.78 | 150.40 / 791.10 | 0 / 380.68 |
| [Uneven layouts](reflow.json), changed automatic | 13,762 | 259.60 / 1,105.65 | 143.63 / 923.02 | 38.97 / 527.54 |
| Same uneven layouts, only moves allowed by the pause rule | 10,991 | 247.08 / 879.04 | 137.06 / 631.04 | 34.47 / 145.96 |

**First panel.** 120 of 132 pairs could link. All 12 unrelated pairs
were refused. Many interiors had rigid offsets. The pooled median met
the planned halving target and the equal controls had zero error.
Reordered sections got worse at p95, from 3,171 to 3,177.47. On the
separate sparse manual example, p95 grew from 556.36 with proportional
scrolling and 540.78 with two points to 670 with the piecewise rule.

**Follow-up.** The [second plan](FOLLOWUP.md) introduced variable spacing,
changes in wrapping and deliberately misleading labels after the first
results were known. It used 32 layouts per family with seed 450627.
All seven automatic challenge families enter the pool, including the
misleading one. The halving target held. All 32 unrelated controls
declined. The automatic median in destination viewports was 0.398
for proportional, 0.227 for two points and 0.062 for matched scrolling.

The [paired results](reflow.json) first take the median difference
in error within each layout. Of 224 layout pairs, 220 improved against
proportional scrolling and 215 against the two-point control. The
mean of those median differences was 233.16 pixels saved against
proportional (exploratory 95% interval 215.42 to 251.98) and 130.33
against two points (120.56 to 140.77). These are percentile intervals
from 2,000 within-family resamples with seed 450628. They describe
the specified generator. The same underlying draws recur across
families, so the intervals should not be taken as independent evidence
from 224 websites.

**Important failures.** In the misleading family 256 of 856 anchors
matched the wrong section. Here p95 was 545.86 for matched and 409.49
for the two-point line. The different test with swapped sections had
a matched p95 of 3,949.24. Pausing limited the pooled automatic moves
to 79.86% of the comparable positions. It also withheld 66 of 1,994
points on identical layouts. Even after pausing the misleading family
had a p95 of 550.85. Check the two excerpts before accepting a link.

### Which matches are optional?

The [order review](CHOICES.md) was added after seeing these limitations.
It counts the longest orders consistent with the user’s manual pairs.
A pair can be fixed, required by every longest order, one of several
ties, possible at a cost in length or blocked by a manual pair. Prefix
and suffix lengths and counts make this possible without listing every
order. **Skip ties** retains the intersection, subject to the existing
reachability checks. An equally long alternative need not have equal
scrolling accuracy.

[Every permutation through six candidates](choices.json) was compared
with an independent subset search, both unconstrained and with every
possible single manual pair. All 201,602 labels in 30,240 trials
agreed. In 9,169 trials several orders tied. There were 9,993 selected
tied pairs and 11,578 alternatives. For 32 independent swaps the count
was 4,294,967,296, halved by fixing one choice. The 800-item boundary
also ran. These checks establish order ambiguity only. They cannot
resolve identical labels with different meanings.

### Measured browser movements

The [renderer test](../../tests/live_map_benchmark.py) drives both
the existing link and unrestricted matching in a real Qt split. It
measures from the named element to the reading line after settling.
It uses six synthetic pairs, two directions and six positions per
direction. Four positions are held out and two are known anchors.
Both controls see the same identifiers and geometry only at scoring
time. The translated pair uses four explicit manual matches. The
unrelated example must decline automatic matching.

On Python 3.12 and Qt 6.12, the [Windows widget](renderer-312-windows.json)
gave these results. The first two rows overlap. The second adds eight
manual positions to the automatic set.

| Withheld positions | n | Proportional median / p95 | Matched median / p95 |
| --- | ---: | ---: | ---: |
| Four changed automatic layouts | 32 | 466.02 / 892.52 | 0.48 / 748.48 |
| All five changed layouts | 40 | 522.48 / 1,074.52 | 28.48 / 742.48 |
| Swapped sections alone | 8 | 216.50 / 631.48 | 81.00 / 917.52 |
| [Offscreen](renderer-312-offscreen.json), all five changed | 40 | 558.18 / 1,113.50 | 28.50 / 742.68 |

The worst swapped miss increased. A lower median does not guarantee
a correct landing. [The full comparison](landings.json) includes both
original exploratory runs and every later configuration. The results
refer to these static fixtures only.

### What happens with the default pause setting?

The [pause test](PAUSES.md) followed the unrestricted measurement.
It kept the fixtures and thresholds. At each point it tried default
matching, proportional scrolling and unrestricted matching, in that
order. There are 216 observations per display. [Explore the layouts](PAUSES.html)
or inspect [the raw Windows](pauses-windows.json) and [offscreen](pauses-offscreen.json)
measurements. The first unsuccessful attempt is included separately.

| Display | Interior moves | Pauses | Proportional median / p95 on moves | Default median / p95 on moves |
| --- | ---: | ---: | ---: | ---: |
| Windows | 42 of 48 | 6 | 416.48 / 1,074.52 | 0.48 / 113.52 |
| Offscreen | 42 of 48 | 6 | 451.18 / 1,113.50 | 0.68 / 115.50 |

On each display all 24 known headings moved. Two interior positions
in the gap and four in the swap stayed put. On those six points the
Windows p95 would have been 662.48 with proportional scrolling and
917.52 with unrestricted matching. A withheld movement can be useful
or inconvenient. It contributes to neither column of errors in this
table. [The summary](pauses.json) includes the controls on both subsets.

Each successful default movement agreed with the unrestricted one to
within two pixels. A second full [Windows](repeat-windows.json) and
[offscreen](repeat-offscreen.json) sweep after the scrolling fixes
matched the first completed sweep apart from elapsed times. A renderer
can still change content after a measurement. No study here measures
human comprehension or establishes a general speedup.

## Development record

The [validation log](validation.json) retains the earlier runs. Each
row below is an attempt or checkpoint on Python 3.12. The complete
4.4 run was made on an unchanged copy before product edits. Counts
refer to finished commands. A started command without a result is
not counted as passing.

| Snapshot | Completed commands | Nonzero | Unit tests attempted | What happened |
| --- | ---: | ---: | ---: | --- |
| 4.4 first | 109 | 5 | 1,015 | Windows Cortex failures included a timeout and an explicit database or disk full error. The run was interrupted. |
| 4.4 partial retries | 10, then 12 | 4, then 1 | — | Stale sources, file locks and a migration timeout. The last retry failed during offscreen privacy cleanup. |
| 4.4 complete | 114 | 0 | 1,015 | Fresh disposable profiles and all commands repeated. |
| A | 32 | 1 | 1,088 | A unit test caught missing 4.5 release notes. |
| B | 20 | 1 | 1,097 | The Windows lesson lost its map during a stalled event loop. |
| D | 154 | 0 | 1,110 | Included a deliberate stall. |
| E | 161 | 0 | 1,126 | Included the new minimum reading plans. A later, separate sweep found a race. |
| F | 53 | 1 | 1,131 | Offscreen queue test stopped while establishing a starting position. The delayed native signal also prompted a separate drift check. |

Free space ran out during the first baseline. Some Windows failures had
other symptoms and cannot all be attributed to disk space. None of the
partial runs is substituted for the completed baseline. The accompanying
[development log](iterations.json) covers an earlier set of 153 focused
launches across 108 experiments through the initial graphics checks.
It has 38 nonzero results, including deliberate reproductions and test
harness failures. It is separate from the application matrix.

### Lost scroll requests and changes of driver

1. A long GUI stall could deliver a timeout before a reply already
   queued by Chromium. The measurement timer now reserves the final
   150 ms of the normal 4,500 ms budget to dispatch the reply. A stall
   can lengthen wall time. No scroll or script is submitted a second
   time. The test deliberately blocks the event loop and verifies that
   the controls still work.
2. One [offscreen attempt](stalled-offscreen.json) left the reverse
   manual probe `u6` at its starting position of 2,379. This invalidated
   the sweep, even though the other probes looked useful. A completed
   read was consuming a request that arrived after dispatch. The read
   now owns only its original request. With a reply deliberately held,
   the old version missed four movements per display. All four arrived
   with the change on each display. See `delayed_scroll` in
   [the offline evidence](offline.json).
3. A [late native signal](handoffs.json) arrived 119 ms after a
   reply and interfered with the setup for the next test. The fixture
   now waits for the previous signal. A separate reproduction used
   a steep change in scale. Reversing a pixel rounded by the follower
   shifted the initial pane by 26 pixels without further user movement.
   The session remembers just the last confirmed pair of positions
   and suppresses that echo on a role change. A real scroll, a change
   of layout or an explicit request can still move the other pane.
   The measured shift was zero after the fix. Both displays also
   completed three further sequences of 20 delayed movements each.

### Fractional scale on Windows

The first Qt 6.8.2 run at checkpoint G completed 167 commands. Nine
failed. Eight timed out in the same fixture while waiting for the
Qt pane height and the Chromium viewport to differ by less than two
logical pixels. One older Boards test timed out on a JavaScript reply
from a local dashboard while running offscreen. It did not reach a
verdict on the width of that dashboard. Its cause is unresolved.

The `qt_scale` section of [the record](validation.json) contains six
separate probes. On a 150% desktop the harness had used
`QT_SCALE_FACTOR=0.666667` to get close to 100%. This produced an
effective scale of 1.0000005. The widget height was 685 and Chromium
reported 687. Page Map read 687 too. The original test reproduced the
timeout. A diagnostic using the existing workflow's physical pixel
criterion passed on that same geometry. It was kept separate.

With the full-precision factor `0.6666666666666666` the original
fixture saw 686 in both places. With the scale override removed it
saw 685 in both. Both configurations also passed the separate safety
probe at 125% page zoom. The full 167 commands ran again in fresh
profiles using the same application and test files. Only the Windows
scale setting differed in the harness. The original nine failures
remain recorded. No test tolerances or desktop display settings were
changed. This does not establish that all fractional scales will pass.

### Late page loads in the Qt 6.8 offscreen run

At full precision the older Boards test passed. The full run completed
166 of 167 commands on the first attempt. One older UI test reported
that it had received no readable page. The same assertion failed twice
more before the unchanged command passed in another fresh profile. Its
two ten-second waits did not change. The three errors are recorded as
`trial45x-68`, `x68checka` and `x68checkb`. The Windows run passed.

The test and the `extract_readable_page` method have the same contents
as in 4.4. The older browser also timed out in a separate run, this
time while opening the dashboard before the article test. A 4.5 trace
also failed at the dashboard before reaching the article. We added Qt
signal listeners and kept observing for up to 30 seconds after judging
the dashboard. The original ten-second deadline still determined the
outcome.

| Profile | Dashboard at deadline | Observed completion | Test |
| --- | --- | --- | --- |
| 4.5 checkpoint | Loading | 38.42 s, app identity shown | Failed |
| 4.4 | Loading | 14.51 s, app identity shown | Failed |
| 4.5 checkpoint | Loading | Still loading at 40.03 s | Failed |
| 4.5 checkpoint | Complete | 4.50 s, app identity shown | Passed |

On that last run the article finished loading after 0.59 seconds and
the callback arrived by 0.67 seconds from the start of the article
step. The traces show late dashboard loads. They cannot establish
why extraction timed out on the earlier runs. Host load varied, and
these are individual diagnostic observations. They do not measure
relative browser speed.

After restarting, we compared the original 4.4 tree (A) and the final
4.5 tree (B) with the same unmodified test and Qt 6.8 offscreen plugin.
The sequence was A B B A B A A B, each in a new home and process.
All eight runs completed extraction, summary note saving and the quote
report. The test's waiting limits were unchanged. These whole commands
took 3.158 to 4.224 seconds each. The host had restarted since the first
attempts, so these times cannot be compared directly with the failures.

### Another Windows run on Python 3.13

With Qt 6.12.1 two commands in the first checkpoint returned errors.
The settings failure is described above. A separate benchmark
assertion checked both the active driver and the selected link. It
failed during the manual layout after the other five layouts finished.
That assertion alone cannot distinguish a change of pane from a change
of link mode. No partial measurements from the interrupted sweep enter
the results.

Two diagnostic runs traced the driver and checked link mode across
12 and 24 switches. The shorter run completed 72 landings. All 144
locations in the second run matched the Python 3.12 Windows benchmark,
apart from elapsed times. I could not identify the cause of the
original assertion failure. The original benchmark and all 1,137 unit
tests were repeated without instrumentation, using the same files and
a fresh test home. Both passed. The 144 measured locations agreed
with the Python 3.12 run. The first failures remain in `earlier_runs`.

### Development of the date chooser

While testing the compact dialog, an early screenshot showed a partly
hidden selection. The first five commands had exited successfully.
An added visibility check and a keyboard check exposed two further
problems in separate offscreen runs. One concerned horizontal space.
The other left the **Choose saves** button partly out of view after
a jump to the end of the review. The updated layout keeps that switch
and the selection visible. The five focused commands passed again,
including two themes, seven widths, both display modes and the earlier
unconstrained planner. See [the coordinated move](include.png).

### Pair review on the Windows desktop

We also removed the display override. The desktop reported a scale of
150%. The two environments here used Python 3.12 with Qt 6.12 and
Python 3.13 with Qt 6.8. The checks included the field guide lesson,
page safety, split navigation, version and history dialogs, date
selection and the reading plan. On Qt 6.8 the first
[pair review](../../tests/live_pair_review.py) failed after selecting,
changing, undoing and locating pairs. That assertion checks both
pages' positions, addresses, native history lengths and the empty
Page Map Back and Forward stacks together. It did not record which
of those conditions differed. All other first checks passed.

Two direct repeats of the original Qt 6.8 test passed. A trace that
checked six steps separately found the same two scroll positions of
170 and 340 CSS pixels throughout. A second type of trace recorded
the original reads, with window dimensions and event listeners added.
There were two individual runs, then groups of six and 18 cycles in
new windows with fresh profiles. Across those 26 cycles the positions
and native history lengths held, the map stacks stayed empty and
the listeners saw no scrolling, page resizing or dispatched move.
These traces add work and can affect timing. The first failure
remains unexplained.

### Number Trails at 480 pixels

The first packaging attempt ran 1,161 tests. One failed. When the
test switched to **Find fields** and narrowed the window to 480 × 550,
the horizontal scrollbar still had a range of 14 pixels after the
40 ms wait. Twenty repeats each on 4.4 and the same 4.5 code passed.
A second full unit suite passed all 1,161. This earlier build served
as a control. The next steps explain why its files were superseded.

Fifteen relevant inputs, including the dialog and the failing test,
still matched 4.4. We ran both trees through 21 resizes each, including
a 75 ms event-loop pause at different points. Letting the wide list
settle for 100 ms first showed no overflows. Narrowing right after
field discovery reproduced the problem on both trees. In six of the
21 cases per tree, the vertical scrollbar reduced the viewport to
430 pixels while the content was still 444 pixels wide. All had settled
at a second check 160 ms later. This reproduces the symptom without
proving that the first packaging run stalled at exactly that point.

We tried six layout strategies. Asking the scroll area to update
cleared the error by the next event, but all 21 Qt 6.12 offscreen
resizes in that first fix had a 14-pixel gap immediately after resize.
The final change updates the search controls and field list before
asking their scroll area for a layout. Only a shrinking dialog with
the list visible needs that extra work. It does not run unrelated
queued actions.

- The final version had no horizontal overflow immediately after
  resize, during any of 144 pauses, on the first timed reading or
  after settling across 168 resizes. Four Python and Qt combinations
  each used both display modes.
- The [new first-event test](../../tests/test_number_resize.py) also
  exposed the 14-pixel difference on 4.4 and the first 4.5 build on
  Python 3.12 offscreen. Both theme tests passed on the earlier
  versions. All three passed with the fix in all eight runs. The theme
  checks preserve the selected **Last departure** row and open the
  corresponding trace after narrowing and widening.
- The earlier resize test is unchanged. The separate measurements above
  used temporary test windows, with and without inserted delays.
  Windows and Qt can coalesce or delay layout events differently.

### First attempts with the final application

All four runs used the same 847 inputs, each in a separate folder.
We kept the first run for every combination. If a command failed we
scheduled a complete second run on a new copy of exactly those inputs,
with new homes and the same commands, limits and display scales.
Each run here has 176 commands. Time sums their elapsed seconds and
converts to minutes. It excludes copying the source.

| Python / Qt | First passes | First (min) | Second passes | Second (min) |
| --- | ---: | ---: | ---: | ---: |
| 3.12.10 / 6.12.1 | 164 | 43.5 | 176 | 17.8 |
| 3.13.14 / 6.8.2 | 174 | 34.4 | 176 | 17.7 |
| 3.10.22 / 6.12.1 | 176 | 18.6 | — | — |
| 3.13.14 / 6.12.1 | 176 | 18.3 | — | — |

- The 12 failures on 3.12.10 / 6.12.1 came from `basket.offscreen`, `basket.windows`, `missing.offscreen`, `missing.windows`, `ui.offscreen`, `split.offscreen`, `boards.offscreen`, `demo.offscreen`, `demo-probe.offscreen`, `workflow.offscreen`, `ui.windows`, and `boards.windows`.
- The 2 failures on 3.13.14 / 6.8.2 came from `basket.offscreen` and `missing.offscreen`.

The [validation log](validation.json) lists every original attempt
that needed another run in `earlier_runs`. The four complete passes
are under `environments`.

The first Python 3.12 run included a missed article callback, a
dashboard still loading when inspected and two timeouts waiting
for board highlights. Offscreen, the tab search did not return
the expected pair. The workflow check also failed to find two
documents. A separate demo missed its reports and highlights.
The smoke launch of the demo reported a failure without further
detail. The remaining four errors, and the two offscreen errors on
Qt 6.8, concerned background pages.

The host load varied. During the 3.12 run, two Windows observations
about 104 seconds apart reported four of eight processors parked,
the other four at 100%, and processor queues of 68 and 59. Before the
full repeats the queue measured three. These are snapshots, taken
outside the browser. We have no record of the scheduling of each
renderer at the moment of failure. The samples do not establish
why the failures happened.

### Background tabs on Python 3.12

On the first run of the final preview, Link Basket timed out
after requesting a new local article in a background tab. The fixture
uses `setHtml` with an example address. This was the step that makes
an earlier link confirmation stale. In Open Missing Tabs the test
timed out after confirming a pair of tabs served from the loopback
fixture. It required both pages to have advanced generations and
finished loading. Each timeout occurred on both displays. The waits
were 12 seconds. The first elapsed times below include the rest of
each failed command.

The comparisons used the same unmodified [basket](../../tests/live_basket_smoke.py)
and [workspace](../../tests/live_workspace_plan.py) tests on 4.4 (A)
and 4.5 (B). Each case ran in the order A B B A B A A B, once per
process in a fresh profile with the original limits. For each test
five relevant files and five browser methods, including the wiring
and the start and finish handlers, matched across versions.

| Tool | Display | First failure (s) | 4.4 passes | Passed times (s) | 4.5 passes | Passed times (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Link Basket | offscreen | 24.22 | 4 / 4 | 3.93 to 4.58 | 4 / 4 | 4.02 to 4.29 |
| Link Basket | windows | 54.30 | 4 / 4 | 5.88 to 6.99 | 4 / 4 | 5.98 to 6.16 |
| Open Missing Tabs | offscreen | 25.79 | 4 / 4 | 3.34 to 3.74 | 4 / 4 | 3.42 to 3.47 |
| Open Missing Tabs | windows | 22.82 | 4 / 4 | 5.10 to 5.38 | 4 / 4 | 4.99 to 5.31 |

All 32 additional attempts passed. The separate post-extraction
report lists each result in `paired_background_checks`. The
comparison includes the earlier product on the same machine. It
cannot establish why those first four attempts failed.

We also repeated each case in the order A B B A with signal listeners
and a timer, for 16 more observations. All 16 passed. The call to
replace the background article finished in 39 to 108 ms. From the
start of the workspace wait it took 148 to 276 ms for both pages to
satisfy the condition. All 24 background views finished hidden, active
and loaded at the intended fixture. The timer and observers can affect
the results. No 12-second deadline was extended to obtain a pass.

## Time and memory

### Optional tools

The [benchmark](../../tests/benchmark_maps.py) primes each function,
then times it five times and runs a sixth measured call under
`tracemalloc`. The table shows wall-clock medians and peak bytes in
the two traced calls. Inputs already exist. The numbers exclude Qt,
Chromium, disk reads, drawing, text extraction and the original pages.
See [the first set](resources.json) and [the final run](resources-repeat.json).

| Work | First (ms) | Final (ms) | First peak (bytes) | Final peak (bytes) |
| --- | ---: | ---: | ---: | ---: |
| Match 12 blocks and fit both panes | 0.191 | 0.158 | 7,912 | 7,912 |
| 1,000 projections on 12 blocks | 2.300 | 1.625 | 736 | 736 |
| Match 800 blocks and fit both panes | 8.953 | 6.096 | 607,328 | 607,328 |
| 1,000 projections on 800 blocks | 2.309 | 1.468 | 796 | 796 |
| Scan 6 saves, railway | 1.607 | 0.893 | 31,522 | 31,662 |
| Filter 21 paragraphs | 0.069 | 0.019 | 1,431 | 1,431 |
| Scan 250 saves, repeated text | 466.188 | 295.071 | 11,564,957 | 11,565,526 |
| Filter 320 paragraphs | 0.493 | 0.301 | 1,706 | 1,706 |
| Look up one section over 250 saves | 26.439 | 18.269 | 65,976 | 65,976 |
| Scan 100 saves, distinct text | 1306.946 | 842.228 | 36,223,043 | 36,219,885 |
| Filter 20,000 paragraphs | 255.254 | 165.965 | 9,686 | 9,686 |

The repeated input has 80,000 occurrences of 320 paragraphs.
The distinct input has 11,999,800 characters. These are different
stress cases, both synthetic. The index and the library search remain
separate. A projection here is arithmetic on an existing map. It does
not measure the delay between a wheel event and a repainted page.

### Picking the dates

The [date chooser test](route-costs.json) used 250 saves. It rotates
the order of the five cases. After one warm-up each case ran 50 times,
with a separate call for peak Python allocation. These are costs of
choosing a plan once the text, count histories and intervals are ready.

| Case | Visits | Median (ms) | p95 (ms) | Python peak (bytes) |
| --- | ---: | ---: | ---: | ---: |
| Endpoints enough | 2 | 21.723 | 26.331 | 17,344 |
| Groups of three, last group of two | 85 | 1.328 | 3.222 | 57,648 |
| Same groups, two visits requested in the first | 86 | 1.308 | 2.714 | 57,512 |
| Every date requested | 250 | 0.971 | 1.171 | 37,248 |
| Count changes every time | 250 | 0.851 | 1.381 | 33,496 |

The two-visit case was the slowest here. Without any interior
requirements, every earlier date can lead to every later one.
[The algorithm](../../octobrowse/reading_routes.py) considers all
31,125 possible forward jumps twice. When every date is required,
each save except the last has just one possible successor.

### How responsive were the large maps?

In [the largest live example](../../tests/live_map_limits.py) two
loaded test pages each have 800 headings. **Open** measures the
request through the ready check. **Strip** is the median of twelve
widget captures. **Filter** is the slowest of six calls to set the
search field. They include clearing it. Each run also checked a jump
to row 751 in the linked pane and invalidation on a document edit.

A separate filter ran over 20,000 saved paragraphs totalling
11,999,800 characters with no match. The counts came from an
existing map. **Ticks** counts deliveries of a 4 ms timer during the
search. **Gap** includes the start and end and gives the longest
observed interval between readings. The test also checks a replacement
query and closing a map with work outstanding. See `limits` in the
[four final runs](validation.json).

| Python / Qt | Display | Open (ms) | Strip (ms) | Filter (ms) | Full miss (ms) | Ticks | Gap (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3.12.10 / 6.12.1 | windows | 265.41 | 0.54 | 23.97 | 1369.61 | 100 | 39.11 |
| 3.12.10 / 6.12.1 | offscreen | 162.09 | 0.57 | 14.23 | 478.05 | 39 | 17.29 |
| 3.13.14 / 6.8.2 | windows | 267.67 | 0.59 | 26.99 | 966.60 | 80 | 17.33 |
| 3.13.14 / 6.8.2 | offscreen | 137.54 | 0.32 | 13.48 | 1638.65 | 125 | 30.60 |
| 3.10.22 / 6.12.1 | windows | 240.80 | 0.38 | 17.47 | 993.27 | 76 | 19.21 |
| 3.10.22 / 6.12.1 | offscreen | 203.09 | 0.31 | 11.48 | 801.99 | 67 | 18.96 |
| 3.13.14 / 6.12.1 | windows | 179.55 | 0.47 | 16.68 | 1008.03 | 77 | 19.31 |
| 3.13.14 / 6.12.1 | offscreen | 277.94 | 0.43 | 14.54 | 643.27 | 59 | 16.94 |

A timer continued to run during each search. User input latency was
not measured. These are individual observations on one computer.

An early [drawing comparison](drawing.json) used two builds of the
new strip. [It now reuses a pixmap](../../octobrowse_ui/map_ribbon.py)
for the marks when the layout is unchanged. On Python 3.12 the median
of the last eleven captures fell from 38.798 to 0.575 ms on Windows
and from 35.010 to 0.370 ms offscreen. The first Windows capture still
took 40.214 ms with reuse. Each configuration ran once. The Windows
full-miss search in the same trials took 900.20 ms before the change
and 1,035.44 ms afterwards. Capturing a widget does not include the
full cost of displaying a web page. The results only support reusing
the drawing of unchanged marks.

### Memory on an unused dashboard

On Windows, six orders of three launches compared two 4.4 controls
(A and B) with 4.5 (H). Each process used a new home, the same
1200 × 780 window, Python 3.12 and Qt 6.12. The measurement came
500 ms after the local dashboard was ready. This covers just the
browser parent. Chromium subprocesses, packaged startup and memory
during use of the tools are outside this test.

| MiB | 4.4 A | 4.4 B | 4.5 H | Paired change | Range of changes | Control difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Working set | 269.93 | 269.84 | 268.95 | -1.08 | -24.16 to +0.21 | 1.06 |
| Private bytes | 200.40 | 200.11 | 199.48 | -0.77 | -8.87 to +0.25 | 1.19 |
| Peak working set | 269.93 | 269.84 | 269.50 | -0.53 | -25.70 to +0.38 | 1.06 |

Version columns show medians. Each change compares 4.5 with the mean
of the controls in that round. The last column gives the median absolute
difference between the controls. All 18 processes imported the same 47
OctoBrowse modules. None imported any of the 26 added modules. The
individual samples are in `supplemental_checks.idle` of the separate
local verification report.

The median private byte change was smaller than the median gap between
the controls. For the working set the two differences were close.
A few observations were far from the others. These small samples do
not show a reliable reduction in memory use.

### Comparing 4.4 and 4.5

The [paired study](compatibility.json) and its [repeat](repeat.json)
used the same scripts, language data and query order. The older
version went first in the opening pair of each group. The order then
alternated. Each version ran in its own processes. Each new dashboard
had a disposable profile. The first launch used a fresh Python bytecode
cache. It does not measure a cold system disk. The following six pairs
give the warm medians. Each backup row is a median of two pairs.
Medians for the individual phases need not sum to the total.

| Work | 4.4 first | 4.5 first | 4.4 repeat | 4.5 repeat |
| --- | ---: | ---: | ---: | ---: |
| First dashboard (ms) | 6008.74 | 3602.61 | 1780.05 | 1764.81 |
| Warm dashboard (ms) | 1144.46 | 1132.26 | 1149.80 | 1137.47 |
| Import (ms) | 334.50 | 337.19 | 323.62 | 329.44 |
| Construct and show (ms) | 357.71 | 358.10 | 354.30 | 358.31 |
| Load after showing (ms) | 448.80 | 433.13 | 467.38 | 429.99 |
| Seed library (s) | 2.713 | 2.868 | 2.772 | 2.968 |
| Write and check (s) | 0.302 | 0.302 | 0.310 | 0.308 |
| Read (s) | 0.176 | 0.177 | 0.175 | 0.173 |
| Protected write and check (s) | 1.088 | 1.023 | 1.053 | 1.052 |
| Protected read (s) | 0.520 | 0.518 | 0.534 | 0.523 |
| Restore (s) | 0.247 | 0.274 | 0.287 | 0.263 |
| Undo (s) | 0.185 | 0.195 | 0.216 | 0.196 |

On the backup fixture, 250 copies across 50 sources held 12,000,000
characters. Reopening gave an exact round trip, repeating the operation
added no copies and undo left none. Each plain archive had the same
hash and size (12,041,641 bytes). The protected copies were
each 12,041,696 bytes and yielded the same material after
decryption. Protected files themselves need not be byte-identical.

### Search

Each cell in milliseconds is the median of six totals. Each total covers
17 warmed queries on 5,000 synthetic library records in memory. Each
percentage is the median change in the six individual pairs. A positive
change means more elapsed time. All 24 search runs agreed on the result
digest, including tests for empty and malformed queries. These tests
measure the existing library index, separate from Revision Map.

| 17 queries | 4.4 (ms) | 4.5 (ms) | Change | 4.4 again | 4.5 again | Change again |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| FTS5 / ASCII | 194.51 | 194.08 | +1.43% | 178.32 | 178.67 | -0.33% |
| FTS5 / Unicode | 239.67 | 238.19 | +0.80% | 221.25 | 224.29 | +0.07% |
| LIKE / ASCII | 461.15 | 461.02 | +0.56% | 425.78 | 424.82 | +1.06% |
| LIKE / Unicode | 736.70 | 728.56 | -0.14% | 678.12 | 682.16 | +0.56% |

### Checking normal timing variation

A [third experiment](timing.json) used two identical 4.4 source copies
(A and C) and a 4.5 copy (B). It ran the six possible orders twice for
warm dashboards and once for backups. The first launch of each copy
is recorded separately. The table gives medians. In each round, change
is the percentage difference between B and the mean of A and C. The
control gap is the absolute difference between A and C as a percentage
of that same mean. It gives a sense of variation on this machine. It
is neither a threshold for accepting a regression nor a confidence interval.

| Work | 4.4 A | 4.5 B | 4.4 C | Change | Control gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Warm dashboard (ms) | 1242.34 | 1175.89 | 1183.88 | +0.19% | 4.44% |
| Import (ms) | 329.83 | 336.85 | 334.98 | +0.80% | 4.63% |
| Construct and show (ms) | 370.52 | 363.72 | 365.63 | -1.91% | 4.86% |
| Load after showing (ms) | 532.58 | 464.52 | 464.93 | -1.03% | 12.99% |
| Seed library (s) | 2.775 | 2.811 | 2.697 | +4.27% | 6.90% |
| Write and check (s) | 0.300 | 0.286 | 0.301 | -4.39% | 5.67% |
| Read (s) | 0.165 | 0.165 | 0.176 | -4.07% | 6.70% |
| Protected write and check (s) | 1.037 | 1.037 | 1.035 | +0.10% | 1.68% |
| Protected read (s) | 0.509 | 0.504 | 0.518 | -1.69% | 1.82% |
| Restore (s) | 0.247 | 0.262 | 0.278 | -7.46% | 19.36% |
| Undo (s) | 0.188 | 0.186 | 0.189 | -2.71% | 1.74% |

### Why check the call order?

Preparing the backup library took longer with 4.5 in both paired
studies. The effect also appeared in the three-copy experiment,
where the median difference between the two 4.4 copies was larger.
Restore and undo changed direction between runs. Search time varied
by query group. We have no general speed claim. In particular, the
seeding difference is still unexplained.

To check whether these tasks did more work in the new Python code,
I recorded calls in four fresh processes outside the timing trials.
Both versions returned the same search result digest and the same
plain backup digest. They loaded the same local module names and
made the same number of calls in the same order. All 11 local backup
modules matched byte for byte. Of the six local library modules only
`octobrowse/version.py` differed.

| Task | Files called | Distinct call labels | Calls per version | SHA-256 of ordered labels |
| --- | ---: | ---: | ---: | --- |
| Search | 6 | 50 | 3,401,190 | `1381b4e0fe0426580e85b89cf73ca0e680cbede572ea1db10d3ac951f78dad24` |
| Backup | 7 | 70 | 313,628 | `7edf4069e9af5466329577bdb35cf6d5bfd3ad7643a9264e01ff78fb6951561d` |

To repeat this diagnostic, start in each source root with a temporary
home and CPython 3.12.10. Use `-I -B`, adding `-S` for search. Load
[the library program](../../tests/benchmark_library_window.py) or
[the backup program](../../tests/benchmark_saved_pages.py) by its
absolute path with `runpy.run_path`. Enable `sys.setprofile` around
`sample(Path.cwd())` or `capacity(Path(tmp), protected=True)` with a
fresh temporary directory. Count Python `call` events on the invoking
thread whose filename is in `octobrowse/`, `octobrowse_ui/`, `main.py`
or `alpha.py` under that tree. Hash each label in turn, encoded as
UTF-8 with a single space between the relative filename (forward
slashes), `co_qualname` and `co_firstlineno`, followed by LF.

These labels omit arguments, results, generated code without a local
filename, module setup before profiling and native work such as SQLite
and filesystem calls. Identical sequences leave room for differences
in those operations, system load and elapsed time.

## Windows preview

An early packaging run stopped at the failing field-list test. On
the second attempt, the folder and portable variants matched their
source inventory, and three folder startup checks passed. The last
log entry precedes a Windows restart. There was no verdict for the
portable launch, and no installer was produced in this attempt. This
earlier executable and its scratch directory stayed outside the
delivery. The results below refer to the rebuilt version that adds
the resize fix.

### Portable launch and temporary files

The rebuilt application passed all 1,164 tests. The first attempt at
release verification checked both executable formats against the
same 183 application sources, 12 assets, 2,659 runtime files and 14
embedded entries. The three folder starts passed. The first portable
launch displayed a warning about removing its temporary directory and
the verifier timed out after 180 seconds. We did not get an exit code
for that application run.

Windows Restart Manager listed XtaCache as a holder of files in that
test directory. The 47 remaining files, 280,907,728 bytes, matched
the corresponding runtime paths, lengths and SHA-256 values in the
folder application. A later check found the same files and no holders.
The service was left running. This was the extracted program itself,
separate from the disposable browsing profile.

We verified the same executable hash and all 847 build inputs,
then ran the complete verification again in a fresh temporary home.
The four startup checks and 16 other launches passed with the same
deadlines. That covers both formats and nine modes, with two extra
starts of the folder program. The clean run left no extracted runtime
directories. The first timeout is included in `packaging_attempts` of
the local post-extraction report. The [build diagnostics](distribution.json)
compare the warnings from compilation and the launch counts from
the complete repeat. On this ARM64 machine, an x64 portable launch can
still leave program files or show a warning when closing. Allow room to
unpack the full runtime. Leave temporary folders in use alone.

### What was in the packages?

The [local build record](windows.json) describes two unsigned x64
files built with Python 3.12.10. Both report version 4.5.0.0.

- `OctoBrowse-4.5.exe`, 203,496,278 bytes, SHA-256
  `e4a0e41671a7ed92014c97ddcef124558a7ab5d43a2102101d29ca203e7e2aae`.
- `OctoBrowse-4.5-Setup.exe`, 146,590,490 bytes, SHA-256
  `0eb68c68521fd8b0c209f5fdc46777d802d9fdd047400c8b56791b521381d320`.

The [folder comparison](distribution.json) checked 2,660 files in
each version. Of those, 2,658 matched 4.4 byte for byte. The application
executable grew by 221,942 bytes. The Python library ZIP was different
but all 155 member names and contents matched. Neither package lost
a runtime path. Each PyInstaller build produced 94 warnings matching
the earlier checked distribution, including unresolved Windows system
libraries. The smoke checks cover the listed paths through the app.
A matching warning count cannot establish that an untested feature
will find every dependency.

### What ran on Windows?

[Inno Unpacker 2.67.11](installer.json) checked the archive and extracted
the application into a fresh directory. All 2,660 names and content
hashes matched the folder build, totalling 492,132,602 bytes. There
were no hard links to staging. Setup itself was never launched.
Installation, shortcuts, file associations, registry changes and
uninstallation remain untested.

The table shows seconds per command. Each cell is a single process,
including the self-test and shutdown. For portable files the time
includes unpacking and cleanup. The [path test](paths.json) used
`Portable (Été 42) • 港 Δ` and a separate Unicode temporary path. Where
applicable it supplies both the demo and test flags. These are extra
tests on the Windows plugin, separate from the build checks.

| Mode | Extracted (s) | Folder (s) | Portable (s) | Unicode path (s) |
| --- | ---: | ---: | ---: | ---: |
| `--smoke-test` | 5.860 | 4.212 | 15.550 | 16.188 |
| `--workflow-smoke` | 10.777 | 7.737 | 24.332 | 25.016 |
| `--demo-smoke` | 2.277 | 2.286 | 16.976 | 15.125 |
| `--cortex-smoke` | 2.703 | 2.677 | 15.254 | 14.297 |
| `--trails-smoke` | 2.218 | 2.239 | 11.845 | 11.109 |
| `--temporary-smoke` | 1.249 | 1.214 | 13.813 | 10.140 |
| `--timeline-smoke` | 2.103 | 1.954 | 12.289 | 11.719 |
| `--numbers-smoke` | 2.026 | 1.967 | 13.223 | 12.547 |
| `--map-smoke` | 2.817 | 2.924 | 20.921 | 14.765 |

All 36 commands returned zero. In the Unicode path runs, no temp
files, browsing profile or preference files remained in the checked
directories. There were three or five files in a graphics cache per
test. The checks do not establish absence of writes elsewhere on the OS.

In a separate [temporary copy](fallback.json), each of the eight
non-Cortex modes ran successfully without the model and native
library. The Cortex self-test failed without the required model,
ran with the model alone, failed when native support was required
but absent, and passed with the native library restored. Those
are 12 outcomes including **two expected failures**.

### Disposable profiles and earlier studies

[Three more rounds](offline.json) launched all nine modes from source
under both the Windows and offscreen plugins. In 54 independent test
homes, every process returned zero. The [session check](../../packaging/verify_sessions.py)
found no matching profile or preference path and no scratch files
immediately after exit or 350 ms later. It inspects specific directories
and names. It does not inspect the entire filesystem.

[Holding a test file open](../../packaging/verify_locks.py) for 0.45
or 2.1 seconds delayed cleanup to 0.55 or 2.25 seconds. With a lasting
lock, cleanup stopped after 5.24 seconds with the held file still there.
The other test files were gone. After release the test directory could
be cleaned in all cases. These tests concern disposable browser data.
The portable runtime issue above affected a different directory.

The same [offline record](offline.json) lists 17 earlier checks,
including Cortex experiments, the offline lesson, quote histories and
transfer planning. The cases completed and the audit rejected 40
altered inputs while accepting the two unchanged controls. Replaying
the earlier research does not establish an improvement in model quality.

### Demo launchers and repeatability

The [additional checks](offline.json) include 32 recorded selections
across seven Windows launchers. They cover version fallbacks and
the Python path. The test used a program that reports the command
it received. The table above covers launching the actual browser.
The local Windows PowerShell 5.1 and PowerShell 7 tests simulated
success and failure at each of the 18 new Windows CI steps, with
38 outcomes in total. The [walkthrough](README.md) check exercised
all 14 shell examples and the Python example separately. No hosted
CI run is implied.

The source ZIP includes the test reports and this document. The separate
local `OctoBrowse-4.5-verification.json` records checks on the original
preview ZIP. The release ZIP includes updated documentation and has
its own checksum. The application and Windows binaries are unchanged.

## Check the downloads

Use the six named assets from the [4.5 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.5).
Keep the original filenames together in one folder. The named
`OctoBrowse-4.5-source.zip` is the reproducible Windows source bundle.
GitHub’s automatic source archives have different bytes.

Compare the three downloads against a trusted copy of `SHA256SUMS.txt`.
For example, in PowerShell, run `Get-FileHash -Algorithm SHA256 .\OctoBrowse-4.5*.exe`
and `Get-FileHash -Algorithm SHA256 .\OctoBrowse-4.5-source.zip`.
A checksum alone cannot authenticate the publisher.

For the complete check, also download `OctoBrowse-4.5-build-manifest.json`
and `OctoBrowse-4.5-source.zip.sha256`. Extract the named ZIP into that folder.
From the extracted `OctoBrowse-4.5` source root, with all six files one
directory above, run

```bash
python -I -S -B packaging/verify_maps.py --artifacts ..
```

If the downloads are elsewhere, replace `..` with that folder.
The check compares the extracted files with the ZIP, verifies the
application inputs against the manifest and hashes both Windows programs
without launching them.

## Reproduce the checks

Start at the source root with a trusted, extracted 4.5 tree and Python
3.10 or later. I used 3.10, 3.12 and 3.13. Run without `-O`. The first
group uses the standard library.
The [validator](../../packaging/verify_maps.py) checks recorded results.
The [controls](../../packaging/check_map_controls.py) modify in-memory
copies to test whether the validator rejects them. The validator
accepted all 11 unchanged controls and rejected all 167 altered copies.
Neither command reruns a Windows build or reproduces the original
timings.

```bash
python -I -S -B packaging/verify_maps.py
python -I -S -B packaging/check_map_controls.py
python -I -S -B examples/check_revisions.py --verify
python -I -S -B examples/check_context.py --verify
python -I -S -B examples/check_reading_plan.py --verify
python -I -S -B examples/check_reading_routes.py --verify
python -I -S -B examples/check_route_edits.py --verify
python -I -S -B examples/check_alignment.py --verify
python -I -S -B examples/check_reflow.py --verify
python -I -S -B examples/check_choices.py --verify
python -I -S -B examples/check_landings.py --verify
python -I -S -B examples/pause_report.py --verify
python -I -S -B examples/check_timing_controls.py --maps --verify
python -I -S -B examples/check_timeline_compatibility.py --maps --verify
python -I -S -B tests/benchmark_maps.py --verify
```

The [README](../../README.md#install) covers dependencies for the
desktop runs. Run these on a graphical desktop. The example launchers
use test pages and temporary profiles. For an interactive walkthrough
run `python main.py --map-demo`. Ordinary launches can use your
existing profile.

```bash
python -B -m unittest discover -s tests -v
python -B main.py --map-smoke
python -B tests/live_map_smoke.py
python -B tests/live_map_safety.py
python -B tests/live_pair_review.py
python -B tests/live_map_queue.py
python -B tests/live_map_lesson.py --stall
python -B tests/live_revision_smoke.py
python -B tests/live_reading_plan.py
python -B tests/live_reading_routes.py
python -B tests/live_journey_smoke.py
python -I -B examples/check_field_guide.py
python -I -B examples/check_reading_exercise.py
python -B tests/live_map_benchmark.py --output measurements.json
python -I -S -B examples/check_landings.py measurements.json
```

The [complete list](validation.json) includes additional legacy and
profile comparisons. It uses placeholders for older checkouts.
The [Windows workflow](../../.github/workflows/quality.yml) gives the
CI commands. With the installer, portable EXE and original source ZIP
together in a folder, add `--artifacts` and its path to the first
command. Run it from the corresponding extracted source.

### Repeat the timing experiments

Supply a trusted 4.4 tree at the path below. Both compatibility programs
**execute code from both trees**. Choose new output names for every
repetition. Run one command at a time. The Windows timing trials used
the `windows` plugin, `QT_SCALE_FACTOR=0.666667` and a clean profile
for each launch. Cache warmth, emulation and other workloads matter.

```bash
python -I -S -B tests/benchmark_maps.py
python -I -S -B examples/check_reading_routes.py --timings
python -I -S -B examples/check_timeline_compatibility.py ../OctoBrowse-4.4 --output pairs-1.json
python -I -S -B examples/check_timeline_compatibility.py ../OctoBrowse-4.4 --output pairs-2.json
python -I -S -B examples/check_timing_controls.py ../OctoBrowse-4.4 --maps --output controls.json
python -I -B packaging/verify_sessions.py --rounds 3 --strict-scratch --output build/session-check-4.5
```

Keep the command outputs and any failures with the environment details.
A different display scale can change the measured geometry.
