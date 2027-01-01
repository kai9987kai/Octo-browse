# Which saves can I include together?

Follow-up to [Reading plan](READING.md). The first planner and its
single-stop menus already passed the small exhaustive study. This
protocol precedes the implementation and evaluation of coordinated
choices. Keep all previous tests. The new checks are supplementary.

## Reader's question

I have some particular saves in mind. Include them all. What is the
smallest set of additional visits that still covers this selection?
Which other dates would work at that size, and which would cost me
an extra visit? If I change one decision, keep as many of my other
stops as possible. Nothing about opening a page indicates that I read
it. No automatic tracking, permanent marks or changes to Saved Pages.

Count the same evidence as before. Both endpoints are compulsory.
Each explicitly included save is a further one-point interval. Use a
directed edge from an earlier edition to a later one if no requirement
falls strictly between them. Every complete plan is a path between
the endpoints and vice versa. Count shortest paths in both directions.
A save can occur in a shortest plan when its two distances sum to the
minimum length. Multiply the two counts to find how many such plans
pass through it. A save outside all shortest paths costs exactly one
extra visit, since adding it cannot invalidate the other stops.

Preview a shortest path with the most stops in common with the current
plan. Break remaining ties by preferring the later version at the first
difference. Count **all** shortest paths before tie-breaking. Keep the
single-stop menu, which holds all other stops fixed. Offer coordinated
choices separately and show their effects before accepting them.

## Checks fixed in advance

1. Use every history and selection from [the first study](READING.md),
   including repeated text, absence and adjacent order changes. Also
   try every subset of the interior saves as explicit choices. Derive
   requirements directly from the raw strings. Try every possible plan,
   then compare its size, exact number of solutions, per-save counts,
   recommendation relative to the initial plan, every reason and
   every single-stop menu with the new method. Count occurrences of
   exact ties and visits saved compared with adding every requested
   save to the initial plan.
2. Use a six-save example with three distinct paragraphs present only
   in versions 2–3, 3–4 and 4–5 respectively. Check every combination
   of choices from each initial minimum plan. Count how often a change
   cannot be reached by replacing a single stop. Check whether keeping
   versions 2 and 5 together has the same cost as choosing either alone.
   This constructed case specifically tests interaction. Keep its
   results separate from the smaller panel.
3. At 250 saves use 82 disjoint runs of three interior saves followed
   by a run of two. Compare the exact count with the product of the
   run lengths. Exercise all-interior and no-interior requirements,
   repeated requests, invalid inputs and reversal explanations. Measure
   completion cost separately from building the map.
4. Require zero wrong answers, omissions or misleading explanations in
   the finite checks. Preserve failed trials. Check actual Qt controls,
   preview, cancel, reset, resizing, changes of scope, re-entry, walking
   the stops and invalidation. Keep choices temporary. The text version
   must stay free of source addresses, titles, dates and quotes.

These checks establish coverage of these specific observations. They
cannot choose which actual pages deserve a reader's attention or say
whether an event occurred between saves.
