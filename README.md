# GHOST · local source scans that suggest doing less work

GHOST is a local tool that reads source code and suggests changes to functions and loops. For example, if a loop normalizes the same string on every iteration, GHOST can suggest moving that operation before the loop.

Point it at a project folder. The report shows which lines to review and why. GHOST saves proposed changes as patch files. The scanner reads source files without running or changing them.

It reads Python and seventeen other languages. For Python, the Inflection study has timings. For every other language, each patch is checked with a real compiler or analyzer, and there are no timings.

[Interactive example](https://balanov.github.io/ghost-research/?lang=en) · [Run a scan](#try-it) · [Languages](#languages) · [Русский](#по-русски) · [Measurements](studies/GHOST-04/) · [Earlier studies](#research-archive)

## Try it

Use Python 3.12 or later. Scanning runs offline with the standard library. From a fresh checkout:

~~~sh
git clone https://github.com/Balanov/ghost-research.git
cd ghost-research
python -I -B ghost.py scan ../my-project ../ghost-report
~~~

Replace `../my-project` with the folder you want to scan. Choose a report path outside that folder. GHOST creates the report directory, so it must not already exist. Every supported language is scanned by default; `--lang` keeps one.

~~~sh
python -I -B ghost.py langs
python -I -B ghost.py scan ../my-project ../ghost-report --lang go
~~~

| File | What to look for |
|---|---|
| `sites.json` | All findings with the file, line, function, reason, language and alternatives. |
| `*.unverified.diff` | One proposed patch for each of the first 12 findings per language. Set `--limit 100` for up to 100 previews. |
| `errors.json` | Files the scanner could not parse. |
| `summary.json` | Counts of files, findings, alternatives and patches, per language. |

## Languages

| Language | `--lang` | What the scanner looks for | How every patch is checked |
|---|---|---|---|
| Python | default or `python` | fixed regular expressions, selected nested `map` calls, operations that might be moved out of a loop | Inflection 0.5.1: 455 library tests and two timing runs |
| JavaScript | `javascript` | `new RegExp` and `new Intl.*` with literal arguments, pure calls in loops | `node --check` |
| TypeScript | `javascript` or `typescript` | the same rules on `.ts` files | `tsc --strict` |
| Go | `go` | `regexp.MustCompile` in functions, pure `strings`, `utf8` and `strconv` calls in loops | `go build` |
| Java | `java` | `Pattern.compile`, `String.matches`, `replaceAll` and `split`, pure calls in loops | `javac` |
| C# | `csharp` | `new Regex` and the static `Regex` methods, pure calls in loops | `dotnet build` |
| C | `c` | by-value numeric calls in loops such as `abs`, `fabs` and `toupper`; functions that take pointers are never suggested, because aliasing cannot be checked without running the code | `gcc -std=c11` |
| C++ | `cpp` | `std::regex` declarations, `size()`, `length()` and `std::` numeric calls in loops | `g++ -std=c++20` |
| Rust | `rust` | `Regex::new(..).unwrap()` and `.expect(..)`, pure methods in loops | `cargo check` with the `regex` crate |
| Kotlin | `kotlin` | `Regex(..)`, pure methods in loops | `kotlinc` |
| PHP | `php` | `new DateTimeZone`, pure functions in loops; no regex rules, because PHP caches compiled patterns | `php -l` |
| Dart | `dart` | `RegExp(..)`, pure methods in loops | `dart analyze` |
| Lua | `lua` | pure `string.*` and `math.*` calls in loops; Lua patterns cannot be precompiled | `luac -p` |
| Scala | `scala` | `new Regex(..)`, pure methods in loops | `scalac` |
| Groovy | `groovy` | `Pattern.compile(..)`, pure methods and `Math.*` calls in loops | `groovyc` |
| Ruby | `ruby` | `Regexp.new(..)` and `Regexp.compile(..)`, pure String methods in loops | `ruby -c` |
| Perl | `perl` | `qr/../` without interpolation, pure functions in loops | `perl -c` |
| PowerShell | `powershell` | `[regex]::new` and the static `[regex]` methods, pure methods in loops | the PowerShell parser |

Not covered: Swift, R and Objective-C, because no portable compiler was available to check the patches; Zig and Solidity, because neither check has a safe candidate there; Perl and PowerShell.

The scanner recognizes a few patterns and does not measure how often a line runs. A scan with no findings only tells you that these rules found no candidates. Every finding has the status `needs_workload`: it is a hypothesis for your workload, not a measured gain. Review reports before sharing them: patches include parts of your source code.

## Example: converting field names with Inflection

A code generator needs Python variable names. The [Inflection 0.5.1](https://pypi.org/project/inflection/0.5.1/) function `underscore()` turns `InstanceId` into `instance_id`. To try the same scan, download and check the pinned 15 KB source archive from PyPI with:

~~~sh
python -I -B ghost.py demo ../inflection-report
~~~

One line from the report:

~~~text
inflection/__init__.py:397  underscore()  regex  needs_workload
~~~

Line 397 is where the function starts. The scanner spotted two calls to `re.sub` with fixed patterns. The [proposed patch](studies/GHOST-04/evidence/scan/site-00004-pattern_all.unverified.diff) stores both patterns when the module loads and calls their methods directly for each field name. The status `needs_workload` means the change still needs testing on representative inputs.

![The Inflection patch reuses two regex patterns. The full EC2 JSON task took 12.92% less time in run A and 12.93% less in run B.](assets/inflection.svg)

### How we tested the suggestion

The [scanner](studies/GHOST-02/ghostlab/) read all four Python files without a list of function names. It reported [four functions and 18 possible changes](studies/GHOST-04/evidence/scan/sites.json). We tested the [first patch for each function](studies/GHOST-04/evidence/scan/) on a separate clean copy, exactly as generated. The original and every patched copy passed [all 455 upstream tests](studies/GHOST-04/evidence/tests.json) in both runs.

We designed a [separate benchmark](studies/GHOST-04/protocol.json) using API descriptions from [Botocore 1.35.54](https://pypi.org/project/botocore/1.35.54/). The full task reads JSON from memory, converts all field names in order, including repeats, and writes the resulting list to JSON in memory. The EC2 output matched byte for byte (132,030 bytes). These measurements cover local processing of the data, with no AWS requests or SDK execution.

| Workload for the same underscore patch | Time saved in [run A](studies/GHOST-04/evidence/pairs.csv) | [Run B](studies/GHOST-04/repeat/pairs.csv) | Interpretation |
|---|---:|---:|---|
| Full EC2 JSON task, 7,665 names | 12.92% | 12.93% | 4.39 and 4.73 ms saved per batch |
| Full S3 JSON task, 1,346 names | 12.58% | 12.63% | Similar savings on a different input |
| Convert 7,665 EC2 names already in memory | 32.65% | 31.34% | Excludes JSON parsing and encoding |
| Import and one call | 1.23% | 0.94% | No clear gain: faster in only 11 of 20 pairs in each run |

A [separate profile](studies/GHOST-04/calls.json) showed what changed after warm-up. Pattern lookups fell from 15,330 to zero. Both versions still called `Pattern.sub` 15,330 times. Python caches patterns, so neither version compiled a new pattern during the measured batch.

The EC2 patch was faster in 47 of 60 pairs in run A and 53 of 60 in run B. Savings use the median of the within-pair time ratios. We used CPython 3.15.3 on one Windows 11 x64 machine. The results apply to these workloads. The patches remain experimental.

### Recheck the numbers

Run `python -I -B ghost.py verify` to audit the two saved runs offline. To collect new measurements for Inflection, follow the [reproduction instructions](studies/GHOST-04/README.md). This requires CPython 3.15.3 and Git. The benchmark downloads pinned sources and runs the library and its tests locally.

## Reviewing a patch in your own project

Start with a function your application calls often. Review its diff, apply it to a disposable copy and compare the behavior of both versions. Measure the task your users care about.

**Check observable effects.** In a [test case](tests/test_entry.py), a custom `strip()` method writes a signal to a file each time it runs. Moving the call outside a loop preserved the return value and final file contents but reduced two writes to one. Reject that change if the signals matter. Check exceptions, ordering, locks and mutations too.

**Count calls at the right level.** A decorator around `underscore()` recorded both calls before and after the Inflection patch. In the file example, a decorator on `strip()` caught the lost call. The scanner cannot infer which effects your application relies on.

**Use your usual runtime.** GHOST suggests source edits. If you use a JIT, Numba or XLA, measure with the same settings you use in production. Our Inflection timings compare two library versions on CPython, not different compilers. For the other languages, a patch that compiles has not been measured at all.

## Repository map

~~~text
ghost.py                  start here: scan / demo / verify / repeat / langs
ghostscan/                language packs for everything except Python
  c_like.py, end_like.py  engines for brace languages and for languages closed by end
  langs/                  one module per language
studies/GHOST-02/ghostlab/ scanner engine for Python, unchanged for this test
studies/GHOST-04/          protocol, benchmark runner and offline audit
  evidence/                run A: scan, patches, tests, inputs and timings
  repeat/                  run B: same design on the same host
src/                       bilingual page templates, styles and interactions
src/languages.py           the language table behind the home page switcher
build.py                   audit and build docs/index.html offline
docs/                      published site and pinned 01–03 snapshot
data/                      original chart exports and checker for 01–03
tests/                     CLI, evidence, language packs and release tests
~~~

From a clean checkout (Python 3.12+):

~~~sh
python -I -B reproduce.py
python -I -B build.py
python -I -B -m unittest discover -s tests
python -I -B studies/GHOST-04/test_field.py
~~~

The language tests skip the compiler checks when the toolchain is not installed.

## Research archive

| Study | What it taught us | Evidence |
|---|---|---|
| 01 · [Two rows](https://balanov.github.io/ghost-research/ghost-01.pdf) | Swapping two rows reversed whether an index helped. | [124 pairs](data/swap-us.csv) |
| 02 · [Repeated headers](https://balanov.github.io/ghost-research/ghost-02.pdf) | Caching cut 618 calls to 68 on 20 metadata documents. | [900 pairs](data/metadata-us.csv) · [Calls](data/header-calls.csv) |
| 03 · [An inventory](https://balanov.github.io/ghost-research/ghost-03.pdf) | A separately designed algorithm beat the cache in 83/90 rounds. The automated search recommended none of its 48 candidates. | [Rounds](data/inventory-ms.csv) · [Abstentions](data/decisions.csv) |

[Interactive archive](https://balanov.github.io/ghost-research/#library) · [Original 478-file snapshot, studies 01–03](https://balanov.github.io/ghost-research/GHOST-Research.zip) · [Checksums](docs/SHA256SUMS.txt) · [BibTeX, 01–03](CITATIONS.bib)

GHOST · project by [@Balanov](https://github.com/Balanov). Manuscripts are unreviewed working documents. AI assisted with implementation, experiments, analysis and writing. Project credit is not a research byline. License: AGPL-3.0. [Third-party notices](THIRD_PARTY_NOTICES.txt) · [Inflection MIT](studies/GHOST-04/evidence/Inflection-LICENSE.txt). No affiliation with upstream projects.

## По-русски

GHOST анализирует исходники и подсказывает, где можно сократить число вычислений. Например, если программа на каждом шаге цикла обрабатывает одну и ту же строку, GHOST может предложить вынести эту операцию за пределы цикла.

Сканер читает Python и ещё семнадцать языков. Для Python есть измерения на библиотеке Inflection. Для остальных языков каждый патч проверен настоящим компилятором или анализатором, а замеров скорости нет.

[Пример с Inflection](https://balanov.github.io/ghost-research/#flow) · [Запуск на своём проекте](https://balanov.github.io/ghost-research/#start) · [Проверка правки](https://balanov.github.io/ghost-research/#review)

Для сканирования нужен Python 3.12 или новее. Запустите команду из папки с `ghost.py`. Замените `../my-project` на путь к проекту, а для отчёта выберите новую папку за его пределами. По умолчанию сканируются все поддерживаемые языки; флаг `--lang` оставляет один.

~~~sh
python -I -B ghost.py scan ../my-project ../ghost-report
python -I -B ghost.py langs
~~~

Сканер работает локально и читает файлы без запуска и изменений. В `sites.json` вы увидите имена файлов, номера строк и объяснения. Для первых 12 находок по каждому языку GHOST сохранит предлагаемые правки в файлах `*.unverified.diff`. Статус `needs_workload` означает, что правку нужно проверить на вашей задаче.

В библиотеке Inflection сканер предложил подготовить два регулярных выражения при импорте модуля и использовать их при обработке каждого имени поля. Мы проверили правку отдельно на описании API EC2. Обработка JSON с 7 665 именами полей заняла на 12,92% меньше времени. При повторном запуске на том же компьютере экономия составила 12,93%. При импорте и одном вызове явного выигрыша не было.

Проверяйте патч на копии проекта. Кроме результата и скорости сравните важные побочные эффекты. В [тестовом примере](tests/test_entry.py) содержимое файла совпало, но после правки программа записала один сигнал вместо двух. В таком случае стоит оставить исходный код.

Команда `demo` скачивает исходники Inflection и повторяет поиск. Команда `verify` пересчитывает сохранённые результаты без интернета. Для новых измерений по [методике Inflection](studies/GHOST-04/) используйте `repeat`.

GHOST · автор проекта [@Balanov](https://github.com/Balanov). ИИ помогал с программированием, экспериментами, анализом и текстами.
