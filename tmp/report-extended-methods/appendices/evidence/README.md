Appendix A evidence captured on 4 October 2026.

Run from the report directory in PowerShell:

```powershell
& D:\Thesis\Safe-Input-Region\.venv\Scripts\python.exe appendices/reproduce_appendix_evidence.py --repo D:/Thesis/Safe-Input-Region --repeats 9
```

The script preserves the software checkout and historical results. It writes
new measurements, source snapshots, JSON records and generated LaTeX tables here.
Rebuilding the thesis uses `& .\build.ps1` from the report directory.

`ad_comparison.json` contains derivative endpoints, point checks, timings,
traced Python allocations, affine certificates and Newton iterations. These
small illustrative measurements are not scaling benchmarks. Auto resolution
for the smooth gradient occurs outside its timing.

`current_graph_replays.json` replays 13 saved graphs with explicit current
settings; it does not independently regenerate source conversion. Its values
are distinct from the historical tables and `validation_exact_runs.json`.

`exact_run_configurations.json` and `division_certificate_excerpt.json` are
historical projections. Their formatted strings and acceptance labels do not
independently prove strict outward rounding or zero-tolerance containment.

`reproducibility_manifest.json` identifies the current dirty checkout and Python
environment. `source_snapshot.zip` preserves source bytes, case sources,
certification tests, historical records and replay graphs. `snapshot_manifest.json`
supplies SHA-256 hashes for the ZIP and every included file.
`dependencies-lock.txt` inventories installed packages, including optional
platform-specific dependencies, without asserting portable installation.

For reproduction elsewhere, unpack the ZIP into a new directory, use Python
3.12 with the applicable recorded dependencies, and pass that directory using
`--repo`. Use the script alongside the appendix source. Git fields are explicitly
unavailable when the extracted directory is not a checkout. Historical original
environments are not recovered by this procedure. Timing and memory vary.

The focused AD and rounding run passed 33 tests and 21 subtests. Unavailable
RNN/MLP/SPM settings and the underived feedback analytical maximum are marked
explicitly in the thesis.
