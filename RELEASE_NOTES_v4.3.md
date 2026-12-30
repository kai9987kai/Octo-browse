# OctoBrowse 4.3

**Phrase Timeline** shows where a phrase disappeared, came back or changed
between saved copies. Keep both sides of a correction when you transfer a
board, compare backup contents before restoring and reopen just the missing
tabs in a workspace.

## Downloads

| Download | What it includes |
| --- | --- |
| [Portable EXE for Windows x64](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3.exe) | Run without installing. The runtime unpacks to a temporary folder on each launch. |
| [Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3-Setup.exe) | Install OctoBrowse for your Windows account. |
| [OctoBrowse 4.3 source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3-source.zip) | Python source, tests, the backup comparison utility, offline guides and measurements. |

Both Windows downloads are **unsigned**. Windows may show a publisher
warning. Check the files against [SHA256SUMS.txt](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/SHA256SUMS.txt).
The [build manifest](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3-build-manifest.json)
and [source checksum](https://github.com/kai9987kai/Octo-browse/releases/download/v4.3/OctoBrowse-4.3-source.zip.sha256)
support the [full package check](docs/timeline/VALIDATION.md#reproduce).

Back up your data and close OctoBrowse before upgrading. A normal launch
uses your existing profile, including when you run the portable EXE.
To try the lesson in a disposable profile, open PowerShell in the folder
containing the portable EXE and run

```powershell
.\OctoBrowse-4.3.exe --timeline-demo
```

## Find when the wording changed

Open **Data → Phrase Timeline** or search for it in the command palette.
Choose **Try the tram example** to follow a fictional departure from 23:40
to 23:15. For an offline walkthrough, extract the source ZIP and open
`docs/timeline/TIMELINE.html` in a browser. From source, run
`python main.py --timeline-demo`. The [illustrated guide](docs/timeline/README.md)
explains each step.

- Search one or two phrases across saved text, with optional case matching
  and flexible spacing. Select a source, jump to a change and compare any two
  editions. The chart includes intervening copies with zero hits.
- Step through repeated occurrences. Copy a citation with exact offsets,
  take a research note at that occurrence or read the original offline copy.
  Open a selected phrase from Saved Pages or a quotation from Evidence Trails.
- Review and save an HTML report for one source. Search terms, dates and
  counts are included. Titles, full addresses, copy IDs and hashes are opt-in.
  Reports and clipboard content are unencrypted. Check for sensitive details.

## Keep more of the evidence

From **Evidence Trails → Transfer board**, choose **Review gaps**. Compare
the two copies around a change in a quotation. Choose how many extra copies
you can carry. Explore the change counts at each limit, preview a suggestion
and check the full text of each proposed addition. **Use additions** keeps
your original choices. **Undo additions** restores them until the next edit.

The planner optimizes changes in the observed quotation status, then recent
copies. It cannot recover editions omitted from an incoming backup or decide
whether a source is correct. Existing selection presets, backup formats and
the separate restore steps are retained.

## Compare two backups before restoring

The [source utility](docs/timeline/README.md#compare-two-backups) reads
two Saved Pages archives without opening a profile. Compare copies and
their order by source. Optional phrase counts can help locate a missing
edition. Passwords and search terms are entered at hidden prompts.
The `docs/timeline/BACKUPS.html` example in the source ZIP shows which four
copies made the trip in the tram lesson. **Only changed sources** filters the
view without deleting the other rows. Saved comparisons are unencrypted.

## Resume a workspace without disturbing your tabs

Choose **Data → Open Missing Tabs**. Check the full saved address before
opening any site. Repeated addresses count separately. The review respects
query strings and fragments, counts sleeping standard tabs without waking
them and leaves private tabs out. Opening uses ordinary browser networking.
The preview alone loads no web pages.

Highlight a row and use **Only this site** or **Only this pair** to narrow
the checkmarks. Site selection respects the scheme, hostname and port.
Both buttons clear optional extra copies. Review the list and use Space to
make individual changes before opening anything.

New tabs open in the background. When both sides of a saved split are new,
the browser can reconstruct it. For a half-open split, an extra copy of its
existing partner is optional. Existing tabs stay in place. **Open Alongside**
and **Replace Ordinary Tabs** remain available in Research Workspaces.

## Compatibility and verification

Version 4.3 keeps the [4.2](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.2)
settings and storage formats. Close the browser before returning to 4.2.
Use `--temporary` to rehearse a restore in an empty profile. Files saved
outside a disposable profile remain on disk.

All 925 unit tests passed in each of four local Python and Qt configurations,
including all 839 tests from 4.2. All 2,660 files extracted from the
installer matched the tested app folder by name and SHA-256. The portable
EXE, the app folder and the extracted app each passed seven launch checks
on Windows 11 under x64 emulation on ARM64. Installation, uninstallation
and native ARM64 packaging were not tested.

[Validation and measurements](docs/timeline/VALIDATION.md) ·
[Evaluation plan](docs/timeline/PROTOCOL.md) ·
[Compare 4.2 and 4.3](https://github.com/kai9987kai/Octo-browse/compare/v4.2...v4.3)
