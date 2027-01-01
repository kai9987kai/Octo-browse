# Page Map recheck

The 4.5 rerun on Python 3.12 and the first 4.6 attempt on Python 3.13 both stopped in the Windows landing exercise. On the former it was point u1 in the swapped-heading case. On the latter it was u6 in the case with an extra block. The destination still had its previous vertical position when sampled. Both used Qt 6.12.1. This observation alone cannot tell us why.

The 4.5 rerun later completed. Seven of eight Python / Qt / display combinations on 4.6 had completed when this follow-up was specified. For those seven, every position matched the corresponding published 4.5 run. Keep the failed attempts. Repeat the entire missing combination once with its original command, source and settings in a fresh test home. Count a second failure as a second failure.

## Matched series

Use `tests/live_map_benchmark.py` unchanged, first on Windows with Python 3.12.10 and then 3.13.14. Use Qt 6.12.1 and the matrix display scale. Each run opens isolated synthetic pages, never a normal profile. Run these checks sequentially after the main browser suite.

| Python | First | Second | Third | Fourth |
| --- | --- | --- | --- | --- |
| 3.12 | 4.5 | 4.6 | 4.6 | 4.5 |
| 3.13 | 4.6 | 4.5 | 4.5 | 4.6 |

Keep every exit status, duration and count of completed families. Do not repeat failed runs in this series. On success, check the raw geometry with `examples/check_landings.py`. Compare all 144 readings with the archived 4.5 measurements for the same interpreter and display. Keep order, family, direction, mode, target, viewport dimensions and both positions. Only elapsed time may vary. Require zero external requests and refusal to match the unrelated pages. A failed attempt cannot meet the geometry criterion.

Run the same comparison for all eight completed matrix combinations. Report the serial findings separately from the cross-version matrix comparison. This small series cannot rule out intermittent failures or establish a difference in reliability.
