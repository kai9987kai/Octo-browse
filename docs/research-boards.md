# Research with OctoBrowse 4.0

A **workspace** remembers tabs. A **board** arranges the passages and
notes you want to revisit. **Saved Pages** keeps dated copies of the text
you read. Each works on its own. Using all three lets you return to a
question even after the original page changes.

## Find the missing passage

From a source checkout with the [dependencies installed](../README.md#install),
run the following command or open [try_boards.cmd](../packaging/try_boards.cmd).

```shell
python main.py --research-demo
```

With a Windows preview, run `OctoBrowse-4.0.exe --research-demo`.
The **Sample** badge and **Temporary demo** label identify the two local
field reports. The window uses separate settings, storage and cache. Files
you choose to export or download remain on disk after you close it.

![The Spring migration board marks three passages on the North Inlet report](images/research-boards-4.0.png)

1. Choose **North Inlet count** and **Locate**. The report says the team
   counted **86 sandpipers**. Choose **Quote history**. The newest copy
   matches exactly, the middle copy has different spacing and the oldest
   says 76.
2. Choose **Compare the west lagoon** and **Open source**. It switches to
   the other report. The board stays in place. **This page** filters cards
   to the address you are reading.
3. Choose **Review**. Three passages match their latest saved copies.
   Filter to **Lost match** and select **Repeat the survey**. The current
   saved text lacks the line about the waterline even though you can see
   it on the live sample page.
4. Choose **Quote history**, select an older matching version and press
   **Open saved copy**. Read its context without opening the website.

![Review of four cards with one passage that was present in the previous copy](images/board-review-4.0.png)

## Build a board from your own sources

Open a standard web page and press **Ctrl+Alt+R** or choose **Boards**.
Use **+** to create a board and the menu beside the name to rename it.
The current board receives new highlights.

| Goal | How |
| --- | --- |
| Keep a passage quickly | Select the text and press **Ctrl+Alt+H** or choose **Highlight**. The original quote becomes a Research Note. |
| Add your interpretation | Press **Ctrl+Alt+N**, write the note and check **Add to current research board**. |
| Bring in existing work | Choose **Add notes**, search and check the notes you want. A single note can appear on several boards. |
| Group ideas | Right-click a card to choose **Evidence**, **Question**, **Idea** or **Follow-up**. The role belongs to this card. |
| Reorder | Clear filters, then drag cards or use **Ctrl+Up** and **Ctrl+Down** in the list. |
| Edit or remove | **F2** edits the shared note. **Delete** removes just the link on this board. The back arrow undoes the last board change while available. |
| Return later | Search for a board in **Library Search** with **Ctrl+Shift+F**, or enter `octo:boards` in the address bar. |

Deleting a board leaves the notes in **Notes**. Deleting an original note
removes its links from all boards. The profile holds up to 32 boards and
500 notes. Linking an existing note does not use another note slot.

### What the highlight means

The panel checks the loaded standard tab for quotes from this address.
It uses nearby words to disambiguate repeated text when possible. If it
cannot locate a unique passage it shows **Repeated** or **Not found**.
After the page changes, use the refresh arrow to scan again. A limited
scan covers up to 120,000 characters, 16,000 DOM nodes and 100 quotations.
Content in frames, controls or parts of a dynamic page can be missed.

**Privacy.** A site may detect the positions and colors of marks. The
desktop matcher keeps your note bodies out of the page. Close the panel
or turn off **Show highlights** before opening a sensitive page. The profile
remembers this choice across restarts. Private tabs cannot change it or
contribute new quotes.

With highlights off, **Open source** switches pages without showing marks.
Choose **Locate once** on the current page to temporarily mark just that
card. The site can detect these marks too. Clear **Only this card**, leave
the page or close the board to end the preview. The saved setting stays off.

## Check a source offline

Use **Ctrl+Alt+S** to save the page's readable text while you have it
open. After the page has changed, save it again. **Review** compares the
current and previous saved text for each source on the whole board.
Multi-passage summaries can contribute more than one row.

| Result | What to do next |
| --- | --- |
| Exact match or Spacing changed | Read the surrounding text to confirm the meaning. |
| Repeated or Not found | Inspect the versions. A repeated phrase may have more than one plausible location. |
| Lost match | The previous saved copy had a unique match. It is missing or ambiguous in the current copy. |
| Unchecked | Look for a missing quote, a non-web note, or a missing or unreadable saved copy. |

**Copy counts** copies totals for the whole board, with titles, passages
and addresses omitted. **Quote history** checks all the available
versions of one quotation. The results concern text presence only.
Extraction can omit a paragraph, and a match alone cannot establish that
a statement is true.

![Quote history showing an exact match, a spacing change and a missing passage](images/quote-history-4.0.png)

## Read a passage and take a note

Press **F9** on a page, or open **Saved Pages** with **Ctrl+Shift+Y**,
select any version and choose **Reader View**. The saved copy opens
offline. Its date and original address help identify the version.

![Reader View in sepia with the paragraph guide on and scroll progress at 33 percent](images/reader-4.0.png)

- **Appearance** offers Match browser, Light, Sepia, Night and High contrast.
  Choose a typeface, line spacing and column width. **A−** and **A+**
  adjust the text from 14 to 36 pixels. Check **Use for new Reader tabs**
  to save a default. Changes made while reading in
  private stay out of your saved preferences.
- Switch on **Guide** and click a paragraph. Use **Alt+Up** or **Alt+Down**
  to step through the text. The progress bar measures scrolling.
- In **Passages**, type a phrase such as `86 sandpipers` or a paragraph
  number such as `#2`. Inspect the preview and choose **Go to passage**.
  A phrase search selects the matching words in the reader.
- Choose **Note** or press **Ctrl+Alt+N** to capture a selection from a
  standard web source. The note keeps the original address. The reader is
  a text extraction, so check the source when layout or media matters.

![Passage search with the matching words selected in the preview](images/reader-passages-4.0.png)

## Share a selection

Choose **Export** on the board. Check only the cards you want, then review
the text and address on the right. Titles, roles, quotes and web addresses
can be sensitive. **Include my notes** starts off. Cards without a quote
are skipped unless you include note bodies.

![Export preview with only the three North Inlet cards checked](images/board-export-4.0.png)

Use **Copy Markdown**, **Save Markdown** or **Save HTML**. The printable
HTML works offline and contains no scripts. Here is the sample in
[HTML](examples/sample-board-4.0.html) and [PDF](examples/sample-board-4.0.pdf).
Both documents and clipboard contents are unencrypted. For complete page
text, use the [offline reader export](saved-pages.md).

## Move your research to another profile

Create both backups if you want your board links **and** their dated
source text. Restoring a board alone brings its quotations and notes.

| File | Create it from | Contents |
| --- | --- | --- |
| `.octoresearch` | **Data > Research Backup** | All notes, including standalone notes, board names, card roles and order. Password required. |
| `.octopagesx` | **Ctrl+Alt+B** with **Protect with a password** checked | Saved text, versions, addresses and dates. Requires 4.0. |
| `.octopages` | **Ctrl+Alt+B** with protection off | The original unencrypted Saved Pages format, also readable by 3.9. |

Choose **Create backup**. For a protected file, enter and confirm a unique
password of at least 12 characters. Keep it separately. Leading and trailing
spaces matter on unlock and do not count toward the minimum. **There is no
password reset.** Verify you can open the backup before removing any originals.

![Saved Pages Backup with password protection enabled](images/protected-backup-4.0.png)

In the destination profile choose **Open backup** in the corresponding
window. Restore the Saved Pages sources you want. In Research Backup,
select boards and any standalone notes. A shared note is added once.
Use **Show local edit** to compare a conflict. Both edits survive and
an incoming board gets a distinct name when necessary. Check the totals
before **Restore selected**. If the selection exceeds capacity, choose
fewer groups. **Undo last restore** for research is available in that
window until you close it or the research changes.

![Selective research restore showing a changed note and a distinct destination name](images/research-backup-4.0.png)

Open only backups you trust. The application uses
[scrypt](https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/#scrypt)
with a random salt and fixed work parameters, followed by
[AES-256-GCM](https://cryptography.io/en/latest/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM)
with a fresh nonce. It authenticates the protected file before parsing
records. These protections apply to the exported file. Local settings,
notes and saved text are still unencrypted. See [Security](../SECURITY.md).

## Find a command you use often

Press **Ctrl+K** and type a name, shortcut or keyword. Filter by category.
If a spelling suggestion appears, accepting it searches again so you can
review the action before running it. Pin up to eight commands with **Pin**
or **Ctrl+D** inside the palette. In a normal browser tab **Ctrl+D** still
adds a bookmark. Private tabs keep your saved pins unchanged.

![Command search filtered to research with Research boards pinned](images/command-palette-4.0.png)

Press **F1** for the current keyboard shortcuts. Search or filter by category,
use **Run** for an available command, or **Copy list** to keep the visible
rows as plain text. Some shortcuts need a particular tab or a split view.

![Dark keyboard shortcut guide with the Research category selected](images/shortcut-guide-4.0.png)

See the [4.0 checks and limitations](validation/4.0.md) and the
[guide to comparing tabs](comparing-tabs.md).
