#import "style.typ": *
#set document(title:"Revisiting repeated metadata lookups in CPython 3.15.3")
#show: body=>paper("02",body)
#meta[REPLICATION   /   CPYTHON 3.15.3   /   WINDOWS X64]
#title[Revisiting repeated metadata lookups in CPython 3.15.3]
#callout[The same 20 metadata files required *618* calls to get_all in the standard implementation and *68* in a per-conversion cache. All ordered JSON bytes agreed. The main result is a change in conversion time, not in package installation time.]
#section[What changes when one name appears many times?]
The standard metadata adapter iterates over field names. For each occurrence of a repeatable field, it asks for every value with that name. The alternative remembers the converted pair for each exact spelling until the current conversion ends. It still replays assignments in order: normalizing two different names can produce the same output key.
#section[Protocol and results]
The GHOST-01 candidate was retested unchanged. Each fresh process processed the same 40 release files. The table reports the panel of 20 distinct releases originally used for validation. UTF-8 decoding, parsing, adapter creation, mapping and compact JSON serialization were timed; network and disk access were not. Method order was shuffled within each of 15 paired rounds.
#data(4, ("Process","Time saved","Saved ≥ 20%","Peak ratio","01","37.32%","16 / 20","0.896","02","40.85%","17 / 20","0.896","03","36.48%","18 / 20","0.896"))
#sub[Source: studies/GHOST-02/reproduction/extension/run1–3, observations.csv and inputs.csv. Chart exports: data/metadata-us.csv and data/header-calls.csv. Peak refers to traced Python allocations, not RSS.]
For each release, take the median of cached time divided by stock time within matched rounds. Subtract the median of those 20 ratios from one. In the first process the median difference of per-file median times was about 222 µs. The same 16 releases cleared the 20% threshold in every process.
#section[What the experiment does not show]
This is one Windows host and a convenience sample. On a small synthetic input with one Requires-Dist field the cache took about 21% longer in process two. The behavior of unusual policies and side effects is not established. The separate GHOST-02 patch search targeted four reviewed operations; it did not discover a general-purpose optimizer.
#section[Read the implementation]
#sub[#link("https://raw.githubusercontent.com/python/cpython/v3.15.3/Lib/importlib/metadata/_adapters.py")[CPython: Message.json]   ·   #link("https://raw.githubusercontent.com/python/cpython/v3.15.3/Lib/email/message.py")[Message.get_all]   ·   #link("https://www.python.org/downloads/release/python-3153/")[Runtime release]   ·   Citation key: ghost2026study02]
