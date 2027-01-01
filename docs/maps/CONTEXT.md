# Following an edit with unchanged neighbours

Plan recorded after implementing exact paragraph histories and seeing the
six fictional Ridge Line editions. The missing-wording view alone cannot
answer which text was visible near the gap.

Locate two *exact* paragraphs bracketing the chosen occurrence. Require
each boundary to occur exactly once in every edition of the interval.
Also reject it if its order relative to any paragraph unique in both
editions reversed at an adjacent step or across the two endpoints.
Take the closest eligible boundaries in the reference edition. Decline
when a side has no such boundary. Use the same two texts across the
entire interval. Avoid the edges of the file as implicit landmarks.

Compare the ordered sequences of paragraphs strictly inside the two
boundaries. Preserve repetition, punctuation, Unicode, order and internal
whitespace. Ignore blank separators, as for Revision Map. Show every
edition, including empty sequences and a reversion to an earlier sequence.
Give each distinct sequence a local number in order of its first appearance.
A reader may follow any displayed passage back to its exact occurrence.
Do not call one text a correction, paraphrase or replacement of another.

Check against an independent nested-loop reference that operates on
plain strings. Use every length-four history of a six-state vocabulary
including insertions, changed wording, duplicate lines, missing boundaries
and displaced order. Inspect all occurrences in every edition, including
the outer paragraphs. Count abstentions, edition sequences, and verified
occurrences including duplicates. Require zero wrong boundaries, false
acceptances, missed supported histories, pattern mismatches or wrong
offsets. Check cancellation and a long history separately. These constructed
examples test consistency, without establishing the usefulness or semantic
identity of any passage in real writing.
