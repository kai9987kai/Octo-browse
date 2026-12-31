# OctoBrowse 4.4

**Number Trails** shows when a value changed across saved editions and
lets you check the exact passage behind each reading. **Link Basket**
combines reading lists and shows which links are already open or available
offline.

## Downloads

| Download | What it includes |
| --- | --- |
| [Portable EXE for Windows x64](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4.exe) | Run without installing. The runtime unpacks to a temporary folder on each launch. |
| [Windows x64 installer](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4-Setup.exe) | Install OctoBrowse for your Windows account. |
| [OctoBrowse 4.4 source ZIP](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4-source.zip) | Python source, tests, offline guides, the two-backup comparison tool and measurements. |

Both Windows downloads are **unsigned**. Windows may display a publisher
warning. Close OctoBrowse and back up your profile before upgrading.
A normal launch uses that profile, including when you run the portable EXE.

Check your downloads against [SHA256SUMS.txt](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/SHA256SUMS.txt).
The [build manifest](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4-build-manifest.json)
and [source checksum](https://github.com/kai9987kai/Octo-browse/releases/download/v4.4/OctoBrowse-4.4-source.zip.sha256)
support the [full package check](docs/numbers/VALIDATION.md#check-the-evidence-offline).

## Try a ferry crossing

To try both tools with fictional notices in a disposable profile, open
PowerShell in the folder with the portable EXE and run

```powershell
.\OctoBrowse-4.4.exe --numbers-demo
```

From source, run `python main.py --numbers-demo` or launch
`packaging\try_numbers.cmd` on Windows after installing the dependencies.
Choose **Select only** with **With saved copies** selected, then **Number
Trails**. Compare **1.5 h** with **90 min**. Select **Next crossing** to
find where the trip reached 75 minutes. Pin that reading and choose the
last edition to compare two exact passages. **Report** previews the data
before you save anything. Closing the lesson discards its temporary profile.
Files you choose to export remain on disk.

## In your own library

- **Data → Number Trails** finds labelled fields in saved text. Trace one
  source or compare the latest editions across sources. Gaps stay visible
  when a field is missing, repeated or unsupported. Check clock readings,
  quantities and currency labels against the original passages. These are
  text comparisons and cannot establish whether a claim is true.
- **Data → Link Basket** collects standard tab addresses, pasted links,
  saved addresses and existing workspaces. Review repeats, rearrange the
  list, undo changes and check for saved versions. Choose **Open missing**
  to review full destinations before starting any visits. You can also
  preview campaign tag edits, create a new workspace or export an offline reader.
- **Between backups** is a source utility. Compare one field in two
  local backups, check whether the histories continue in the same order
  and inspect changes that the final values alone would hide. Try the
  [sample comparison](docs/numbers/BETWEEN.html).

Press **Ctrl+K** to find Number Trails and Link Basket. Phrase Timeline,
Open Missing Tabs, the reader, split panes and all their shortcuts remain.
For a browser-only walkthrough, extract the source ZIP and open
`docs/numbers/ISLAND.html`. The [illustrated workshop](docs/numbers/README.md)
also explains how to check a report against a plain or encrypted backup
without restoring it.

## Privacy and compatibility

No profile migration, new permissions or API keys are required. Both tools
are on demand in a standard tab. Review addresses, query strings, numbers
and source details before copying or exporting. Clipboard data and exported
HTML are unencrypted. Details are off by default. To roll back, close all
windows and reopen 4.3. Deliberately saved notes and workspaces use existing
formats.

## What we checked

All 1,015 unit tests passed in each of four local Python and Qt
configurations, including all 925 tests from 4.3. In a test selecting
20 of 250 saved copies, peak Python allocations fell from 12.85 to
0.34 MiB. Scanning all 250 also used less memory but took slightly
longer in the paired comparisons.

All 2,660 files extracted from the installer matched the tested
application folder by name and SHA-256. The portable EXE, folder build
and extracted app each passed eight launch checks on Windows 11 under
x64 emulation on ARM64. Installation, uninstallation and native ARM64
packaging were not tested.

[Validation and limitations](docs/numbers/VALIDATION.md) ·
[Compare 4.3 and 4.4](https://github.com/kai9987kai/Octo-browse/compare/v4.3...v4.4)
