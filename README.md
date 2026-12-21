# GHOST · When is a cache worth it?

[Explore the 90 rounds](https://balanov.github.io/ghost-research/?lang=en) · [Русский](#по-русски) · [Complete research archive](https://balanov.github.io/ghost-research/GHOST-Research.zip) · [BibTeX](CITATIONS.bib) · [Checksums](docs/SHA256SUMS.txt)

![One pass won 83 of 90 paired rounds; each ghost is a single comparison.](assets/rounds.svg)

**Seven times, the cache won.** In round A1–6, it took 52.76 ms to read and serialize a local inventory of 100 Python distributions. Grouping fields in one pass took 58.36 ms. You can [inspect that round and the other 89](data/inventory-ms.csv).

The grouped implementation won the other **83 of 90** comparisons. Median time saved versus the cache ranged from **14.21% to 20.81%** across six processes. All three variants, including stock CPython, produced the same 1,118,485 bytes of JSON. The timed task includes discovery, sorting, warm file reads, parsing and serialization on one Windows host. It excludes installation, startup and network access. These are not Python-wide speedups.

## Follow the evidence

| Question | Manuscript and citation | Measurements | Implementation |
|---|---|---|---|
| Can moving two rows reverse an optimization? | [01 · draft](https://balanov.github.io/ghost-research/ghost-01.pdf) · [BibTeX](papers/ghost-01.bib) | [124 paired rounds](data/swap-us.csv) | [Swap fixture](studies/GHOST-01-recheck/clean/ghost-transfer/swap.py) |
| Why scan the same headers more than once? | [02 · note](https://balanov.github.io/ghost-research/ghost-02.pdf) · [BibTeX](papers/ghost-02.bib) | [900 pairs](data/metadata-us.csv) · [618 → 68 calls](data/header-calls.csv) | [In-memory prototype](studies/GHOST-02/reproduction/extension/candidates.py) |
| Does it still help when files are read? | [03 · note](https://balanov.github.io/ghost-research/ghost-03.pdf) · [BibTeX](papers/ghost-03.bib) | [90 rounds](data/inventory-ms.csv) · [Test record](data/tests.csv) | [Cache patch](studies/GHOST-03/cpython/GHOST-02.diff) · [One-pass patch](studies/GHOST-03/cpython/GHOST-03.diff) |
| What failed to transfer? | [Workload design](studies/GHOST-03/WORKLOADS.md) | [48 abstentions](data/decisions.csv) | [Coverage audit](studies/GHOST-03/fixture_probe.py) |

A and B are the primary cycle and its repeat on the same machine. Each includes three processes with 15 randomized rounds apiece. Time saved is 100 × (1 − median(grouped / cached)) for pairs from one process, not a ratio of two unrelated medians.

**What did not work:** the one-pass algorithm was designed separately. In the automated search, none of 8,256 held-out membership probes hit. No deployment was recommended for any of those 48 expressions. Of 92 selected upstream tests per variant, 88 passed and four were skipped; only three exercised the JSON property directly.

## Recount in a clean checkout

With Python 3.10 or newer, using only the standard library, from the repository root:

~~~sh
python -I -B data/check_numbers.py
~~~

This verifies checksums and recomputes the paired estimates from the six CSVs, without network access. With CPython 3.15.3 the candidate-generator tests also run directly:

~~~sh
python -I -B studies/GHOST-03/test_invent.py
~~~

## Full reproduction and offline site

This repository exposes all 57 Python source files, experiment protocols, locked inputs, chart data, two CPython diffs, citations, web templates and figure. **For raw timing journals, binary files, full audits and rebuilding, use the [478-file snapshot](https://balanov.github.io/ghost-research/GHOST-Research.zip)** or the same file in the [docs directory](docs/GHOST-Research.zip). The snapshot contains the three original study archives, recorded outputs, PDFs, fonts and offline index.html. Verify its SHA-256 before extraction:

~~~text
ef4f8a6ee2be28bbbccb4d13de7de952d2df75240da96187ea5fd24e15ea89c7  GHOST-Research.zip
~~~

Open index.html from the snapshot for a self-contained experience. The [checksums](https://balanov.github.io/ghost-research/SHA256SUMS.txt) identify the original files. These digests cover the files served by GitHub Pages. The snapshot preserves the original offline page; its navigation differs from the hosted edition, but all 19 embedded files are byte-identical. From the extracted GHOST-Research folder:

~~~sh
python -I -B reproduce.py
python -I -B tests/test_numbers.py
python -I -B build.py
python -I -B chart.py
~~~

These commands audit recorded observations and rebuild the site; they do **not** run new timings. See the individual study READMEs in the snapshot for fresh measurements and runtime requirements. Use a new output directory. Never publish the downloaded package or metadata cache.

## Credit and status

Independent project by [@Balanov](https://github.com/Balanov). One draft and two technical notes, not peer reviewed. Project credit is not a scientific byline. AI assisted with experimental design, implementation, analysis and writing. No affiliation with CPython, the University of Washington or [SyFI TraceLab](https://tracelab.cs.washington.edu/) is implied. [Third-party notices](THIRD_PARTY_NOTICES.txt) cover upstream excerpts and fonts. Retain the applicable notices with the code.

## По-русски

[Открыть интерактивный GHOST](https://balanov.github.io/ghost-research/) · [Скачать полный комплект](https://balanov.github.io/ghost-research/GHOST-Research.zip)

На одном компьютере сравнили три способа собрать JSON-каталог из метаданных 100 выпусков Python-пакетов. Группировка за один проход опередила кеш в 83 из 90 парных раундов. В оставшихся семи быстрее оказался кеш. На сайте можно выбрать любой замер и проверить обе цифры. Установка пакетов в эксперимент не входила.

Для пересчёта достаточно кода и шести CSV из репозитория. Полные журналы, все три архива и автономная версия сайта находятся в отдельном ZIP по ссылке выше. Автор проекта — [@Balanov](https://github.com/Balanov). Рукопись и заметки не рецензировались.
