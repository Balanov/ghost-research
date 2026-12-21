# GHOST 04 · What happens after a scanner finds a patch?

**[Interactive case](https://balanov.github.io/ghost-research/) · [Exact patch](evidence/scan/site-00004-pattern_all.unverified.diff) · [All findings](evidence/scan/sites.json) · [Plan](protocol.json) · [Run A](evidence/pairs.csv) · [Run B](repeat/pairs.csv)**

GHOST received the whole [Inflection 0.5.1](https://pypi.org/project/inflection/0.5.1/) source distribution. It was not told a function name. The stock scanner at [ff68314](https://github.com/Balanov/ghost-research/commit/ff6831495b479e7dca6317e1659c066c1e56211b) parsed 4 Python files, found 4 functions, enumerated 18 alternatives and wrote one preview per function. Each was flagged **needs_workload**. The harness applies the first preview as-is, one at a time. It never chooses the fastest of 18. The new root CLI is a convenience wrapper, not a change to the detector.

## What someone still had to decide

The project and name-conversion use case were chosen deliberately, not sampled at random. After scanning and before timing we fixed the inputs, three workers, pair order policy, and 5% threshold in protocol.json. This is a local plan, not an external registration. A separate test harness supplies the workload and runs tests. GHOST does not know your bottlenecks or generate realistic benchmarks for arbitrary applications.

Example: a code generator needs a list of Python-style field names. Both implementations convert InstanceId to instance_id. The patch moves two literal regex patterns out of underscore() and calls the compiled patterns directly. Python already caches regular expressions; this is not a claim that the original recompiles both patterns for every name. The experiment measures the change as a whole, not the cost of any one internal operation.

Data: [Botocore 1.35.54](https://pypi.org/project/botocore/1.35.54/) service models (Apache-2.0), read as JSON only. No calls to AWS. Timed work: parse the uncompressed schema bytes in memory, visit structure members in order, convert every occurrence, serialize the ordered list as compact UTF-8 JSON. The EC2 model has 7,665 occurrences (1,951 distinct names); S3 has 1,346 occurrences. No file I/O, decompression or interpreter startup is included. This is a designed consumer using public inputs, not an AWS SDK or application benchmark.

## What was measured

| Work, compared with the unmodified release | A · median time saved | B · same machine | Wins A / B |
|---|---:|---:|---:|
| **EC2 JSON → field names → JSON** | **12.92%** | **12.93%** | 47 / 53 of 60 |
| S3 JSON → field names → JSON | 12.58% | 12.63% | 52 / 55 of 60 |
| underscore on the EC2 name list | 32.65% | 31.34% | 60 / 60 of 60 |
| camelize on a precomputed list | 25.49% | 25.11% | 58 / 60 of 60 |
| humanize on a precomputed list | 27.83% | 28.21% | 60 / 60 of 60 |
| parameterize on prepared labels | 8.30% | 10.58% | 49 / 54 of 60 |
| Import + first underscore call, fresh process | 1.23% | 0.94% | 11 / 11 of 20 |

The figures compare separate patches; do not add the gains. The original and **each** patched variant passed all 455 upstream pytest cases in each cycle. For EC2 both returned identical 132,030-byte JSON. The median within-pair savings were 4.39 and 4.73 ms per EC2 batch. Import plus one call has no convincing win: the last row is descriptive only; it measures import plus one call, without interpreter startup or a filesystem cache reset.

**Decision:** review the underscore patch if this work is repeated in batches. Do not apply it automatically. One machine, Windows 11 x64, CPython 3.15.3. The two runs use the same seeds and inputs. There is no independent hardware replication, application-wide claim or upstream adoption. An early setup attempt caught automatic CRLF conversion before tests or timings. The runner disables it for the individual git apply command and verifies the resulting source bytes.

## What actually ran? A separate, untimed follow-up

The scanner reads the syntax tree. It does not know whether a function will run zero times or millions of times. After the timing study we used [count_calls.py](count_calls.py) with CPython's sys.setprofile on the same 7,665 EC2 names. The two versions use the pinned sources above. Import and warm-up happen before counting. [calls.json](calls.json) is a separate diagnostic, not an extra group of timing samples, a third run or the basis of the thresholds.

| Calls during a warm batch | Stock | Patch |
|---|---:|---:|
| re.sub, module-level helper | 15,330 | 0 |
| re._compile, retrieve a pattern (checks the cache) | 15,330 | 0 |
| re._compiler.compile, actually compile a pattern | 0 | 0 |
| Pattern.sub, attempt substitution | 15,330 | 15,330 |

Do not add these counts: the calls are nested. This counts substitution calls, not successful matches. The patch resolves both patterns at import. We have **not** attributed all savings to any one internal step. The counting pass is deliberately kept out of the timers. The original timing protocol and both evidence directories are unchanged.

A separate counting wrapper called underscore("InstanceId") twice in each variant. It observed both entries in each version (2 → 2). This only describes that wrapper on that function. The counterexample in tests/test_entry.py uses a custom decorated strip method with an observable file write. Hoisting it changes the number of writes and decorator events from two to one even though the final bytes and return value match. No general equivalence for decorators or side effects is implied.

To repeat just the diagnostic from the project or kit root (CPython 3.15.3, downloads pinned artifacts if absent, executes the two reviewed Inflection variants):

~~~sh
python -I -B -S studies/GHOST-04/count_calls.py ../field-cache
~~~

## Recount or collect new samples

Run from the repository root or the extracted GHOST-04 folder. Python 3.12+ suffices to scan or recount. No pip installation. Choose a **new, not yet existing** report directory outside the input tree.

~~~sh
python -I -B ghost.py scan ../my-project ../ghost-report
python -I -B ghost.py demo ../inflection-scan
python -I -B ghost.py verify
~~~

Scan is offline and does not import the scanned files. Demo downloads a 15,091-byte source archive from PyPI, checks its hash and scans it without running it. Verify checks both recorded cycles and recomputes the metrics. For a new run, use the exact CPython 3.15.3 and Git (short writable path recommended on Windows):

~~~sh
python -I -B ghost.py repeat ../field-cache ../field-new
python -I -B studies/GHOST-04/audit.py ../field-new
~~~

Review field.py before execution. Unlike scan, repeat runs the known, hash-pinned Inflection module, its tests and pytest in local child processes. It downloads the pinned wheels and tarball if not already cached. No setup script, installation, cloud account or system Python change. Isolation flags are not a security sandbox. Use a trusted working directory. Share pairs.csv, tests.json and context.json after checking the machine details; do not publish the cache.

Each warm case has 20 pairs per process, three processes, three warm-ups per arm. The order is balanced 10 AB / 10 BA, then shuffled and interleaved across cases. The fresh-import series uses 20 separate pairs of child processes. For each series: time saved = 100 × (1 − median(patch_ns / base_ns)); absolute savings = median(base_ns − patch_ns) / 1,000,000 ms. The percentage is **not** computed from the two displayed medians. For example, in run B, import plus one call has separate medians of 19.85 and 20.06 ms, while the paired ratio suggests 0.94% savings. These different summaries can point in opposite directions. A warm result passes only with identical outputs, passing tests, and at least 5% median savings in each process. This is an engineering threshold, not a confidence level. Every observation is kept, including losses. Source licensing: [Inflection MIT notice](evidence/Inflection-LICENSE.txt). No Botocore models are redistributed.

## По-русски

Сканер сам предложил четыре изменения. Чтобы понять, стоит ли их применять, мы отдельно выбрали задачу и подготовили проверку. В основном сценарии получили тот же JSON примерно на 4–5 мс раньше. Один вызов после импорта — другое дело: убедительного выигрыша нет. Команда scan не трогает исходники и не измеряет скорость. Команда verify сверяет сохранённые данные; repeat собирает новые. Результат на чужом компьютере может отличаться.
