# GHOST / 01 · Transfer, not just speed

Local analysis plan · 20 December 2026 · exploratory pilot, not a public preregistration.

**Question.** Can a first-match lookup transformation justify its setup cost across workloads, and is there evidence to deploy it automatically? A dictionary is not a new algorithm. The two studies have different units: source distributions in A and in-memory lookup batches in B. Neither is a population sample.

## Frozen convenience sample

Use the pure-Python universal wheel in each release (lexicographically first compatible filename ending in none-any.whl). These familiar packages span packaging, text, CLI, templating, testing and networking. Fix the list before inspecting source or timing. Record any unavailability; do not substitute.

|Distribution|Old|New|
|---|---|---|
|requests|2.31.0|2.32.3|
|urllib3|2.1.0|2.2.3|
|click|8.1.6|8.1.7|
|jinja2|3.1.3|3.1.4|
|pytest|8.2.2|8.3.3|
|rich|13.7.1|13.9.4|
|pygments|2.17.2|2.18.0|
|babel|2.14.0|2.16.0|
|pip|24.0|24.3.1|
|setuptools|70.0.0|75.3.0|

## A · Exposure, not a speed measurement

Inspect .py members of the newer wheels as text with ast.parse; never import the packages. Count parse failures. A broad candidate is a builtin-shaped next(generator, default) call with one synchronous generator, a single equality filter and one iteration variable; spelling alone does not establish the binding. A narrow site must additionally be nested in an explicit for loop or a comprehension in the same lexical scope, compare a direct field of the iteration variable to a name, iterate over a named collection, and yield the row itself. Include vendored code and report filenames. Neither a match nor its absence proves semantic eligibility or coverage of a different spelling. Do not time the packages or edit third-party code on this evidence. Original goal remains unproved unless at least 3 of 10 distinct programs are each accelerated by at least 20% in wall time on their own workloads, with matching behavior and no material memory regression. A corpus screen cannot pass that gate.

## B · Cost of first-match lookup

Use two adjacent-in-this-panel versions of each wheel as sources of ordered RECORD path strings. Rows: (old path, ordinal). Query all new paths in RECORD order, only the first new path, or repeat that first new path as many times as there are new paths. These are constructed tasks, not the packages' runtime behavior. No package source is part of the offline fixture. Also use two controlled workloads of identical size: 1,024 distinct rows, 128 probes, all for either the first or the last row. For all cases compare:

1. **scan** — direct loop, stop on the first equal key, append None on miss.
2. **eager** — build a fresh dictionary with setdefault on every invocation; first duplicate wins.
3. **defer** — use a scan until cumulative inspected rows reach four times the input length, then build the same dictionary for the remaining queries. Check between queries. The multiplier is an uncalibrated heuristic, not an estimated optimum.

Inputs are stable lists of pairs with exact str keys, and exact str queries. Exclude arbitrary objects, mutation, custom equality, iterators and side effects. No claim of automatic rule learning. Validate against an independent next-based reference on every task, duplicate keys, reordered queries, empty/missing data and 1,000 seeded random cases. Fail closed on a mismatch.

## Measurement and decision

In one local Python process warm all methods. Calibrate repetitions per method to about 4 ms per timing block (cap 50,000 invocations). Randomize case order and method order within each of 15 paired rounds, seed 20261220. Record wall-clock ns per batch including index construction, excluding fixture loading, initialization of input lists, and validation. Measure peak traced Python allocations including output separately with tracemalloc, taking the median of three fresh calls per case and method. No inference about RSS or other hardware. Report medians, raw paired observations, interquartile ranges and median paired speed ratios. The 15 rounds are technical repetitions, not 15 different computers. Report regressions and memory even when the time target passes. No population significance tests.

**Primary descriptive endpoint:** for each manifest regime count the packages where the median paired eager/scan time is at most 0.80. **Stress test:** is the ordering of eager and scan reversed for the two fixed-size controlled workloads? Compare defer to both; retain it even if it loses. No policy selection on these measurements. Any post-plan change must be disclosed in the report. Do not infer savings in money or general cross-program acceleration.
