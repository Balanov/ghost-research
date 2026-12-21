# GHOST 02 — research contract · 2026-12-20

The CPython 3.15.3 reproduction is distinct from the new search. Its previous GHOST-01 candidate and 40 authenticated inputs are known. The new search is exploratory. This is a local plan written before scanning, not a public preregistration or a blinded claim.

Scan Python source from CPython 3.15.3 (Lib), Django 5.2.7, pandas 2.2.3, pip 24.3.1, setuptools 75.3.0 and Pygments 2.18.0. No network in the scanner. Do not treat a syntax match as a performance win. Unknown projects are read as text only; untrusted code, setup files, build scripts and test suites never run. Run experiments only on pinned, reviewed code units with a separate workload. Leave original files unchanged. Emit reviewable unified diffs and report abstentions.

Hypothesis classes: repeated work in materialized nested maps; repeated module-level regex dispatch with literal patterns (even when the engine caches compiled patterns); invariant operations in loops. Trial candidates must be generated from the actual AST. Use an online learning controller with a warm start for all legal actions and finite search budget. Propose no changes automatically to upstream projects. A single winning transformation is not evidence of generalization.

The archived 'original' 20 METADATA inputs are for search only; the previously named 'new' 20 are for validation only. These inputs were already used in earlier studies. Add a fresh panel of 12 previously unused releases as an external workload check; lock before timing. Keep a release as the unit, not repeated calls. Application under study: UTF-8 bytes → parsed headers → metadata mapping → ordered JSON bytes. Secondary workloads: isolated text normalization on public release fields. Measure each end-to-end task separately, do not pool. Compare against the unchanged implementation, a paired randomized order per block, all setup inside the hot path except module initialization and fixture I/O; cold startup is out of scope. Report ratio of paired wall times as median of per-release median ratios. Tracemalloc separate. Keep output hashes, not contact details. No claiming faster projects on the basis of function timings.

Before confirmation, require identical results on development inputs and targeted boundary/property cases. Reject failing variants before timing. A provisional review candidate must also preserve all validation and external outputs, save at least 10% median time separately on each validation panel in every confirmation process (3 processes, 11 paired rounds), have no more than 20% of cases regress by >5% per panel/process, and not raise the median peak traced allocation ratio above 1.25. Report exceptions, non-winners and per-case tails. These thresholds are engineering filters; no p-values or claim of universal semantic equivalence.

External wheel panel (distribution==release):

~~~
anyio==4.7.0
blinker==1.9.0
filelock==3.16.1
iniconfig==2.0.0
itsdangerous==2.2.0
joblib==1.4.2
markupsafe==2.1.5
more-itertools==10.5.0
networkx==3.4.2
platformdirs==4.3.6
sniffio==1.3.1
typing-extensions==4.12.2
~~~

Use first lexicographic pure-Python none-any.whl; if absent use first lexicographic wheel, extracting metadata only. No substitution for an unavailable release.
