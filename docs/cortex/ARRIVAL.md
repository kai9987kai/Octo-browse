# What it costs to open the Lab

**Keep the current implementation.** A prototype delayed building five
panels until the user opted in. It also avoided reapplying identical
style sheets. The welcome page was cheaper and the first results
arrived sooner. Clicking Enable, however, took a median 200.10 ms,
above the [150 ms limit](ARRIVAL_PROTOCOL.md). All eight first activations
were slower. The two changes were tested together. These data cannot
attribute the effect to either change alone.

## First use

Eight pairs of fresh Windows processes used Python 3.12.10 and Qt 6.12.1
without a native adapter. The orders alternated. Both versions left
Cortex unloaded at the dashboard. The clock below starts at the explicit
request to open the Lab. Columns show medians. The last column uses
differences within each pair.

| First opening | Current 4.1 | Prototype | Paired change |
| --- | ---: | ---: | ---: |
| Welcome, ms | 697.81 | 327.46 | −375.21 |
| Extra host working set at welcome, MiB | 21.37 | 12.05 | −9.25 |
| Qt descendants at welcome | 824 | 141 | −683 |
| Enable, ms | 17.86 | 200.10 | +181.93 |
| Load lesson, ms | 65.26 | 70.88 | −0.65 |
| Open through usable results, ms | 781.51 | 592.58 | −191.29 |

The direct lesson on reopening and a third run using Enable again cost
131.48 and 128.15 ms less respectively, measured as paired medians
through results. After the third close the paired change in host working
set was −0.85 MiB. These samples include event delivery and repaint
off the visible desktop. They exclude scripted pauses and separate
renderer processes. Results may vary on other machines. The longer
[memory check](validation/dock-memory.json) uses the optional adapter
and a different observation schedule.

Each of the 48 openings rendered the same six tabs and nine Original
results with the same ordered quotation digest. Every quotation resolved.
No intercepted external request or saved preference file was observed.
The first untimed prototype produced 66 errors in 187 tests because
Learning asked for a result row before Explore existed. After guarding
that read the same 187 tests passed. Only that corrected prototype was
timed. The application retains the earlier code in both files.

## Inspect without running a desktop

The [input record](validation/arrival-plan.json) pins both implementations,
the protocol and the probe. The [measurements](validation/arrival-measure.json)
contain every pair. The [change record](validation/arrival-changes.json)
includes both preflights and a unified diff. From the source root, run
the following with a standard Python interpreter.

```powershell
python -B -S -m research.cortex.check_arrival
python -B -S -m research.cortex.check_arrival --diff
```

The first command checks the digests, sources and decision. The second
prints the two-file prototype. Neither command modifies a checkout.

## Repeat in fresh disposable folders

Extract the trusted source ZIP twice, into sibling directories called
`current` and `prototype`, with `main.py` at each root. Keep both free
of generated DLLs. Use a Windows x64 Python environment with the desktop
dependencies. From `prototype` run the following only after reviewing
the diff. This creates the prototype in that disposable copy. The old
measurements remain intact.

```powershell
python -B -S -c "import subprocess as s, sys; d=s.check_output([sys.executable,'-B','-S','-m','research.cortex.check_arrival','--diff']); s.run(['git','apply','--no-index','--check','-'],input=d,check=True); s.run(['git','apply','--no-index','-'],input=d,check=True)"
$env:QT_QPA_PLATFORM = 'windows'
$env:QT_SCALE_FACTOR = '0.666667'
python -B -m research.cortex.arrival --earlier ..\current --output ..\new-pairs.json
```

The probe runs Python code from both folders and requires a trusted
reference tree. The scale compensated for a 150% desktop in this trial.
Check the recorded scale and file digests before comparing new timings.
