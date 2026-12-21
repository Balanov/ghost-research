# GHOST-01 / extension protocol · 20 December 2026

This is a locally frozen exploratory follow-up, not a public preregistration. The original experiment and its rerun are already known. Do not pool the three timing series. No automatic transfer or AI discovery is being tested. No original archive member is changed.

## A · Missing competitor

Use the actual two layouts of swap.py and add exact-key memoization of the first match or miss for one batch. Compare against scan, eager and defer, under the original immutable-string contract. For a stress panel fix N=1024, Q=128. Use 1, 2, 8, 32 or 128 distinct labels at front, back, randomly scattered or all absent. Use two schedules with identical counts (clustered or shuffled), plus skewed and mixed-miss cases. Include the 30 path-manifest tasks in a separate stratum. Validate output identities. Report losses, not just wins. Mechanism, not novelty: a repeated lookup need only be computed once within an immutable batch.

## B · Application test, CPython 3.13.12

Re-use the 20 pinned pure-Python wheels in the original lock as a development panel. Freeze the following separate 20 public releases before observing their timings. Convenience sample, not a population. Select lexicographically first none-any.whl. Report missing wheels, never replace. The units are releases, not independent Python installations.

|Distribution|Version|
|---|---|
|attrs|24.2.0|
|beautifulsoup4|4.12.3|
|boto3|1.35.54|
|certifi|2024.8.30|
|colorama|0.4.6|
|fastapi|0.115.4|
|flask|3.0.3|
|h11|0.14.0|
|httpx|0.27.2|
|idna|3.10|
|markdown-it-py|3.0.0|
|packaging|24.2|
|pluggy|1.5.0|
|pydantic|2.9.2|
|python-dateutil|2.9.0.post0|
|six|1.16.0|
|sphinx|8.1.3|
|starlette|0.41.2|
|typer|0.12.5|
|werkzeug|3.1.3|

Treatment: cache the converted (name, value) pair per exact raw field name within one conversion. Replay outputs in original order; do not discard duplicate values. Comparator: original CPython Message.json. Include a matched uncached implementation to isolate code differences. No edits to Python. Two scopes: (a) JSON-compatible mapping from parsed metadata; (b) UTF-8 METADATA bytes through text decoding, email parsing, CPython adapter construction, conversion, and JSON serialization. No network, install, file I/O, ZIP decompression or hashing inside timings. Validate byte equivalence of non-sorted JSON, including order, repeated fields, case, normalized-name collisions and keywords. Fail on any difference. Count repeated get_all calls separately from timings. Never import third-party packages; do not publish raw metadata or addresses. Test does not cover arbitrary nonconforming metadata, side effects, alternate Python versions, or installs.

Primary descriptive endpoint: median across the 20 new packages of the per-package median paired cached / stdlib time for full conversion; also count ratios <=0.8, >1, and >1.05. Success criterion for follow-up, not the original paper: at least half of all 20 new releases reduce full time by >=20%, no observed output mismatch. Report peak traced allocations separately and the same ratios for mapping and the development panel. No inference from repeated timings to different hosts. Report synthetic duplicate scaling separately: 1, 8, 32, 128, 512 repeated Requires-Dist fields. Mixed-case and collision probes are correctness tests, not timings.

## Trial structure

Use a fixed random seed, shuffled method order within randomized case blocks, calibrated iterations (~2 ms target), warm inputs, per-call perf_counter_ns and separate tracemalloc peaks (median of three). Use 15 paired rounds per case. Record raw observations and software versions. No removal of outliers. Compare paired ratios not ratios of marginal medians. Technical repeats only. Thresholds and descriptive spread are not p-values.
