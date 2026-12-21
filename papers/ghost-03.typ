#import "style.typ": *
#set document(title:"One pass or a cache? A paired inventory of 100 Python distributions")
#show: body=>paper("03",body)
#meta[CONTROLLED COMPARISON   /   CPYTHON 3.15.3   /   WINDOWS X64]
#title[One pass or a cache? A paired inventory of 100 Python distributions]
#callout[The grouped implementation beat the previous cache in *83 of 90 paired rounds*. The full inventory produced the same 1,118,485 bytes of JSON. This was a separately designed engineering change, not a patch discovered by the autonomous scanner.]
#section[One ordinary task, three implementations]
We placed the original METADATA files of 100 public PyPI releases in local dist-info directories. Each measurement includes discovery, sorting, warm file reads, parsing and serialization of the complete inventory. Registration, downloads, installation and interpreter startup are outside the timed task. No code from those packages was imported.
Instead of scanning for each distinct name, a new adapter groups ordinary text headers in order. It preserves first values for single-use fields and lists for repeated fields. It falls back to the previous path for subclasses and nonstandard policies.
#section[Results across two cycles]
#data(4,("Cycle / process","vs. stock","vs. cache","Wins vs. cache","Main  /  1","42.76%","20.81%","13 / 15","Main  /  2","40.50%","20.41%","15 / 15","Main  /  3","38.88%","18.69%","13 / 15","Repeat  /  1","37.50%","14.21%","13 / 15","Repeat  /  2","38.48%","19.21%","15 / 15","Repeat  /  3","42.99%","18.70%","14 / 15"))
#sub[Time saved = 1 − median(grouped time / comparator time) over the 15 paired rounds in each process. Source: studies/GHOST-03/{inventory,recheck/inventory}/run1–3/timings.csv, case ALL.]
#section[Limits and negative results]
The repeated cycle used the same host and cohort. Five of 300 per-document comparisons in the primary cycle were over 5% slower than caching. Of 92 selected upstream tests per variant, 88 passed and four were skipped; only three directly called Message.json. The full CPython suite was not run.
In a separate search, all 8,256 held-out membership probes were misses. None of the 48 expressions received a deployment recommendation. The inventory result is not evidence of automatic optimization across 100 applications.
#sub[#link("https://www.python.org/downloads/release/python-3153/")[Runtime]   ·   #link("https://raw.githubusercontent.com/python/cpython/v3.15.3/Lib/importlib/metadata/_adapters.py")[Original adapter]   ·   Chart export: data/inventory-ms.csv   ·   Citation key: ghost2026study03]
