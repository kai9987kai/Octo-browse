# OctoBrowse 3.8

## Saved pages and research workspaces

- **Ctrl+Alt+S** previews an article before saving its readable text locally.
  A later save creates a version when the title, byline or text changes.
  Compare against an earlier version to see changed words, passages and quote status.
- **Ctrl+Shift+Y** opens Saved Pages. Read a version offline, search it,
  make a selection note, check quotes, summarize on device, export text
  or delete copies. Only **Open live source** visits the site.
- **Ctrl+Shift+F** searches every saved revision alongside the existing library.
  Collection filters and keyboard navigation help narrow a search.
  Opening a match selects the matching copy and jumps to a matching passage
  when the term is in its body.
- **Research Workspaces** shows offline coverage, groups repeated tab addresses,
  and checks saved quotes on demand. The report lists source addresses and
  counts. Missing text can reflect extraction limits or a changed page.
  Each check uses the newest saved version available at the start of the review.
- **Export offline reader** saves one chosen version per checked source in a
  printable HTML file. You can preview and include notes per source. Notes are
  off by default. [View a sample PDF](docs/examples/shorebird-reader.pdf).

## Browsing and navigation

- **Ctrl+Shift+A** searches the current profile's tabs. Filter by activity,
  duplicate address, pin, mute or sleep state. Standard tabs also have a
  recently closed list with position, pin, zoom and mute restoration.
- **Ctrl+Shift+B** switches between a labelled and icon-only rail. The dashboard,
  toolbar, themes, search tools and status area adapt to smaller windows.
- **Ctrl+F** keeps search text and case matching per tab. **F3** and
  **Shift+F3** move among matches with the live position and total.
- Library refreshes skip unchanged rows. Searches cover the full length
  of a research note, including a long quote followed by commentary.

## Storage and compatibility

Existing settings, notes, workspaces, sessions and MHTML tools remain available.
Saved Pages uses a separate, unencrypted SQLite database. Standard HTTP(S)
pages are eligible after review. Private and internal pages are excluded.
The storage limits are 120,000 readable characters per copy, 250 copies
and 12 million characters in total. No copy is silently evicted. Clearing
browsing history leaves explicitly saved pages intact. Use **Clear all** in
Saved Pages to remove them. Exported files and notes have their own lifetimes.

See the [workflow guide and validation notes](docs/saved-pages.md) for shortcuts,
data boundaries, reproducible checks and local measurements.

## Local Windows build

On 26 December 2026, 370 tests passed on both Python 3.12 and 3.13. The
upgrade check preserved the 3.7 profile fixture and all existing menu,
command and feature labels. Both live browser suites passed. The exported
reader opened without external requests and printed to PDF.

The x64 release pipeline verified versions, Qt resources, optional imports,
36 compiled application sources and six bundled data files in both formats.
The installer payload passed three startup runs and the portable executable
passed one. Both passed the offline workflow probe. These local builds
are unsigned. The installer itself was built and checked without installing it.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `OctoBrowse-3.8.exe` | 202303572 | `B59A092B69A0EB31C7D0AEF750A85249D27F3BB338BA839B3592F7D009165DDB` |
| `OctoBrowse-3.8-Setup.exe` | 145453719 | `933A1D1C57766E90C9AC0802445B2A1F536D0A2AC6CB35CBFCEF95E8E128AC4B` |

[Build manifest](docs/validation/windows-3.8.json) ·
[Test results and comparison with 3.7](docs/validation/README.md)
