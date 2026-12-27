# OctoBrowse 3.9

Find two pages, put them side by side and see where their wording differs.
You can do this with live tabs without adding either page to Saved Pages.

## Choose a download

| Download | When to use it |
| --- | --- |
| [Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/OctoBrowse-3.9-Setup.exe) | Install or upgrade OctoBrowse for your Windows account. Save open drafts and close OctoBrowse before upgrading. |
| [Portable EXE](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/OctoBrowse-3.9.exe) | Run the browser without installation. Allow about 480 MB of free temporary space plus room for the browser profile. |
| [Source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/OctoBrowse-3.9-source.zip) | Run from Python, try the temporary demo, or review the code and tests. |

Both Windows applications use your normal OctoBrowse profile and are
unsigned. Check the download against the [SHA-256 list](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/SHA256SUMS.txt)
with `Get-FileHash -Algorithm SHA256` in PowerShell. The
[build manifest](https://github.com/kai9987kai/Octo-browse/releases/download/v3.9/build-manifest.json)
records the application inputs, binary hashes and Windows verification results.

The [sample workspace](docs/comparing-tabs.md#try-the-sample-workspace)
opens two reports and a practice backup in a temporary profile. Run
`python examples/compare_tabs.py` from the source folder or open
[try_demo.cmd](packaging/try_demo.cmd) with the project dependencies installed.

## Try it with two articles

1. Press **Ctrl+Alt+F** and enter a phrase. Choose two results with
   **Ctrl+click**, then press **Ctrl+Enter** to open them together.
2. Press **Ctrl+Shift+Space** to move between the articles. Each pane
   keeps its own navigation, Find bar state and form values. Use the chain
   button to scroll both pages proportionally, even at different heights.
3. Press **Ctrl+Shift+X** to compare the readable text. Select a difference
   and press **Ctrl+Enter** to find the corresponding words on both pages.
4. Press **Ctrl+Shift+E** to separate the tabs. Both remain open. The same
   shortcut also starts a split without searching.

![Changed counts and locations in two sample survey reports](docs/images/pane-comparison-3.9.png)

Right-click a link, bookmark, reading-list item or history entry to open
it beside the current page. Resize, swap or stack panes. The tab switcher
can show just the paired tabs. Standard sessions and named workspaces
remember complete pairs and divider positions. Reopening a workspace
loads the saved URLs again, so save any form drafts before closing.

Search stays within the active browser profile. Sleeping tabs stay asleep.
Private pairs stay out of saved sessions and workspaces. Search and comparison
use local, bounded text extracts. A page can change after extraction.
**Read again** refreshes a comparison without reloading either website.

## Back up Saved Pages

Press **Ctrl+Alt+B** to save every readable version in one `.octopages`
file. Before restoring, review the sources, filter your selection and
compare an incoming version with your current copy. Existing versions are
matched one for one. Keeping your current version is the default.

Restores add missing copies in one transaction. A stale preview or a merge
over the collection limit stops before any pages are displaced. **Undo last
restore** stays available in the open dialog until the collection changes.

**Keep backups private.** The file contains unencrypted page text and
addresses. Its checksum detects changes but does not identify the sender.
It excludes notes, history, settings and workspaces. Older versions of
OctoBrowse cannot interpret the custom order of restored versions.

## Compatibility and performance

OctoBrowse now keeps each download active until its own completion event.
This fixes a case where an offline snapshot finished writing but its
verification file was missing. The browser checks concurrent standard and
private saves in an isolated test profile.

The local checks retained all 370 tests from 3.8 and added 70. Both tested
Python and Qt combinations passed the 440 tests and the synthetic upgrades
from 3.7 and 3.8. A full backup of 250 versions and 12 million characters
survived restore and reopen exactly. Repeating the restore added zero copies.

The portable EXE and the application extracted from the installer both
passed startup and the offline browser workflow. All 2,653 application
files in the installer matched the tested folder build.

The text cleaner produced identical output on the comparison set. Median
time on the 120,000-character multilingual fixture fell from 63.383 to
20.414 ms. Saved-page search timings varied by query and database backend.
Some plain-text fallback queries took slightly longer.

See the [illustrated guide](docs/comparing-tabs.md) for shortcuts, limits
and privacy details, and [validation results](docs/validation/3.9.md) for
the test environments, timings and Windows build checks.
The [published 3.8 release](https://github.com/kai9987kai/Octo-browse/releases/tag/v3.8)
remains available.
