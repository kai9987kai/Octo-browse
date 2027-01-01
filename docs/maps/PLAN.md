# OctoBrowse 4.5 evaluation plan

Recorded before implementing the new engines or running the new comparisons.
The reference is [4.4](https://github.com/kai9987kai/Octo-browse/commit/a1e8366e4abc8c21ad9f997d15996b29b6a00011).
Keep all original tests, entry points, shortcuts, version formats, settings,
and the existing proportional split link and text comparison. The new
surfaces are on demand. Use disposable profiles and fictional documents.

## What would make these additions useful?

1. Can a reader go to a particular occurrence of a heading, keep temporary
   places and go back without using the page's own links or changing Find?
2. If two pages have different introductions or gaps, how far off is the
   other pane at the same passage? Does improved alignment survive
   swapped panes, an altered divider, zoom and manual correspondence?
3. Which exact paragraphs vanished and returned? Which appeared only
   between two saves? Can the tool distinguish a change in order from
   an insertion above an otherwise unchanged passage?

## Comparisons fixed in advance

- Use no page identifiers in the automatic matcher. It sees the same
  bounded headings and paragraphs as the map. Repeated equal labels alone
  cannot justify a link. Two manual correspondences can support translated
  text. Manual choices and automatic results are reported separately.
- Use the 4.4 rule of matching the fraction of the root scroll range as
  the control. Also compare the straight line through the first and last
  usable common points and the piecewise rule through all accepted points.
  Include equal layouts, changed text height, a long introduction, middle
  insertions, deletions, alternating gaps, reordered and repeated text,
  unequal viewports, and unrelated pages. Run both directions. Count
  skipped anchors, rejected links and placements beyond a scroll limit.
  Never assign zero error to a missing estimate.
- Separate common points used to fit the rule from unseen points **between**
  them. Use the same independently labelled positions for all methods.
  Report absolute error in CSS pixels and as a fraction of the destination
  viewport, median and 95th percentile, with per-family counts. Measure
  actual renderer landings separately. Target a halving of median error
  at unseen positions in the pooled changed layouts, no more than two
  pixels of error on identical continuous layouts and no automatic link
  without enough evidence. Keep a negative result if the target is missed.
  Never infer a human reading or comprehension benefit from geometric error.
- Independently enumerate small paragraph histories, checking all intervals
  containing two or more saves, plus all pairs of permutations through five
  distinct paragraphs. Use a simple nested-loop reference for order
  reversals, including duplicate and missing controls. Contrast with
  comparing counts at the endpoints and using changed paragraph indices
  as a proxy for reordering. Include Unicode, repeated paragraphs,
  intervening corrections, restored versions, HTML-like text and times
  that disagree with save order. Require no wrong offsets, false order
  witnesses or missed interruptions on the supported inputs. An exact
  wording change produces separate passages. Do not claim a semantic edit.
- Exercise short, tall and bounded large inputs. Record raw workload sizes,
  elapsed times, warm CPU and peak traced Python allocations separately.
  Do not generalize these fixtures to ordinary browsing speed or total RAM.

## Compatibility and privacy

Run the published 4.4 suite on an unchanged snapshot, repeat the complete
workflow after integration and compare the public source inventories.
Test actual Qt windows and offscreen mode. Cover mouse and keyboard input,
independent Find and forms, zoom, resize, swapping, stacking, hiding and
closing tabs, dynamic changes, stale callbacks, private and discarded
pages, hostile markup, cancellations and invalid backups. Permit no new
page visits in the controlled inspection and scrolling fixtures. A real
site may load content when scrolled. Check both the standard and optional
native paths using the existing tests. Keep failures and limitations in
the record and separate checked packages from unchecked platforms.

The Windows x64 builds, if produced locally, remain unsigned. Review
the exact inputs and every changed file. Leave previous downloads and
the working profile intact. No publishing is part of this preview.
