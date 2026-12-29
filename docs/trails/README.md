# Evidence Trails in OctoBrowse 4.2

A note can quote yesterday's timetable perfectly and still make you miss the last
tram. Follow the quotation through the versions you saved, read what changed and
decide which versions a colleague needs.

[Try the self-contained lesson](TRAM.html) · [Changes in 4.2](../../RELEASE_NOTES_v4.2.md) ·
[Results](RESULTS.md) · [Verification](VALIDATION.md) · [Browser guide](../../README.md)

## The last tram home

Open `TRAM.html` from disk to try the four copy selections. Use Tab and the
arrow keys to switch choices. Expand the reports underneath to read all six
editions. They are fictional and included in the file.

For the full browser experience, [install the dependencies](../../README.md#install)
and run `python main.py --trails-demo`. The Windows equivalent is
`.\OctoBrowse-4.2.exe --trails-demo`. Both create a temporary browser profile.
You can also choose **Example · The last tram home** in **Data → Evidence
Trails** on a standard tab. It works even with an empty library.

![Six cards with the original departure and four saved versions of the schedule](trails.png)

1. Choose **Last departure**. In **Last match** the final service leaves at
   **23:40**. In **Current** the closest wording says **23:15**. Current
   always means the most recent *saved* copy. No page is fetched.
2. Open **Changes**. Pick **Match lost** and compare Friday's timetable with
   Saturday's revision. The highlighted minutes help you locate the edit.
   **Show in trail** returns to the precise card and edition on either side.
3. Find **Late tickets**. The rule disappears and returns in the fourth copy.
   Compare **Footbridge**, which occurs twice in a later report. Read the
   context before deciding what the author meant.
4. **Covered route** has no saved copy. The browser leaves that question open.
   It does not visit the address or invent a quotation.

![A side-by-side comparison of the two departures with offsets in their original copies](changes.png)

**What counts as a match?** An exact passage or a unique match with changed
spacing. The existing quote checker can use saved surrounding words to
disambiguate repetitions. An unresolved repetition stays uncertain. A
possible edit is a reading suggestion only. Check the original text at the
displayed offsets. Neither a suggested edit nor a missing match establishes
that a statement is true or false.

**Changes** lists adjacent saved versions of the same source where a quotation
changed status. Filter by a lost or found match, repetition or spacing.
**Previous** and **Next** move through edition pairs. Use the quotation list
to examine several changes in a pair. For changes outside a quotation, use
the existing full text comparison in Saved Pages.

## Follow your own source

- On a standard web page, select a sentence and use **Ctrl+Alt+H** to
  highlight it on a board. **Ctrl+Alt+S** opens **Save Page Text**.
  Review and save the article. Repeat the save when the page changes.
- Press **Ctrl+K**, search for **Evidence Trails** and choose your board.
  Use **Ctrl+F** inside the dialog to find a card or quotation. The version
  strip follows save order. **Show card** and **Open saved copy** take you
  to the original materials. Refresh after editing notes or saving a copy.
- If a quotation is absent, check the saved address, the version and the
  text that the reader extracted. Text outside a saved excerpt cannot be
  checked. A partial scan labels unchecked versions explicitly. Narrow the
  board for a smaller check.
- If you use **Cortex Research Lab**, select a passage in **Explore**, then
  **Save quote**. Check the title, address and exact text. Surrounding words
  and source details are optional. **Save and trace** creates a normal
  persistent note and board card and opens its trail. Saving the page is
  separate. The question, ranking and votes stay out of the note. The
  action is unavailable for private tabs and built-in Lab examples.
  If the source changed, select it again before saving.

![The passage, source details, context switch and comment box in Save quote](clip.png)

## Move a board with its evidence

Open **Transfer board** from the trail. Select the cards you want. Only
copies related to those cards are offered. Click each record to read its
contents, including comments, anchors and addresses. **Show raw metadata**
reveals the underlying fields. Any selection can be adjusted manually.

| Choose | What travels with the cards | Tram lesson | When to use it |
| --- | --- | --- | --- |
| Match quotes | A small set covering the strongest known matches | 2 copies, 5 quotations, 0 complete changes | Check the wording that was quoted |
| Keep changes | First and latest copies plus both sides of each observed change | 6 copies, 5 quotations, 6 complete changes | Explain a correction or a returning rule |
| Latest | The newest copy for each source | 2 copies, 2 quotations, 0 complete changes | Read the latest saved account |
| All copies | Every related edition | 6 copies, 5 quotations, 6 complete changes | Preserve the full saved history |

A complete change has both adjacent editions available. **Keep changes** can
omit an edit elsewhere on a page if every selected quotation kept its status.
It keeps all editions of a partially checked source. **Match quotes** prefers
exact wording over a spacing-only match. It can omit newer corrections or
entire sources with no confirmed matches. Check the selected dates and the
count before exporting. For standalone notes use **Research Backup**.

Open [the transfer calendar](TRANSFERS.html) from disk. Choose **5%** and
switch from **Match quotes** to **Keep changes** to see why the extra days
matter. Try **90%** to see when keeping the changes needs every edition.
Use Tab to move between the two controls and the arrow keys to change a choice.

![Transfer preview with two older copies selected and a full note ready to review](transfer.png)

1. Choose at least one card and one related copy. **Save transfer** asks
   for a parent directory and a password of at least 12 characters. The
   browser writes and reads back **Board.octoresearch** and
   **Sources.octopagesx** before presenting a new folder. Each is an
   ordinary protected backup. Existing exports stay in place.
2. Move both files yourself. Keep the password separately. Files you
   explicitly export remain on disk even after a temporary demo ends.
   A selected copy contains the full saved text. A selected note includes
   its comments, address and saved context. Check for personal details.
3. On the receiving browser choose **Data → Guided Transfer**, then
   select both files. Existing backups with different passwords and
   unencrypted `.octopages` files are also accepted. The latter leave
   their contents readable on disk.
4. Review the incoming board, cards and copies. Use **Review additions**
   to check the new notes, edits and quotation coverage. Existing current
   copies remain current. The preview keeps both versions of conflicting
   notes. A repeated, unchanged transfer needs no new additions.
5. **Add saved copies** and **Add research** are independent.
   Closing after the first step keeps the copies. To reverse both steps,
   choose **Undo research**, then **Undo saved copies** before closing the
   review. A changed library or capacity conflict can require a new preview.

![The review lists new notes and versions before adding anything](review.png)

## Try a restore in a temporary session

You can test the whole transfer before adding anything to your usual library.
Start a new process with `python main.py --temporary` or
`.\OctoBrowse-4.2.exe --temporary`. On Windows you can also use
[try_temporary.cmd](../../packaging/try_temporary.cmd) in the source tree
or place it beside the portable EXE.

![The temporary session starts with an empty library and four available tools](temporary.png)

1. Choose **Guided Transfer** and open your two files. For the tram lesson,
   use the transfer you exported with **Match quotes**. Confirm **Add saved
   copies**, then **Add research**. You can undo both steps in the dialog.
2. Return to **Temporary session** on the status bar. The tram example has
   six notes and two saved copies. Choose **Evidence Trails** to check the
   restored board. Five quotes match. If you are in a private tab, switch
   back to a standard tab to see counts and backup tools.
3. Close the window to see what you are about to lose. **Keep working** or
   Escape cancels the close. **Research Backup** covers notes and boards.
   **Page backups** covers saved copies. Save anything else separately.
   Choose **End session** when you are ready.

![Close review with six notes, two copies and Keep working selected](before-closing.png)

**What stays?** OctoBrowse creates a separate profile on disk, skips the
regular credential store and removes that profile on normal exit. If cleanup
fails, the browser shows the folder it could not remove. A crash, forced
termination or power loss may leave files behind without a warning.
Websites can still see your visits. Downloads, exports, changes made on
websites and files you open with other programs can outlive this session.
The original backups remain separate. To keep the imported board in your
usual profile, open that profile and repeat the transfer there.

## Put your tabs in order

Open **View → Tab Organizer** in a standard tab. Choose **Group by site**,
**Research board order**, **Title A–Z** or **Last used first**. Site grouping
distinguishes scheme, host and port. Two tabs at the same address stay separate.

Use **Ctrl+F** to filter, **Only matches** to select matching tabs and Space
in the first column to change a checkmark. A filter alone does not change
the selection. Inspect the **After** column or switch on **Preview order**.
**Apply order** moves only the selected tabs into their selected positions.
The positions-changed count can exceed the required moves.

![A preview groups five background tabs by site using three moves](organizer.png)

The current tab, both split panes, pinned, private, loading, sleeping and
internal tabs stay put. Session restore limits are respected. Nothing is
opened, woken, refreshed or closed. **Undo order** remains available in this
window while the recorded arrangement is still safe to undo. After a
navigation or a change to the tab strip, refresh and review the new plan.

## Upgrade and rollback

The 4.2 additions use existing notes, boards, saved-page versions and
settings. No new background service or migration is needed. Cortex remains
opt-in. The standard launch of the unsigned Windows build, including the
portable executable, uses your ordinary OctoBrowse profile.

Back up research and saved pages with their existing dialogs before the
first normal launch. Keep the old application available. Close all
OctoBrowse windows before switching versions. A 4.1 user can open the
two transfer files separately in the existing restore dialogs. Review
changes before confirming either import. Going back to 4.1 does not undo
new notes, versions or changes to tab order. Use the in-dialog undo actions
first if that is the intended result.

## How it fits together

```mermaid
flowchart LR
    B[Selected board] --> T[Evidence Trails]
    S[Related saved copies] --> T
    T --> D[Adjacent changes]
    T --> P[Copy selection]
    D --> P
    P --> R[Review and save two backups]
    R --> G[Guided Transfer]
    G --> A[Add saved copies]
    A --> C[Confirm research separately]
```

- [Trails](../../octobrowse/trails.py) reuses the board citations, source
  identity and quote matcher. A worker checks newer versions first across
  sources. It tracks compact sets of outcomes and retrieves offsets on
  demand. Limits include 250 copies, 12 million stored text characters,
  100,000 checks and a separate text-work budget. Cancellation or exhaustion
  cannot turn unknown entries into a negative result.
- [Change detection](../../octobrowse/trail_changes.py) compares adjacent
  editions of a source in save order. [Wording hints](../../octobrowse/trail_wording.py)
  have independent caps on sentences, length and candidates.
- [Selection](../../octobrowse/trail_pack.py) solves small per-source
  cover problems with bounded search. If the search reaches 30,000 trials
  or 4,096 states it can use a valid, non-minimal selection. The UI reserves
  minimum claims for completed searches over fully checked evidence.
  See the [four-edition check](RESULTS.md#can-compact-selection-lose-a-match)
  for what the fallback retains.
- [Transfer](../../octobrowse/trail_transfer.py) uses the existing archive
  codecs and restore checks. The two files are individually protected.
  Verify the chosen pair and record contents yourself.
- [Tab ordering](../../octobrowse/tab_order.py) keeps the longest compatible
  ordered subsequences between fixed positions to minimize the number of
  single-tab moves. [Live checks](../../octobrowse_ui/tab_moves.py) bind
  the proposal to views and document generations in one window. The
  organizer accepts up to 500 tabs.

For reproducing the comparisons and understanding their limits, see
[Results](RESULTS.md) and [Validation](VALIDATION.md).
