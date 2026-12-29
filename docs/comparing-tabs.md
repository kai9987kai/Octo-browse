# Comparing tabs in OctoBrowse 3.9

Suppose two field reports describe a survey. Both mention sandpipers, but
the counts and locations differ. You can find the reports, compare their
wording and jump to the relevant sentence in each without saving the pages.

The screenshots show a real Windows browser running two synthetic articles.
The sites and survey data are test fixtures.

## Try the sample workspace

Use the source folder with the [runtime dependencies](../requirements.txt)
installed. Double-click [try_demo.cmd](../packaging/try_demo.cmd) on Windows
or run `python examples/compare_tabs.py`. The launcher prefers the checkout's
`.venv` and otherwise uses `python` on your path.

![Temporary demo toolbar above the West lagoon and North inlet reports](images/comparison-tour-3.9.png)

1. Choose **Find sandpipers**. The two pages report different counts. Close
   the search window and choose **Compare text** to see **57** and **86**
   highlighted beside each other.
2. Type a few words in the **Add field notes** inputs. Swap the panes and
   check that the drafts stay with the correct pages.
3. Choose **Try restore**. The backup contains a new source, an exact match
   and an older version of West lagoon. The demo starts with the current West
   lagoon version. Select the earlier version to compare **42** against **57**.
4. Choose **Select all**, then **Restore selected**. You can undo the merge
   in this window. If you keep it, close the dialog and open **Saved pages**
   to see all three copies. **New sample pair** adds another pair of live
   reports without closing your current tabs.

The green toolbar identifies the temporary demo. Its synthetic reports load
from local HTML. The `.example.test` addresses do not host these pages online.
Use **New sample pair** to reopen them after navigation. Closing the demo
discards its temporary profile. Files that you explicitly download or export
elsewhere remain. Normal network access is available if you visit a website.
The demo is included in the source distribution. The Windows browser EXE
opens its normal persistent profile.

## Start with your own pages

![The dashboard with tab, search, split and backup controls](images/dashboard-3.9.png)

## Find a phrase across tabs

1. Press **Ctrl+Alt+F**, choose **Find across tabs** on the dashboard or
   use **All tabs** in the ordinary Find bar. If Find already contains a
   phrase, the dialog starts with it selected.
2. Enter `sandpipers` and press **Enter**. The browser checks loaded web
   pages in the current profile. It shows how many documents were checked,
   how many remain and why any were skipped.
3. Select a result for excerpts. **Find in tab** opens the page's usual
   Find bar. **Open beside current** pairs a different result with your
   current, unpaired tab.
4. To compare two results, **Ctrl+click** them, then choose **Compare tabs**
   or press **Ctrl+Enter**. Both pages receive their own Find query.
   If they already share a split, **Find in both** keeps the layout intact.

![A search for sandpipers with two results and their original excerpts](images/tab-search-3.9.png)

Search is explicit and local. The dialog never builds a saved full-text
index of open tabs. The phrase is literal, up to 200 characters. By default
search folds case and common Latin accents. **Match case** uses exact text.
Each result displays up to ten separated excerpts and counts non-overlapping
matches in the searched text.

The reader considers up to 120,000 characters per page. It checks up to
50 tabs per batch with at most three extractions pending at a time. Choose
**More tabs** to continue or **Stop** to keep results already returned.
A read that takes longer than three seconds or changes documents is skipped.
Select **Rescan** to retry. A private tab can search only its own private
profile. File URLs, generated pages, embedded credentials, failed loads and
sleeping tabs are excluded. No tab is woken merely for a scan.

## Keep two pages open

Use **Ctrl+Shift+E** to pick an existing tab or **New tab beside** to open
your configured homepage in the same profile. Alternatively, right-click
an ordinary web link, bookmark, reading-list item or history entry and
choose **Open Link in Split View**. On a private tab this command says
**Open Link in Private Split View**. Opening a link or homepage visits it.

![Two live pages retain their own form values and addresses](images/split-view-3.9.png)

- Select either page or its address strip. **Ctrl+Shift+Space** changes
  focus. Navigation, Find, zoom and mute apply to the selected tab.
- Drag the divider, swap the panes, equalize their sizes or rotate between
  columns and rows. An automatic split stacks in narrow windows when space
  permits. An explicit rotation fixes the direction for that pair.
- Choose the **chain** button for proportional vertical scrolling. Scrolling
  halfway down one page moves the other to its halfway point. Only a
  fraction is synchronized. A page can observe its own scroll events.
  This works on the main document, so independently scrolling frames, PDFs
  and embedded panels may behave differently. Navigation turns the link off.
- Make additional pairs with unused tabs. Use **Ctrl+Shift+A** and the
  **Split** filter to find them. One tab can belong to one pair at a time.
  The active pair is protected from background hibernation.
- **Ctrl+Shift+E** or the split header's close control separates the pages
  and keeps both tabs. Closing one tab leaves its partner open.

Standard sessions and named workspaces remember complete pairs, order,
active tab, layout and divider position within the existing tab limits.
If a page is filtered out or missing, its surviving partner opens normally.
Restoring a session reloads its URLs. It does not save form drafts, scrolling
links, or private pairs. Keeping tabs live while rearranging them is different
from closing the browser and reopening a workspace.

## Compare the wording

With a split visible, press **Ctrl+Shift+X**, click **Compare readable text**
in the split header or choose **View → Compare Pane Text**. The tool reads
the two loaded web pages together. Pane A is the first visible pane, even
when the tab strip is in a different order.

![Aligned report paragraphs with two counts and locations highlighted](images/pane-comparison-3.9.png)

The report starts with **Differences**, or **Shared text** when the extracts
match. Choose **All sections** for context. **Ctrl+F** filters rows by a
phrase on either side. A repeated title that also starts both articles is
shown once. The selected row's headings are underlined. Choose **Find row
in tabs** or press **Ctrl+Enter** to send the opening words of each passage
to Find. If only one page has the passage, that page is selected.

The report pages through 16 aligned sections at a time. Use **Previous**,
**Next**, **Ctrl+Page Up** and **Ctrl+Page Down**. Choose **Read again**
or press **F5** to extract both pages again without reloading the sites.
A change of document or source cancels the report. Closing clears the text.

![A dark-mode comparison with a different row selected](images/pane-comparison-dark-3.9.png)

Alignment uses matching paragraphs as anchors. Large pages group paragraphs
to bound the work. Short, similar replacements get word-level highlighting.
WebEngine Find searches the rendered page, so whitespace, repeated wording,
accent folding, extraction limits and dynamic content can change the count
or the particular occurrence reached. A missing section may reflect extraction.
The report compares text and cannot establish which account is correct.

## Protect Saved Pages

This section describes the original 3.9 format. The [4.0 backup guide](research-boards.md#move-your-research-to-another-profile)
covers optional password protection and separate research backups.

Open **Data → Saved Pages Backup**, press **Ctrl+Alt+B**, or choose
**Backup and restore** from Saved Pages. Only deliberately saved readable
copies participate. Create one first with **Ctrl+Alt+S** in a standard tab.

**Create backup** (**Ctrl+S**) writes every version to one `.octopages` file.
Choose a private location. The file is unencrypted and includes readable
text and source URLs, which can themselves contain sensitive information.
Notes, open tabs, account settings, credentials, browsing history, downloads,
MHTML files and workspaces are separate. A temporary file is read back and
checked before replacing the chosen destination.

![Two sources, three versions and one existing copy in the restore preview](images/restore-preview-3.9.png)

**Open backup** (**Ctrl+O**) verifies and previews the file without visiting
the websites. A checksum detects file changes. Anyone who can edit the file
can also recompute it, so use backups from a trusted source.

1. New sources are selected by default. Copies already present are skipped.
   Check an existing source to include its missing versions. Use **Ctrl+F**
   to filter titles or addresses. Filtering preserves earlier checkmarks,
   and the total identifies hidden copies. Choose **Only shown** to limit
   the selection to visible sources.
2. Select a source and inspect its versions. **Compare with local** shows
   the local current copy with a minus sign and the selected incoming copy
   with a plus sign. These signs indicate the two texts in the preview.
   Restoring does not delete local text.
3. Leave **Keep my current version** checked to insert missing versions
   before the current copy. Clear it only if incoming versions after the
   last common capture should be allowed to become current. Earlier gaps
   are placed before the next recognized copy. Capture order takes
   precedence over device clock time.
4. Check the number of selected copies and characters. **Restore selected**
   adds all missing versions of each selected source in one transaction.
   The collection limit is 250 copies and 12 million text characters.
   A stale preview or an oversized merge is rejected without eviction.
5. **Undo last restore** removes only this operation's additions. It remains
   available in the same dialog until the collection changes. Closing the
   dialog discards the undo record. Reopening the same backup skips exact
   matches, including repeated captures matched one for one.

![The old local wording and the chosen backup version shown before restore](images/backup-diff-3.9.png)

Backups contain UTF-8 JSON Lines with a versioned header, one record per
copy in logical order and a SHA-256 trailer. The file limit is 64 MiB.
Keep a separate copy of important data before trying a development build.
Older versions of OctoBrowse use database IDs for recency and do not
understand the version order of a 3.9 merge.

See the [3.8 Saved Pages guide](saved-pages.md) for ordinary capture,
quotes, readers and exports, and [3.9 validation](validation/3.9.md) for
test conditions and measured limits.
