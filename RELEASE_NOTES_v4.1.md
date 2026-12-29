# OctoBrowse 4.1 · OCTO-CORTEX

This unsigned local candidate extends the [4.0 preview](RELEASE_NOTES_v4.0.md).
It has not been published. All of the research tools start off.

The [desktop worker](docs/cortex/WORKER.md) reuses word counts and
avoids repeated scans on long passages. A comparison with the original
implementation covers mixed scripts, both native and fallback operation
and the time to build the evidence graph. The study remains reproducible
against its frozen implementation.

## Try it on two reports

Run `python main.py --cortex-demo` or start the candidate executable with
`--cortex-demo`. This opens a temporary local lesson with two reports and
a reprint. No API key or saved library is needed. Why do the reports give
different counts for the same survey? In **Compare**, read what each count
includes. In **Next evidence**, inspect two passages, then undo one step.

![Two captured quotations from the Harbor Watch lesson](docs/images/harbor-compare.png)

## Work with your own sources

Open **Data → Cortex Research Lab** in a standard tab, or search for
**Cortex** with **Ctrl+K**. Enable it for this window.

* **Explore** reads an article only when you choose **This page**. You
  can also select specific Saved Pages versions, including the previous
  copy. Ask a question and inspect exact text, offsets, version, fingerprint
  and match reasons. Switch between **Original** and **Cortex** at any time.
  Use [Compare rankings…](docs/cortex/REVIEW.md) to check what moved
  before switching. Compare the unadjusted positions with the list you see
  in Explore. You can return to any passage with your inspection history
  and an unfinished comment intact.
* **Compare** links repeated reporting, shared terms, dates, numbers and
  changes in negation. Pick any two results yourself and highlight unshared
  words even if there is no automatic link. Check the scope and keep your
  own notes separate from quotations. Open two eligible live sources in
  the existing split comparison on request.
* **Next evidence** shows coverage, missing terms and reversible inspections.
  [Distinct rank](docs/cortex/REPRINTS.md) follows Explore order while
  skipping wording you've already inspected. Compare a grouped copy
  without spending a step. [Two questions](docs/cortex/TWO_QUESTIONS.md)
  lets you review and confirm a split before checking each part on the
  same passages. You decide what to inspect. No suggestion visits a site.
* **Learning** can accept explicit votes, compare a simple rule with
  experimental LANTERN, pause, reset and export aggregate counts. Recording,
  persistence and ranking adjustments are separate choices.
* **Visual preview** shows before and after on a local plain-text copy.
  Change type, spacing, margins, contrast or highlighting. Undo an edit,
  restore defaults or end the preview. The original page stays untouched.
* **Model lab** checks the installed model and optional native backend on
  a worker and shows the frozen study's results and limitations.

## What the measurements support

On 384 held-out SQuAD questions across 48 articles, the deterministic
Cortex order raised mean nDCG@10 from 0.823 to 0.894. Experimental PICO
scored 0.874 and missed its promotion criterion. The learned inspection
and preference experiments have mixed synthetic results. They remain
optional. These scores concern passage location, not factual verification.
Explore the [offline charts](docs/cortex/REPORT.html), [results](docs/cortex/RESULTS.md)
and [source credits](docs/cortex/SOURCES.md).

In a [follow-up with two targets](docs/cortex/TWO_QUESTIONS.md),
separate checks located both paragraphs in 55 of 90 confirmation cases
with reprints, versus 27 for the strongest joint approach and 49 for
simple alternation. Even after removing the second target article,
four cases still offered a word match for that question. The new mode
is optional and leaves the original search result intact.

The [desktop comparison](docs/cortex/REVIEW.md) reuses the current analysis.
Separate questions now share one scan of each selected passage. On a
64-passage mixed-script workload, that additional check took 36.4 ms at
the 95th percentile, down from 83.4 ms in a paired run. This measures
worker time on one machine. The 540 replayed cases kept the same matches.

## Privacy, upgrade and rollback

Close the Lab or use **Turn off** to clear the session. Switching to a
private tab ends it too. Only **Use saved preferences** can persist new
votes in a separate, bounded numeric file. Use **Reset all** to erase
preference state. This candidate does not require a settings or database
migration. Keep backups and close the browser before switching builds.
The [guide](docs/cortex/README.md) describes exact boundaries and rollback.

The optional x64 adapter is pinned. Missing or invalid native support
selects deterministic ranking. No GPU, Python ML package, API key or cloud
account is needed for the Lab. The Windows builds are unsigned and can
trigger SmartScreen. Verify their hashes before use. Native ARM64 packaging
and an in-place installer upgrade have not been validated.
