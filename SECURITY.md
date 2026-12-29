# Security Policy

Octo-browse is an experimental desktop browser prototype. Please report
security problems privately rather than opening a public issue with exploit
details.

## Supported Versions

Only the current `main` branch is supported for security fixes.

## Local OCTO-CORTEX candidate

The new Lab starts off. Select only public, non-sensitive text. The
foreground reader omits forms, controls, private tabs and child frames,
blocks common sign-in and payment indicators, and treats page instructions
as text. Filters cannot identify every secret in a visible article or an
imported saved copy. The Lab has no cloud action. Existing browser requests,
extensions, explicit AI features and trusted scripts keep their own rules.

The optional adapter and models have fixed locations and SHA-256 pins.
Do not install replacement DLLs or point the research tools at untrusted
Python checkouts. Build integrity checks do not establish publisher
identity. Windows candidates are unsigned. The Lab uses an inert copy for
style previews. A source jump is explicit and may cause the original site
to observe scrolling.

Saved feedback is opt-in and local, in an unencrypted numeric sidecar.
To remove it, open **Learning → Reset all** and confirm. Keep all
profile files, real queries, backups, screenshots and original pages out
of public reports. Use the [fictional lesson](docs/cortex/README.md)
to reproduce an issue. See the [privacy and lifecycle boundaries](docs/cortex/README.md#privacy).

## Reporting a Vulnerability

Report suspected vulnerabilities to the repository owner using a private
GitHub security advisory if available, or by direct private contact if this is
a fork without advisories enabled.

Please include:

- A short description of the issue.
- Steps to reproduce.
- Impact, including whether local file access, command execution, credential
  exposure, or browsing-data exposure is involved.
- Relevant OS, Python, PyQt6, and PyQtWebEngine versions.

## Known Prototype Risks

- Python plugins and the extension lab are trusted local automation, not a
  sandbox. They are disabled by default behind an explicit Developer Mode.
- The trusted extension action intentionally preserves the original prototype's
  full Python execution behavior. Treat it as local code execution.
- API keys use the operating-system credential vault through `keyring` when a
  backend is available. The app retains a JSON fallback for unsupported source
  environments and reports this limitation in the README.
- Private tabs use an off-the-record Qt profile, but the application has not
  undergone a full privacy/security audit.
- Board highlights can reveal which passages you marked to a site. Turn off
  **Show highlights** before visiting a sensitive source. The profile
  remembers the setting. **Locate once** temporarily reveals the selected
  card's marks on the current page. Clear **Only this card**, leave the
  page or close the board to remove them. Highlighting keeps note bodies
  in the desktop application. Review web addresses and quoted content
  before you share a document or paste a copied report.
- Local notes, settings and saved text are unencrypted. In 4.0, only the
  exported `.octopagesx` and `.octoresearch` files receive password
  protection. The original `.octopages` files, HTML and Markdown are plain
  text. Keep a separate copy of your password. There is no reset option.
- Open backups only from trusted sources. Review addresses before opening
  them. A restored note can refer to a website or a local file. The sample
  profile is temporary, but exports and downloads made from it persist.
- Read Aloud uses the cloud-based Google Text-to-Speech service. Private-page
  text requires confirmation on each use; generated audio is temporary.
- Release binaries are not Authenticode-signed by default. Verify published
  artifacts against `SHA256SUMS.txt`; SmartScreen trust requires a separately
  configured signing certificate.
- The ad blocker implements a tested EasyList subset, including resource-type
  and first/third-party semantics, but is not a full uBlock Origin replacement.
