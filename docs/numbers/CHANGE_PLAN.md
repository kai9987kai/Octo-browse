# Comparing two backups · advance checks

This optional source exercise follows the 4.4 comparison and review plans.
It does not change their data, objectives, comparisons or thresholds.

Compare one explicitly chosen field in two read-only archives. Group
editions by existing saved source identity. Show the last row on each
side. Count additional steps only where the complete ordered sequence
for that source in the first backup exactly matches the beginning of
a longer sequence in the second. Use archive positions and record
equality, including the saved timestamp. Exclude local row IDs and
transient excerpts, as in the existing backup comparison.

Require exact agreement with these independent finite controls.

- Generate every ordered pair of words of lengths zero to three over
  three edition identities, omitting only two empty words. Determine
  the relation by list comparison and counting occurrences. Cover order,
  multiplicity and shorter branches. Require no extra steps for an
  ineligible pair. Test two interleaved sources and equal timestamps
  separately.
- Generate every word of length four over seven field states. Use the
  first copy for A and all four for B. The seven states are 60 minutes,
  one hour, 75 minutes, 90 minutes, missing, repeated and 12 kilograms.
  Compute the reference from the seven declared states and integer
  minutes. Compare each of the three edges for change, equivalence,
  a missing comparison and crossing an inclusive 75-minute upper limit.
  Count a return only for fully comparable chains with at least one
  change and equal endpoints. Do not bridge a gap.
- On the same fully comparable chains, compare the ability to tell if
  any change occurred using just the two normalized endpoints or all
  available adjacent steps. Count false positives and missed changes.
  The full method should recover returns concealed by matching endpoints
  with no new false positives. It reads more information. This is a
  check of a review workflow, not a prediction experiment.
- Exercise two actual fictional backups in each plain and protected
  combination, with a wrong password, malformed input, a changed file,
  repeated fields, unsupported units, untrusted metadata and a keyboard
  check of the example document. Require no changes to input archives,
  no titles, addresses or text outside recognized values in the body
  of the default example report, no external requests, and rejection
  of a changed report.

These controls cannot prove that a backup is authentic, that no
intervening event was missed or that the second file is newer.
