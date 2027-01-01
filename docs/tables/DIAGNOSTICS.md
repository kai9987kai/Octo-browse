# Windows diagnostic comparison

The original Qt 6.8.2 comparison found one extra `Windows fatal exception: code 0x8001010d` block in each of 16 successful 4.6 logs. The matching 4.5 logs did not have those blocks. Without those extra lines the logs matched exactly. The split-pane command in this set had already needed a repeat. Its first failure stays in the [matrix](validation.json). An independent test of three older workflows was also scheduled before this follow-up.

## Question

Can either version produce this diagnostic when these commands run side by side in time on the same machine? Do the processes finish, and do they give the same visible test output as the corresponding archived 4.5 run?

## Procedure fixed before the new runs

Use the 16 entries in `windows_diagnostics` in the matrix, in order. Use the published 4.5 source and the same frozen 4.6 source as the matrix. Check that each command and every test and example script used by these 16 commands match between the two versions. Check the entry points against each version’s own source inventory. Preserve the Windows Qt platform, display scale, x64 Python 3.13.14, Qt 6.8.2 and Python fault handler.

Run one pair per command after the other browser workflows. For the first pair run 4.5 then 4.6. Reverse the order for the next pair and alternate throughout. Use a separate, disposable home and temporary directory for every launch. Run the jobs one at a time with the original five-minute timeout. Keep every exit including failures and timeouts. Do not retry individual failures. Halt if a source changes or disk space is insufficient.

For each launch keep elapsed time, exit, the unedited log digest and every fault code. Remove only complete blocks for the specific observed code for a second digest comparison with the original 4.5 output. Keep a count of the removed blocks. Any other lines still contribute to the second digest. A match on a previously silent command means only that the remaining log is empty. Count the diagnostics and process failures separately for each version.

The 16 commands were selected for a known difference. They cannot estimate a population frequency or identify a cause. A clean repeat cannot guarantee future launches will be free from diagnostics. Raw logs contain local paths and stay out of the source bundle.

## Reproduce

Under `environments` in [validation.json](validation.json), take the run with `qt` equal to `6.8.2`. For each selected name use its ordered argument list from `commands`. From a trusted source folder, use an isolated test account or disposable profile with `QT_QPA_PLATFORM=windows` and `QT_SCALE_FACTOR=0.6666666666666666`. For example, the main window smoke command is `python -B -X faulthandler main.py --smoke-test`. Capture the two output streams together. Keep the comparison separate from the [first attempt and retry results](VALIDATION.md).
