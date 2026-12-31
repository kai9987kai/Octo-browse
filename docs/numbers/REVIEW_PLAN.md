# Additional review checks for the 4.4 preview

These checks supplement the [original plan](PROTOCOL.md). They leave its
datasets, comparisons, thresholds and failure rules unchanged.

- Field discovery should let a reader identify which labels changed at
  least once without tracing each one. Compare its counts with separately
  tracing every label, including awkward cases with unsupported values,
  alternate units, repeated fields, a break in a series, time ties and
  interleaved sources. Require identical clear counts, comparisons,
  equivalent rewrites and changes. Count editions and visits to saved
  bodies. Test a dense collection and cancellation. Claim the number of
  reads avoided only on the measured fixture.
- Allow a separate, explicit review of campaign tags. Compare keeping the
  original checked addresses, a simple drop-the-whole-query shortcut and
  the conservative preview on the same deterministic cross product of
  ordinary search parameters, tracking fields, fragments, duplicates,
  unfamiliar fields, empty delimiters and possible signed links. Count
  altered non-campaign fields and wrongly rewritten ineligible links. A
  missed opportunity to clean a link cannot be counted as a clean link.
  Require zero loss of retained query or fragment bytes and no rewrite
  for the ambiguous examples. A selected change must show its full before
  and after address, detect collisions and be reversible. It must never
  navigate, silently change unchecked links or edit a saved workspace.
- These are literal syntactic checks on fictional data. They cannot show
  that a site treats two addresses alike, that an address contains no
  private data, or that a field is an accurate real-world measurement.
