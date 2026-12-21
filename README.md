# GHOST · Do less work on each Python call

**One function, 7,665 calls. What could you do once instead of on every call?** GHOST is a static scanner for Python. It looks for work that may repeat at runtime, not copies of source code. It returns file names, line numbers and proposed patches. It does not measure call frequency, run your project or edit it.

In Inflection, two lines ask for the same two regex patterns for every field name. The GHOST patch gets the patterns at import and calls their methods directly. A [separate counting pass](studies/GHOST-04/calls.json) on warm inputs found **15,330 → 0 pattern lookups** and **15,330 → 15,330 calls to the substitution method**. No new pattern compilations in either version during this pass. [See the diff](studies/GHOST-04/evidence/scan/site-00004-pattern_all.unverified.diff).

[Walk through the real case](https://balanov.github.io/ghost-research/?lang=en) · [Русский](#по-русски) · [Run on your project](#try-it) · [Inspect the measurements](studies/GHOST-04/) · [Earlier studies](#research-archive)

![GHOST scanned Inflection and flagged four functions. A separate test of the unchanged underscore patch saved 12.92% on one EC2 schema conversion.](assets/inflection.svg)

## What did it find in real code?

A tool generating Python bindings might turn `InstanceId` into `instance_id` thousands of times. We gave GHOST [Inflection 0.5.1](https://pypi.org/project/inflection/0.5.1/), **without a function list**. What happened next:

| Step | Who did it | Artifact |
|---|---|---|
| Read the 4 Python files and flag 4 functions | Unmodified GHOST scanner | [sites.json](studies/GHOST-04/evidence/scan/sites.json) |
| List 18 alternatives, write the first preview for each function | Scanner | [4 unverified diffs](studies/GHOST-04/evidence/scan/) |
| Pick real input data and specify a 5% threshold | Experiment design, not the scanner | [Protocol](studies/GHOST-04/protocol.json) |
| Apply each original diff separately and check upstream behavior | Dedicated harness | [455 tests per version](studies/GHOST-04/evidence/tests.json) |
| Time stock vs. patched code on identical inputs | Three fresh workers per cycle | [Raw A](studies/GHOST-04/evidence/pairs.csv) · [Raw B](studies/GHOST-04/repeat/pairs.csv) |
| Decide what is worth reviewing | Developer | [Decision and limitations](studies/GHOST-04/README.md) |

The [actual patch](studies/GHOST-04/evidence/scan/site-00004-pattern_all.unverified.diff) uses two compiled regex objects in `underscore()`. Python already caches patterns. This patch bypasses repeated calls to the module-level substitution helper, not a full compilation per field.

**Results depend on what you time.** We built a workload from real [Botocore service models](https://pypi.org/project/botocore/1.35.54/). It reads uncompressed JSON from memory, converts all member names, and serializes the resulting list. The script does not call AWS.

| Same patch, different workload | Run A · time saved | Run B | Takeaway |
|---|---:|---:|---|
| Only convert 7,665 EC2 names | 32.65% | 31.34% | Hot function, inputs ready |
| **Full EC2 JSON conversion** | **12.92%** | **12.93%** | 4.39 / 4.73 ms saved per batch |
| Full S3 JSON conversion, 1,346 names | 12.58% | 12.63% | Same direction on different data |
| Import + one call | 1.23% | 0.94% | No clear gain; just 11 wins in 20 pairs each time |

All 132,030 output bytes matched for EC2. The patch won 47 of 60 paired EC2 rounds in A, 53 of 60 in B. Savings use the median within-pair time ratio. Windows 11 x64, CPython 3.15.3, one host, two runs. Not an end-to-end application benchmark, an AWS SDK speedup or an accepted upstream change.

## Try it

Use Python 3.12+ from the root of a [checkout](https://github.com/Balanov/ghost-research). No pip, account or GPU is required. Each report directory must be new and outside the input folder.

~~~sh
git clone https://github.com/Balanov/ghost-research.git
cd ghost-research
python -I -B ghost.py scan ../my-project ../ghost-report
~~~

Replace `../my-project` with your project directory. Open `sites.json` for file names, lines, reasons and alternatives. Inspect the `*.unverified.diff` previews; read `errors.json` for skipped parses. By default, the first 12 findings get a preview. Use `--limit 100` for up to 100. All detected sites remain in `sites.json`. The detector looks for literal regex calls, selected nested map transforms and possible loop invariants. It is not a profiler. A zero count is not a clean bill of health.

**No project handy?** Reproduce the discovery on the pinned Inflection source (15 KB from PyPI), or audit both sets of existing measurements offline:

~~~sh
python -I -B ghost.py demo ../inflection-report
python -I -B ghost.py verify
~~~

The real report contains four entries like this:

~~~text
inflection/__init__.py:397  underscore()  regex  needs_workload
~~~

**What next?** Inspect the proposed diff before applying it to a disposable copy. Run your own tests, compare output and time the operation your users care about. Keep the original if behavior changes or the gain disappears. `scan` does not perform those steps for arbitrary projects. Diffs contain parts of your code; review them before sharing.

For fresh measurements of the **fixed Inflection experiment only**, see [reproduction instructions](studies/GHOST-04/README.md). It requires CPython 3.15.3 and Git, fetches pinned sources, and executes the reviewed module and its upstream tests locally.

## What the scanner cannot decide

**Is it safe?** A matching return value is not enough. In a [counterexample](tests/test_entry.py), a custom `strip()` writes a signal. GHOST proposed moving it out of a loop. The return value and final file bytes were identical, but **two writes became one**. Reject this patch. Test ordering, exceptions, locks, mutation and observable effects, not just the final value. No static proof of purity is claimed.

**What does a profiler see?** A counting wrapper around Inflection’s public underscore function observed both calls before and after the patch (2 → 2). A decorator on the custom strip method in the counterexample lost an event (2 → 1). The scanner cannot generally infer which calls your program must preserve.

**Is this a compiler?** No. It proposes plain Python edits using the syntax tree. Compilers can eliminate redundant work too. If a JIT or XLA already delivers the intended behavior and speed, this change may be unnecessary. We compared stock with patched Inflection, not with Numba, JAX or XLA.

## Repository map

~~~text
ghost.py                  start here: scan / demo / verify / repeat
studies/GHOST-02/ghostlab/ scanner engine, unchanged for this test
studies/GHOST-04/          protocol, benchmark runner and offline audit
  evidence/                run A: scan, patches, tests, inputs and timings
  repeat/                  run B: same design on the same host
src/                       bilingual page templates, styles and interactions
build.py                   audit and build docs/index.html offline
docs/                      published site and pinned 01–03 snapshot
data/                      original chart exports and checker for 01–03
tests/                     CLI, evidence and release tests
~~~

From a clean checkout (Python 3.12+):

~~~sh
python -I -B reproduce.py
python -I -B build.py
python -I -B -m unittest discover -s tests
python -I -B studies/GHOST-04/test_field.py
~~~

## Research archive

| Study | What it taught us | Evidence |
|---|---|---|
| 01 · [Two rows](https://balanov.github.io/ghost-research/ghost-01.pdf) | Swapping two rows reversed whether an index helped. | [124 pairs](data/swap-us.csv) |
| 02 · [Repeated headers](https://balanov.github.io/ghost-research/ghost-02.pdf) | Caching cut 618 calls to 68 on 20 metadata documents. | [900 pairs](data/metadata-us.csv) · [Calls](data/header-calls.csv) |
| 03 · [An inventory](https://balanov.github.io/ghost-research/ghost-03.pdf) | A separately designed algorithm beat the cache in 83/90 rounds. The automated search recommended none of its 48 candidates. | [Rounds](data/inventory-ms.csv) · [Abstentions](data/decisions.csv) |

[Interactive archive](https://balanov.github.io/ghost-research/#library) · [Original 478-file snapshot, studies 01–03](https://balanov.github.io/ghost-research/GHOST-Research.zip) · [Checksums](docs/SHA256SUMS.txt) · [BibTeX, 01–03](CITATIONS.bib)

GHOST · project by [@Balanov](https://github.com/Balanov). Manuscripts are unreviewed working documents. AI assisted with implementation, experiments, analysis and writing. Project credit is not a research byline. [Third-party notices](THIRD_PARTY_NOTICES.txt) · [Inflection MIT](studies/GHOST-04/evidence/Inflection-LICENSE.txt). No affiliation with upstream projects.

## По-русски

[Сайт и разбор Inflection](https://balanov.github.io/ghost-research/) · [Запуск на своём проекте](https://balanov.github.io/ghost-research/#start) · [Методика и результаты](studies/GHOST-04/)

**GHOST не ищет копипаст. Он подсказывает, что можно сделать один раз вместо того, чтобы повторять при каждом вызове функции.** Команда `python -I -B ghost.py scan ../my-project ../ghost-report` читает файлы без импорта. В новой папке появятся список мест, причины, ошибки разбора и черновики патчей. Проект останется нетронутым. Для поиска достаточно Python 3.12+.

Пример: две строки в одной функции при обработке 7 665 имён обращались за шаблонами 15 330 раз. После правки на прогретых данных — ни разу. Вызовов самой замены по-прежнему 15 330. Это отдельный подсчёт, не результат статического сканирования.

Одинаковый ответ не гарантирует безопасную замену. В отдельном тесте пробный патч оставил одну запись в файл вместо двух. Финальные байты совпали, но сигнал потерян. Эту правку принимать нельзя.

На библиотеке Inflection сканер нашёл четыре функции. Тестовую нагрузку подбирали отдельно. Патч для `underscore()` сэкономил 12,92% и 12,93% времени преобразования JSON-схемы EC2 в двух циклах на одной машине. При импорте и единственном вызове уверенного выигрыша нет. Это не автоматическое ускорение любого проекта.

**GHOST · автор проекта [@Balanov](https://github.com/Balanov).** ИИ помогал с программированием, экспериментами, анализом и текстами.

`demo` скачивает проверенный исходный архив и повторяет поиск, `verify` без сети пересчитывает сохранённые результаты, `repeat` запускает новый эксперимент для Inflection. В архиве 01–03 остаются прежние исследования, а опыт 04 находится в самом репозитории.
