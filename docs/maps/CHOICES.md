# Which passages have an alternative?

This follow-up was planned after the 4.5 alignment and reflow panels and
the first desktop walkthrough. They exposed two limitations. A reordered
section can lead to large errors and equal text can mean different things.
Keep the previous methods, receipts and weak cases. Do not replace the
selected alignment by default. This panel measures ambiguity in reading
order only.

## Question

For each eligible one-to-one match, does every longest sequence in page
order use this pair? Does just one of several equally long orders use it?
Would including it shorten an order? Could a user's manual pairs make the
pair impossible? Let a reader inspect the actual text and nearby heading
on each side, choose a pair or skip all ties. Count a heading change as
context for review only. It cannot establish whether two passages have
the same meaning.

Use the existing exact-match eligibility rules. Repeated labels, partial
scans and user-disabled matching keep their existing limits. User pairs
are binding even when their wording differs. Geometry may further restrict
the usable positions. Distinguish the text order from scroll reachability.

## Fixed checks

1. Enumerate every permutation of one through six distinct candidates.
   Try no manual pair and each possible single manual pair, including
   pairings of different text. Enumerate all subsets for an independent
   reference. Keep every eligible longest sequence respecting that choice.
   Check every label, the picked sequence, its length and the intersection
   of all longest sequences. Require zero errors. Record ties that the
   original method accepted and alternatives it left out.
2. Build 32 independent two-way swaps, bracketed by fixed first and last
   passages. Check the resulting 2^32 equally long orders without enumerating
   them. Resolve one swap by hand. Test an 800-passage boundary and refusing
   contradictory user pairs. A repeated heading and a changed nearby heading
   need independent tests.
3. On the original desktop guide, review the clock and flags. Choosing one
   must constrain the order and Undo must restore the previous alignment.
   Inspection alone must leave both scroll positions unchanged. Test
   closing on page changes. Check that restricting ties with too few
   interior matches suspends the link instead of inventing positions.

The aim is exact, inspectable choice. There is no claim that restricting
ties helps scrolling on average, solves homonyms or detects truth.
