# OCTO-CORTEX · A local research session

Look up a question across selected pages, return to the exact words that
matched, then decide which evidence to inspect. Start in **Data → Cortex
Research Lab** or search **Ctrl+K** for `Cortex`. The Lab is optional.
Opening the dock offers a choice. No article is read until you select it.

[4.1 changes](../../RELEASE_NOTES_v4.1.md) · [Interactive report](REPORT.html) · [Study results](RESULTS.md) ·
[Model card](MODEL_CARD.md) · [Reproduce](REPRODUCE.md) ·
[Validation and failures](LEDGER.md) · [Credits](SOURCES.md)

## Try

Use the unsigned [4.1 Windows x64 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.1) or
[install the desktop dependencies](../../README.md#install) with Python
3.10+ and Qt WebEngine 6.8+. In the source directory, start this lesson.

```powershell
python main.py --cortex-demo
```

For the Windows portable build, use `.\OctoBrowse-4.1.exe --cortex-demo`
from PowerShell in your download folder. The **Temporary lesson** badge
identifies the disposable profile. The sample opens two fictional articles
and supplies a third, identical reprint as an additional source. The
illustration, text and sample questions are local. Files you deliberately
download or export to another directory remain there.

1. In **Explore**, the question is already filled in. There are three
   sources and nine passages. **Read article** puts a highlighted passage
   in context. Switch from **Original** to **Cortex** and inspect how
   the matching terms, nearby words and original position inform the order.
2. In **Compare**, the register says **42** and the newsletter **37**.
   The first count includes the outer rocks. The second covers the jetty.
   This scope difference can explain the totals. A flagged number alone
   cannot establish that either source is wrong.
3. Choose **Repeated reporting**. The bulletin repeats the newsletter
   verbatim. It adds a publication, without adding an independent count.
   **Source timeline** shows dates, versions and the complete fingerprints.
4. In **Next evidence**, leave **Coverage first** selected and choose
   **Inspect next** twice. Check the original tally sheet and whether
   both counts include the outer rocks. **Undo last** returns one step.
   The suggestion never opens a link.
5. In **Visual preview**, choose the register and **Create preview**.
   Try **Night**, 19 px, or a new typeface. Toggle **Quote**, choose
   **Undo**, then **Defaults** and **End preview**. The article remains
   unchanged. A preview is a reading aid and has no source export.
6. **Model lab → Run offline check** tests the installed model against
   twelve reference vectors. Choose a benchmark panel for archived
   results. The chart does not measure your current page or your computer.
7. Back in **Explore**, choose **Original**, type `Harbor nesting pairs`
   and press Enter. Select the third passage. Open
   [Compare rankings…](REVIEW.md) and check **Moved only**. Why did
   the passage drop from third to seventh? Read the quotation, then
   choose **Show in Explore**. This preserves the current analysis.

![Two tally scopes and a repeated report](../images/harbor-compare.png)

**Try offline lesson** in an existing window uses the same fictional
passages in the current Lab session. It does not replace a personal
selection. To use the illustration and isolate the whole profile, launch
`--cortex-demo`. For the original board sample, keep using `--research-demo`.

## Select and inspect an article

In a standard tab, choose **Enable for this window**. Open the desired
public article yourself. Choose **This page** once per loaded tab. For
saved text use **Saved copy**. The chooser fetches version metadata only.
Filter by title or address. Ctrl or Shift selects multiple versions.
**Select previous too** pairs an edition with its predecessor when both
are in the filtered list. Confirm to read the selected versions. A changed
library or a rejected version stops that addition as a group. Remove a
source from the session without deleting the original.

Give a source an explicit primary or secondary label only if you have
grounds to do so. **Unspecified** is the default. Neither site popularity
nor a model determines trustworthiness. Type a non-sensitive question
and press Enter. Use quotes for a literal phrase. A suggestion explains
its match. **Full context** shows the quote in the captured text.
**Show in source** focuses a matching live tab and scrolls to the block,
or opens the exact stored version in Saved Pages. **Explore** on either
comparison card selects its quotation. No new domain opens.

A citation identifies its source by window session, a per-source key,
kind, revision or live document generation, and a hash of the canonical
address, title, captured text and available date. The citation adds the
half-open span `[start, end)` in Unicode code points. Live text collapses
whitespace and uses paragraph boundaries, so these are offsets in the
captured article, not byte positions in HTML. Qt highlight positions
account for UTF-16 and CRLF. The timeline separates capture time from
a saved timestamp or supplied date. It does not infer publication dates.
A fingerprint detects a changed copy. It cannot authenticate a publisher.

**Compare** links exact and similar wording, shared terms and candidate
differences in numbers, dates or negation. Check scope, units, quotation,
date and context. Review the quoted passages even if the graph finds
nothing. Up to 64 short, typed comments can accompany passage pairs.
A user annotation, an interpretation and an unverified draft are distinct
from observed text. **Keep here** holds them until the analysis changes.
Use an empty entry to remove a comment. Existing Notes and Research Boards
remain the place for durable work. **Compare live panes** passes two current,
eligible articles to the original split and text comparison. It respects
an existing pair and fullscreen constraints.

### Compare any two returned passages

When automatic links miss a detail, select an excerpt in **Explore** and
choose **Compare…**. That excerpt stays in A. Filter by a source name,
address or phrase, then use the arrow keys to choose B. **Choose A** lets
you change the first quotation while keeping B in place. **Swap** exchanges
their positions. You can also start from **Compare → Choose two passages**.
This works for two parts of one article, two versions of a saved page and
even a question marked **Insufficient evidence**. It never adds a graph
edge, changes a score or counts as a vote.

![Manual pairing of a field register and a newsletter](../images/harbor-manual.png)

**Unshared words** highlights word occurrences whose spelling is absent
on the other side. It ignores case and punctuation. The highlights are a
visual aid for both automatic and manual comparisons. They do not interpret
meaning, units or direction of change. Segmentation can be coarse in scripts
without spaces. Read both original contexts. Comments belong to the ordered
pair and the chosen comment type. Swapping back restores a kept comment.
The pair, filter and comments clear when the analysis changes.

### Inspect the remaining evidence and preview the source

**Next evidence** proposes a passage based on uncovered terms and
non-repetition. **Rank order** and **Original** offer alternative controls.
Set a budget of 1–12 inspections, initially four. Only **Inspect next**
spends a step. The map shows term coverage. It cannot establish truth or
evidence sufficiency. **C1 · experimental** requires native PICO order,
is limited to the first four steps and yields to coverage for repeated or
unmatched suggestions. The Lab can stop early when nothing distinct matches.

Choose **Distinct rank** to follow Explore order while skipping inspected
wording groups. Pick a grouped match and press **Compare** to read it
beside the earlier quotation. Both keep their own source information.
This does not spend a step. You can inspect alternatives even at the
limit. A group can include near matches with important differences.
See [the reprint lesson and measurements](REPRINTS.md).

For two questions, use two question marks or separate two phrases with
`||`. Choose **Review two questions…** in Explore and verify the split
before pressing **Check separately**. This uses the same returned
passages, remaining budget and a separate Cortex ranking for each
part. An unsupported joint result stays visible. Try the [step-by-step
example](TWO_QUESTIONS.md) or inspect [the missing-article control](REPORT.html#inspect).

![Read-only original and restyled copy of the same article](../images/harbor-preview.png)

The preview uses two native text documents with no active HTML, remote
resources, forms or new permissions. It offers fixed typefaces, sizes
13–28 px, line spacing 100–200%, four margins, four contrast choices,
quotation focus, 8,000-character sections and 16 steps of style undo.
Live copies require their original active tab. The preview closes on
navigation, reload, a renderer failure, switching browser tabs, a changed
analysis, closing the Lab or turning it off. Appearance has no durable
state. Existing Reader View, site styles, filters, upscaling and saving
continue to act on their original inputs.

## Controls and defaults

| Control | Initially | Effect |
| --- | --- | --- |
| Lab | Off per window | **Enable for this window** or explicitly request the lesson |
| Passage order | Original | Use the existing lexical score, deterministic Cortex, or experimental PICO |
| Compare rankings | Closed | Review positions without switching order. Include PICO on request |
| Inspections | Coverage first | Choose another strategy or change the inspection budget |
| Learn from my votes | Off | Accept only explicit feedback on a displayed suggestion |
| Pause learning | Off | Stop accepting votes without resetting past counts |
| Use saved preferences | Off | Select the separate numeric sidecar instead of this window's temporary counters |
| Adjustment | No adjustment | Choose Simple decay or experimental LANTERN for Cortex or PICO |
| Visual preview | Off | Create a copy for one source and document context |
| Model probe | Idle | Run locally on demand, with bundled inputs |

On **Learning**, select the profile or a named workspace scope. **Helpful**
and **Not helpful** update both counter sets so they can be compared.
**Dismiss** spends a receipt and leaves counters unchanged. A vote requires
the displayed passage, the same source generation, current question and
scope, a standard profile and an unspent receipt under ten minutes old.
Reanalyze to see an adjustment. The panel shows static and adjusted
positions, the cue, counts and scores. Turning off voting or pausing stops
updates. Choose **No adjustment** to stop applying existing votes. The
original ranking never moves. **Export aggregate counts** writes a new
JSON file only when requested. Its fields are schema version, total votes,
used and differing buckets, and the largest absolute magnitude.

| Keys | Where |
| --- | --- |
| Ctrl+K, then Cortex | Open the Lab from the existing command palette |
| F1 | Existing searchable shortcut list |
| Tab / Shift+Tab | Move through controls and return from read-only text |
| Enter | Analyze a question, activate a list item or keep a comment in its field |
| Arrows / Space | Choose items and activate buttons or toggles |
| Ctrl+Home / Esc | First visible ranking row / close the comparison |
| Ctrl / Shift + click | Select multiple saved versions |
| Ctrl+Alt+R / Ctrl+Alt+H / Ctrl+Alt+N | Existing boards, highlight and note actions |
| F9 / Ctrl+Alt+B | Existing Reader View and Saved Pages backup |

No new global shortcut is registered. Resize the bottom dock vertically,
drag it to the top or float it. At smaller sizes individual tabs scroll so
the tab switcher and **Turn off** stay available.

## Privacy

* **Only selected, public, non-sensitive sources.** A live capture checks
  the active standard profile, page, address, load and generation. Sleeping
  tabs stay asleep. Explicit capture uses a fixed isolated-world reader
  on the top frame. It excludes controls, forms, editing surfaces,
  dialogs, subframes and common hidden or sensitive regions. It skips
  closed disclosures and their summary controls. Open article text remains
  eligible. The reader checks individual ARIA role tokens even with
  mixed case, whitespace or fallback roles. A change of role or open state
  invalidates the capture. Common sign-in,
  token, payment and authentication indicators stop capture. Filters are
  conservative heuristics and cannot detect every secret displayed as
  article text. Saved versions have only stored text and metadata, without
  the original DOM. Do not select sensitive sources or type credentials.
* No question or preference is sent into the page. No page text is executed.
  A small observer watches for invalidation only on selected live sources.
  The app periodically checks current bindings while the selection exists.
  A page can observe an explicit jump or a user-initiated action in the
  original browser. Ordinary page networking, explicit cloud summaries,
  extensions and trusted Python tools have their own existing boundaries.
  The Lab has no telemetry, uploader, sync, cloud API or autonomous browser
  actions. No browser database is used to train any model.
* Changing the question or sources supersedes prior jobs. A changed,
  closed, sleeping, crashed or navigated live source expires. Stored
  versions are rechecked on library revisions and before use. Switching
  to a private tab closes the Lab. Private tabs cannot open it. Closing the
  Lab or **Turn off** drops the selection, queries, receipts, annotations,
  current preview and session votes. This is application cleanup, without
  a guarantee of secure erasure from process memory or OS paging.
* **Use saved preferences** reads a separate file under the standard
  profile directory. It never silently transfers session votes. Each
  newly accepted vote writes only numeric counters and schema metadata.
  A numeric workspace key is derived from the local workspace ID. Scope
  is a manual choice, independent of automatic browsing behavior. The
  file is unencrypted, at most 2,048 bytes across five scopes with eight
  cues each. It contains no URL, question, page text, receipt history,
  timing trace or workspace name. A simultaneous update stops stale
  writers. A damaged or unknown file disables saved feedback without
  silently replacing it. Deliberate diagnostic exports remain where saved.

## Install, upgrade and rollback

The desktop requirements and entry points (`main.py` and `alpha.py`)
are unchanged. Windows one-folder, portable and setup candidates target
x64. The app source also runs without the optional adapter. Both executable
formats and the installer are unsigned. Verify the local checksum report
before use. The x64 process was exercised on an ARM64 Windows host under
emulation. Native ARM64 packaging is untested.

1. Close other builds before using a normal profile. For a trial, prefer
   the isolated lesson. A portable executable in normal mode still uses
   the normal profile. Back up Saved Pages and use **Data → Research Backup**
   for notes and boards. Preserve the full closed profile for other settings.
2. Open the new version normally. No conversion of 4.0 settings, databases,
   saved text, `.octopages`, protected `.octopagesx` or `.octoresearch`
   is required by the Lab. It adds no field to those formats. The optional
   `cortex-preferences-v1.json` lives beside settings in the standard
   Qt application-data directory. It is outside those backups.
3. To revert just this session, choose **Turn off**. To discard a scope,
   select the intended storage mode and choose **Reset scope**. To erase
   all saved Lab scopes for this profile and this window's temporary votes,
   choose **Reset all** and confirm. This also works with corrupt data.
   A separate deliberate diagnostic export needs separate removal.
4. To return to 4.0, close 4.1 before launching the previous trusted build.
   4.0 ignores the sidecar. The round trip includes protected transfers
   both ways. For earlier versions, retain your original matching profile
   and backups. They do not understand every 4.0 board or protected format.

## Integrate

The optional [desktop worker](WORKER.md) specializes the reference
word scans without changing the public helper API, evidence format or
model. Its paired timing tables separate ranking from building the full
graph. Mixed-script inputs can take longer than ordinary ASCII text.

```mermaid
flowchart TD
  A[Choose a current article or a saved version] --> G[Profile, generation and resource checks]
  G --> D[Immutable source and exact text spans]
  D --> B[Existing lexical shortlist]
  B --> R[Original, deterministic Cortex or optional PICO]
  R --> T[Review the positions of these same passages]
  R --> E[Quoted evidence graph and comparisons]
  E --> N[User chooses next inspection]
  E --> Q[Optional separate check of two questions]
  Q --> N
  R --> L[Explicit votes with single-use receipts]
  L --> P[Opt-in bounded counters]
  P --> R
  D --> V[Explicit PageForge plain-text copy]
  G --> X[Cancel or reject stale jobs]
```

The pure [package](../../octobrowse/cortex) needs only the Python standard
library for this example. External callers must enforce their own source
permissions and generation lifecycle. In the desktop, keep inference in
[the worker](../../octobrowse_ui/cortex/tasks.py) and use
[the live adapter](../../octobrowse_ui/cortex/live.py) for WebEngine.

```python
from octobrowse.cortex.budget import Budget
from octobrowse.cortex.ranking import Order, Request, analyze
from octobrowse.cortex.tutorial import QUESTION, tutorial
from octobrowse.cortex_positions import Comparison, compare

sources = tutorial("local-example")
job = Request(1, sources, QUESTION, Order.SIMPLE)
budget = Budget.start()
result = analyze(job, budget.check)
for row in result.ranked[:2]:
    part = row.part
    assert sources.resolves(part)
    print(part.source.revision, part.start, part.end, part.quote)

positions = compare(Comparison(result), budget.check)
print("Positions in Cortex for each Original row", positions.cortex)
```

[Distinct rank](../../octobrowse/cortex_distinct.py) takes a result
and its inspection trail. The [two-question worker](../../octobrowse/cortex_pair.py)
accepts a `PairRequest` tied to the original result. Construct it only
after the user has reviewed `questions(result.request.query)` and chosen
to continue. Reject results from a previous generation. Never substitute
these suggestions for an answer or a judgment about the publisher.

Each window owns one active job and at most one replacement. Cancellation
is cooperative, including a 12-second worker budget. A live capture has a
separate timeout. A task returning after a new request cannot publish over
it. The reader walks up to 16,000 text nodes, with depth, length and time
guards. Documents are capped at 120,000 captured characters, 12 sources
and 480,000 characters in aggregate. A question is limited to 320 characters
and 32 terms. Round-robin passage selection scans up to 320 passages of
1,600 characters. The same top 64 candidates feed the orders and at most
2,016 unordered pairs. Clipping is reported. These limits can exclude a
relevant passage.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Empty sources | Use the lesson or explicitly add an awake standard article or eligible saved version |
| Capture blocked | Choose a public article. A form, sign-in marker, unsupported address, sensitive text or page change can stop capture |
| Results disappeared | Re-select a changed source, reload a crashed tab yourself or check that a saved version still exists |
| Insufficient evidence | Try more specific terms, inspect the original wording or select another source |
| PICO unavailable | Use Cortex. Model lab can check pinned files. A source ZIP has no compiled adapter |
| Votes unavailable | Check opt-in, pause, scope, matching text and receipt age. Reanalyze after a stale receipt |
| Saved state changed | Reopen saved feedback to read the new state. Back up the sidecar before a reset. A stale `cortex-preferences-v1.lock` can remain after a crash. Only examine it with all browser windows closed |
| No FTS5 | Saved Pages retains its LIKE fallback. The Lab reads specific versions directly |
| No internet | The lesson, saved copies, static rules and installed model work offline. Loading a new web page remains a separate browser action |
