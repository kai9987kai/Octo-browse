# Reading positions on uneven layouts

This follow-up was specified after seeing the first geometric panel. Keep
that panel, its targets and its two weak cases (reordering and sparse
manual pairs). The original small median reflects many exactly rigid
sections. The question here is how often that advantage survives local
changes in line wrapping, spacing and block order.

## Independent simulation

Use the same committed matcher, interpolation and pause rule as the first
desktop tests. Use a single seed of 450627. Generate 32 paired layouts per
family. Place 16 sections with a heading, a sub-section and two independent
checkpoints per section. Every checkpoint is outside the feature set.
Change viewport height, draw a new height for each right-hand section and
vary the internal breakpoints. Run both directions.

Include a completely equal control and six challenges with automatic
matching. The challenges are local reflow, a long introduction, a missing
middle, alternating gaps, one repeated heading in three sections and
swapped sections. Include a seventh challenge with headings that sound
identical but belong to different sections. Keep this misleading-label
test in the pooled automatic results. Report a separate sparse manual
test and an unrelated pair. Always count declined layouts, off-page
measurements, mismatched anchors and pauses.

Compare proportional, first/last line and piecewise interpolation on
the same source positions, before any abstention. Report the same three
methods on exactly the subset that the default pause rule allows, with
its coverage. Show both directions, CSS pixels, fractions of a destination
viewport, median, p95 and maximum. Report all families even on a loss.
Apply the original halving target to the pooled automatic directions,
with no claim of a user benefit. Report each pair's median paired error
difference against both controls. Give exploratory 95% percentile intervals
for the mean of those differences using 2,000 paired resamples of layouts
within each automatic family, with seed 450628.

## Renderer check

Use synthetic local documents and a request blocker. Run the actual
proportional and matched controls in a Qt split. Test equal pages, a
long introduction, unequal text heights, a large gap, reordered sections
and a manual pairing across languages. Measure at least four unused
positions plus two reachable anchors per direction for each. Comparisons
use unrestricted matched scrolling. Verify pause behavior, document
invalidation, changing pane sizes and source isolation separately.
Measure in CSS pixels from the intended reading line using the rendered
destination element. Keep the viewport dimensions, outliers and per-probe
measurements. Explicitly check unrelated text cannot enable automatic
linking. Report the same median and two-pixel targets where applicable.

These studies use original synthetic geometry and an offline browser.
They cannot estimate how common these layouts are, establish a semantic
match or measure comprehension.
