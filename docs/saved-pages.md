# Find a passage after a page changes

OctoBrowse 3.8 lets you keep the article you read, link a note to a passage
and see whether the wording changed later. The example below uses a fictional
shorebird survey. All screenshots come from the running Windows application
with a temporary profile and local test pages.

## Keep a copy

1. Wait for a standard HTTP or HTTPS page to finish loading. Press **Ctrl+Alt+S**
   or choose **File > Save Page Text**.
2. Check the address and the whole preview, especially if you are signed in.
   Choose **Save copy** to store the text locally. **Cancel** leaves the
   collection alone. Switching documents during capture cancels it.
3. Open **Saved Pages** from the left rail, **Data > Saved Pages**,
   **Ctrl+Shift+Y** or `octo:saved`. Select a passage, choose **Note selection**
   and add your own commentary. A selection can contain up to 8,000 characters.

The preview shows what the reader could extract. Navigation, images, layout
and dynamic sections can be absent. For a portable page archive, the existing
**Ctrl+Shift+S** action saves an MHTML snapshot and an integrity sidecar.

## Recover an old passage

Press **Ctrl+Shift+F**, type a few word prefixes and choose **Saved pages** to
narrow Library Search. Use the arrow keys and **Enter** to open a result.
**Ctrl+L** returns to the search box. Library Search shows up to 60 matches.
Saved Pages groups matches by source and lets you switch versions.

In the survey, the second copy no longer mentions *tidepools*. Searching for
that word opens the first copy and selects the passage in its original spelling.

![The reader finds tidepools in an earlier copy of the survey](images/saved-pages.png)

Use **Ctrl+F** inside the reader, then **F3** and **Shift+F3** to move between
matches. **More** offers an on-device summary and a UTF-8 text export with the
source address, capture time and extraction details. **Open live source** contacts
the site in a new tab using the profile that opened the reader.

## Compare versions and check quotes

Save the page again after it changes. **Compare with last save** shows what
would change before you decide. If the title, byline and text are unchanged,
**View saved copy** opens the existing version. Otherwise **Save new version**
adds a copy and keeps the earlier ones.

In Saved Pages, select the later copy and choose **Compare with previous**.
When several earlier versions are available, **Compare versions…** lets you
choose one. The minus and plus signs distinguish removed and added text.
Word highlights show small edits. Long changes appear as whole passages.

![A count changes from 42 to 51 and the original quotation is now missing](images/compare-pages.png)

Here the original note says *42 sandpipers*. The revised count is *51*.
The saved quotation changes from **Exact** to **Missing**. Use **Check quotes**
to examine the selected version or **Data > Check Saved Quotes** on the live
page to check what the site currently displays.

| Result | What it means |
| --- | --- |
| Exact | The complete quote appears verbatim at an identifiable location. |
| Normalized | The complete quote matches after folding whitespace. |
| Ambiguous | Several locations match and the saved context cannot distinguish them. |
| Missing | The full quote is absent from the extracted text. |
| Unchecked | No check was completed for that quote. |

Checks cover up to 100 quotations per source. They establish text presence
only. A paywall, an unfinished page, changed extraction or the character limit
can all affect a result. Verify factual claims independently.

## Review a workspace offline

Open **Workspaces** or enter `octo:workspaces`. Choose **Save Current Tabs**
to record a set of standard tabs. Saving a workspace records the tab list and
pins. Use **Ctrl+Alt+S** on each article you want to read offline.

Select the workspace to see coverage. In this example, tabs 1 and 3 point to
the same survey. One of two distinct web sources has saved text. Choose
**Read saved copy** to open it without loading the site.

![Workspace review groups duplicate tabs and flags one missing quotation](images/workspace-review.png)

**Check workspace quotes** checks the latest saved version of each eligible
source as of the start of the review. **Stop checks** keeps completed results.
Changing workspaces discards any pending results. **Copy report** includes
the workspace name, source titles, addresses, counts and completed checks.
It omits note bodies, quotations and page text. Addresses can still contain
sensitive query strings. Review the clipboard before sharing.

**Open Alongside**, **Replace Ordinary Tabs**, **Export Markdown** and
**Export Research Pack** remain available. Opening or replacing tabs can
visit the sites. Deleting a workspace leaves its notes and saved text intact.

## Make a printable offline reader

1. In **Research Workspaces**, choose **Export offline reader…**. The list
   shows sources with saved text. Check the ones to include. A repeated tab
   appears once. The workspace name will be the document title.
2. Choose a version for each checked source. The preview shows its address,
   capture time, extraction method and text. A newer version can stay in your
   library while you export an earlier one.
3. To add commentary, check **Include notes** separately for that source.
   This includes all its notes, which may describe different versions.
   Scroll through the preview. Unchecking the source resets this choice.
4. Check the source and note totals, then choose **Save HTML…**. If a selected
   copy disappears, choose another version or omit that source.

![An export preview with the first version of the survey and one note included](images/export-reader.png)

The result is a single **unencrypted** HTML file. It can be read without
OctoBrowse. Use your browser's print action for paper or PDF. A collection
of several sources includes a linked contents list. Addresses appear as
text, and the file uses no scripts or remote assets.

[Open the example HTML](examples/shorebird-reader.html) ·
[See the same reader printed to PDF](examples/shorebird-reader.pdf)

![The exported survey displayed in dark mode](images/reader-document.png)

## Move between tabs

![Switch Tabs shows the current dashboard and a pinned, muted article](images/tab-switcher.png)

| Shortcut | Action |
| --- | --- |
| Ctrl+Shift+A or `octo:switch` | Search tabs in the current profile, with the previous tab first |
| Alt+P or Alt+M in Switch Tabs | Pin or mute the selected tab without switching to it |
| Ctrl+Shift+T | Reopen the most recently closed standard tab |
| Ctrl+Shift+B | Toggle labels on the workspace rail |
| Ctrl+F on a live page | Find with per-tab text, case matching and a position counter |
| F3 or Shift+F3 | Move to the next or previous match |
| Ctrl+K | Open the command palette |

Filter for pinned, playing, muted, sleeping or duplicate tabs. **Recently closed**
holds up to 20 standard tabs for this session. Reopening restores the address,
position, pin, mute and zoom when available. Clearing history empties that list.

## Know what stays on disk

- **Saved Pages is opt-in and unencrypted.** Its separate `saved-pages.sqlite`
  database contains reviewed text, titles, addresses, article details, times
  and a search index when FTS5 is available. It lives under the app-data folder.
  Private tabs, internal pages, local files, failed loads and addresses with
  embedded credentials cannot be saved here.
- Each version holds up to 120,000 readable characters. The collection holds
  up to 250 copies and 12 million readable characters in total. The app stops
  at capacity without evicting a copy. Addresses are limited to 4,096 characters.
- The web address determines which versions belong together. Host letter case,
  default ports, an empty root path and fragments are normalized. Different
  schemes, paths and query strings remain separate. Copy order follows the
  order of saves, including when the system clock changes.
- The rebuildable `library.sqlite` stores browser metadata and note text.
  Saved article bodies stay in their own database. If the metadata cache cannot
  be opened, Library Search can use a session-only index. SQLite builds without
  FTS5 can still search the collection.
- Clearing history or browsing data leaves explicitly saved copies in place.
  Use **More > Delete this version…** or **Clear all…** in Saved Pages.
  Clearing covers versions outside the current filter too. Notes, exported
  files, snapshots and backups have separate lifetimes. Deletion does not
  guarantee forensic erasure.

[Reproduce the checks and inspect results](validation/README.md) ·
[Release notes](../RELEASE_NOTES_v3.8.md) · [Project home](../README.md)
