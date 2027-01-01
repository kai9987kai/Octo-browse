# What happens when Pause at gaps is on?

This is a follow-up to [the uneven-layout checks](FOLLOWUP.md). The
unrestricted measurements were already visible when this protocol was
written. In particular the worst swapped-section result on Windows and
offscreen was worse than proportional scrolling. Retain all of those
measurements. Do not change the matcher, geometry, pause rule, fixture,
thresholds or user defaults for this check.

## Fixed procedure

Run the Windows x64 Python 3.12 environment on both the native and
offscreen Qt platforms, once each on the final application inputs. Use
the six pairs and six probe IDs from `tests/live_map_benchmark.py`.
Run each way. Use the same four manual pairs in the translated example.
Verify the unrelated pair still declines automatic linking. All pages
are generated in memory, with external requests blocked and counted.
Do not use a personal profile.

At each of the 72 positions per platform, exercise the actual matched
controller with its default pause setting, the existing proportional
controller, and matched scrolling with pausing off. Use separate sweeps
in that order. Check that the first sweep starts with the checkbox on.
Settle each input, sample the destination twice at least 48 ms apart,
and keep the starting scroll position, the controller's pause signal
and the final geometry. Never choose the better of two measurements.

Require exactly the same source and destination geometry for each
comparison. Allow 0.01 CSS pixels for an element's absolute top and two
pixels for the independently set source position and the proportional
control, as in the earlier renderer check. A pause must leave the
destination at its starting scroll position within one pixel. Every
other move must change that position by more than two pixels. Every
accepted default landing must agree with the same unrestricted matched
move within two pixels. Check the equal-page controls and both
landmarks per direction for unexpected pauses. Keep all failures.

## Reading the results

Show all 216 observations per platform. Separate the two alignment
headings from the four interior test positions per direction. Report
the retained and paused counts for each pair and overall. Compare
absolute errors from the reading line, 18% down the destination
viewport. Calculate median, nearest-rank 95th percentile and maximum
in CSS pixels for each method **on exactly the same retained points**.
For paused points report the two control errors separately. Never count
a pause as a perfect landing. Keep equal pages, reordered sections and
manual pairs visible even if the results go the other way.

This is a movement and coverage check on six synthetic layouts. It
cannot establish semantic correctness, measure reading speed or tell
how often the browser will pause on other pages.
