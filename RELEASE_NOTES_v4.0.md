# OctoBrowse 4.0 development preview

Collect evidence from several tabs, check what changed and return to
the exact wording in a saved version. The new research tools work
locally and require no AI service or API key.

The 4.0 preview followed [3.9](https://github.com/kai9987kai/Octo-browse/releases/tag/v3.9).
Its features are included in [OctoBrowse 4.1](https://github.com/kai9987kai/Octo-browse/releases/tag/v4.1).

## Try the sample investigation

Run `python main.py --research-demo` or launch the preview EXE with
`--research-demo`. A temporary profile opens two local reports and the
**Spring migration** board. Choose **Review** and filter for **Lost match**.
The **Repeat the survey** card leads to a passage in a previous version
that is absent from the current saved copy. The sample keeps your usual
profile separate. Deliberate downloads and exports persist.

![Four research cards beside a local field report](docs/images/research-boards-4.0.png)

## Boards, highlights and quote history

- **Ctrl+Alt+R** opens a board beside the current page. Save a selection
  with **Ctrl+Alt+H**, or write your own note with **Ctrl+Alt+N** and
  choose whether to link it. Reuse a note on several boards.
- Label cards as evidence, questions, ideas or follow-ups. Filter by source,
  drag to reorder, edit a shared note with **F2** and undo a board change.
  Removing a card keeps the note. At the note limit OctoBrowse asks before
  replacing the oldest entry.
- Check a board against current and previous Saved Pages, then trace one
  quote through all saved versions. The results distinguish changes in
  whitespace, repeated wording and unavailable text. You can copy just
  the counts or return to the matching version.
- Preview checked cards and export a [printable HTML document](docs/examples/sample-board-4.0.html)
  or Markdown. Note bodies are optional and off by default.

## Reader View

Press **F9** or select **Reader View** on a saved version. Adjust type size,
font, spacing, width and colors. Follow a paragraph with the guide and
**Alt+Up** or **Alt+Down**. **Passages** finds a phrase or paragraph
number and jumps to it. **Note** attaches the original source address.
Private readers keep appearance changes temporary and disable note capture.

## Commands and keyboard shortcuts

**Ctrl+K** searches 83 commands, with category filters, explicit pins and
spelling suggestions. Accepting a suggestion fills the query for review.
**Ctrl+D** pins a command in the palette and still bookmarks a page in the
browser. **F1** shows a searchable list built from the active keyboard
bindings. Copy the visible rows or run an available action.

## Research Backup

**Data > Research Backup** saves boards and notes together in an encrypted
`.octoresearch` file. Preview a restore by board or select standalone notes.
Shared notes import once. If two edits differ, compare them and keep both.
The preview shows renamed boards and checks capacity. Undo the additions
before closing the window or making another research change.

## Password-protected Saved Pages backups

Open **Saved Pages Backup** with **Ctrl+Alt+B** and select **Protect with a
password** before creating a file. Keep the password separately. OctoBrowse
cannot recover it. The protected file uses the `.octopagesx` extension and
requires 4.0 to open. The original `.octopages` option still works with 3.9.
Both formats support review, selective restore and undo. This option protects
the backup file only. Local pages, notes and settings remain unencrypted.
The two backup types are independent. Bring both files when moving notes,
boards and their saved source text to another profile.

## Performance and compatibility

In an 11-round local benchmark, matching 100 quotes in a synthetic
120,000-character document took a median 20.5 ms in 4.0 and 77.0 ms in
3.9. Peak traced Python allocations for that check fell from about 10.7 MB
to 1.25 MB. These figures measure text matching, excluding page loading
and rendering. In the final 24 paired launches from source, the dashboard
was ready in a median 1.850 seconds on 4.0 and 1.841 seconds on 3.9.
The difference was small compared with the variation between runs.

All 440 unit test methods from 3.9 are retained. The suite adds 79 tests.
The upgrade checks exercise sample profiles from 3.7, 3.8 and 3.9,
including the existing split, workspace, saved text and note formats
where supported.

## Before using the preview

- The Windows builds are unsigned. A normal launch shares your existing
  profile. Use the temporary demo first and keep backups before trying
  a development build on your own data. Older versions can discard
  settings they do not understand when they save a profile.
- Sites can detect highlights. Turn off **Show highlights** to keep them
  off across restarts. **Locate once** temporarily marks just one card
  until you clear it, leave the page or close the board.
- Review checks extracted text. A missing quote may have been outside
  the captured text. Check the context before drawing conclusions.
- Passwords cannot be recovered. HTML, Markdown and plain `.octopages`
  exports contain readable data. Open only backups you trust.

See the [illustrated walkthrough](docs/research-boards.md),
[validation report](docs/validation/4.0.md) and
[security notes](SECURITY.md).
