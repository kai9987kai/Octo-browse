# Portable exit comparison

An application can exit successfully and leave files in its temporary folder. During the Windows installer comparison, two 4.6 portable launches displayed a cleanup warning. One was the temporary-session check and the other was Page Map. Both processes returned zero. The earlier Unicode-path run returned zero with empty temporary folders for all ten modes. The comparison below was fixed after those observations and before the additional launches.

## Scope

The question is whether the same residue appears in a separate serial run of those two modes on the published 4.5 and preview 4.6 executables. Both use the existing PyInstaller one-file packaging. Both copies must match pinned hashes. Never run a file based on its filename alone. Neither installer is invoked.

Four blocks each contain both modes in both versions. The order of the versions within the eight pairs is `45→46, 46→45, 45→46, 46→45, 46→45, 45→46, 46→45, 45→46`. The mode order by block is temporary then map, map then temporary, temporary then map, map then temporary. Each version leads twice per mode. Keep all launches and count a timeout as a failed attempt. Stop on insufficient space or unexpected inputs and retain the partial records. Do not retry individual failures to change the outcome.

The previous warnings appeared under concurrent load. The follow-up uses a single packaged browser at a time after the browser test suite. It cannot establish why the warnings occurred or their frequency in ordinary browsing.

## Repeat locally

Use a trusted source tree and the two specific Windows x64 executables, with at least 1.2 GB free before each attempt. Choose a fresh local directory under an existing parent. The comparison uses a temporary copy, an isolated test home, a Unicode path and a private log per launch. A cleanup warning can require a manual acknowledgement. Record it even if the process then returns zero. No ordinary profile is required.

```powershell
python -I -S -B packaging/check_portable_exit.py --previous ../OctoBrowse-4.5.exe --preview ../OctoBrowse-4.6.exe --output ../exit-check
```

The test checks the process result, remaining files in the temporary folder, leftover unpack directories, other files under the test home and markers for temporary profiles or Cortex preferences. A separate count covers the Windows graphics cache. Graphics cache entries do not count as browser data. The inventory is deliberately narrow and cannot establish that the whole operating system left no traces.

`exit.json` contains counts, arguments, order, times, log digests and executable hashes. It contains no local paths or log contents. Keep the working folders and logs private. The test removes its own verified executable copies. It leaves the isolated homes for inspection. The no-argument command checks the recorded results without launching either executable.

```powershell
python -I -S -B packaging/check_portable_exit.py
```
