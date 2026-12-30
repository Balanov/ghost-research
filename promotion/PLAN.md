# Продвижение GHOST: план, правила площадок, заготовки

Составлено 24 декабря 2026. Правила площадок ниже прочитаны по первоисточникам в этот день;
перед каждой публикацией перепроверяйте: правила меняются.

## 1. Что можно обещать, а чего нельзя

Можно:
- GHOST читает исходники локально, не запускает и не меняет их; отчёт — `sites.json` и патчи `*.unverified.diff`.
- Каждая находка имеет статус `needs_workload`: это гипотеза, а не измерение.
- Для Python есть измерения на Inflection 0.5.1: 12,92% и 12,93% экономии на полной задаче EC2 JSON, 455 тестов библиотеки пройдены.
- Для остальных языков каждый патч проверен настоящим компилятором или анализатором (список — на сайте и в README), замеров скорости нет.

Нельзя:
- обещать ускорение для языков без замеров;
- писать «автоматическая оптимизация», «ИИ находит узкие места», «ускоряет ваш проект»;
- выдавать чужое: патчи не приняты в Inflection, CPython и другие проекты.

## 2. Площадки: правила и что делать

### Hacker News
Первоисточники: https://news.ycombinator.com/newsguidelines.html и https://news.ycombinator.com/showhn.html
- «Please don't put generated text in HN posts. Write your text yourself»; в комментариях «Don't post generated text or AI-edited text».
- Show HN — только то, что можно сразу попробовать; лендинги, блоги и рассылки — обычной ссылкой.
- Проект должен быть нетривиальным; «The project must be something you've worked on personally and which you're around to discuss».
- Нельзя просить друзей голосовать или комментировать. Заголовок без капса и восклицательных знаков.
Что делать: заголовок и первый комментарий пишет Антон сам, по фактам из раздела 1. Быть на сайте весь день.

### Reddit r/Python
Страница правил отдаётся только через JavaScript, прочитать её не удалось. Пересказы правил (декабрь 2026) сходятся на том, что проектные посты должны быть текстовыми с флейром showcase, ИИ-контент в showcase запрещён, а самореклама живёт в ежемесячном showcase-треде.
Что делать: Антон пишет сам и перед постом сверяет https://www.reddit.com/r/Python/wiki/rules/.

### Python Discourse (discuss.python.org)
Первоисточник: https://discuss.python.org/guidelines
- «Do not use AI or LLM tools to generate posts or code. Only post work that is significantly your own».
- «Spam or blatant self-promotion will be removed».
Что делать: анонс не публиковать. Уместен только вопрос по существу, написанный самим Антоном.

### Habr
Первоисточник: https://habr.com/ru/docs/help/rules/ (редакция 8 июля 2026)
- Правило 1: несанкционированная реклама и самопиар запрещены; рекламные публикации допустимы только в блогах компаний или однократно в хабе «Я пиарюсь».
- Правило 4: нельзя размещать тексты, частично или полностью сгенерированные нейросетями или написанные и отредактированные с их помощью.
Что делать: статью пишет Антон сам. Это должен быть разбор опыта, а не анонс продукта.

### dev.to
Первоисточник: https://dev.to/guidelines-for-ai-assisted-articles-on-dev
- ИИ-статьи разрешены при раскрытии (#ABotWroteThis или в тексте) и проверке фактов.
- Нельзя продвигать бизнес, программы и курсы, нельзя писать ради личного бренда; комментарии ИИ генерировать нельзя.
Что делать: техническая статья с явным раскрытием ИИ; комментарии Антон пишет сам.

### Lobsters
Первоисточник: https://lobste.rs/about
- Вход по приглашениям; самореклама — меньше четверти постов и комментариев за год; новым участникам (70 дней) нельзя постить саморекламу.
Что делать: только при наличии аккаунта с историей.

### Product Hunt
Первоисточник: https://help.producthunt.com/en/articles/17734646-8-launch-faq-and-myths
- Бесплатно, подаёте сами, охотник не нужен, запуск в 00:01 по Тихоокеанскому времени, нельзя просить об апвоутах.
Что делать: отдельный день, не совмещать с Hacker News.

### Рассылки
PyCoder's Weekly (https://pycoders.com/submissions) принимает ссылки на проекты. Также: Python Weekly, Golang Weekly, JavaScript Weekly, Rust Weekly, PHP Weekly, Ruby Weekly, Kotlin Weekly, Dart Weekly, C++ Weekly. У каждой своя форма.

### Сообщества языков
r/rust, r/golang, r/java, r/csharp, r/javascript, r/typescript, r/php, r/kotlin, r/cpp, r/C_Programming, r/ruby, r/lua, r/dart, r/scala, r/groovy; Rust Users Forum, Go Forum, Kotlin Discussions, форум Dart.
Правила у каждого свои: флейр, текстовый формат, запрет ИИ-контента, дни проектов. Проверять перед каждым постом.

### GitHub
Темы репозитория (topics), README с примером на каждом языке, Discussions. Awesome-списки — PR со ссылкой, только если проект подходит под их критерии.

## 3. План по фазам

### Фаза 0. Готовность (до первой публикации)
1. Опубликовать коммит: многоязычный сканер, слайдер, тесты, README.
2. Проверить публичный сайт: слайдер, все языки, страница открывается быстро.
3. Снять 20-секундное видео: слайдер на главной, затем скан и отчёт.
4. Держать под рукой факт-лист (раздел 4).

### Фаза 1. Запуск (день 1)
- Show HN. Заголовок и первый комментарий пишет Антон сам, по фактам из раздела 4. Быть на сайте весь день и отвечать на каждое сообщение.
- Личный пост в X, LinkedIn и Telegram с видео и ссылкой.
- Никаких просьб об апвоутах, комментариях и репостах.

### Фаза 2. Языковые сообщества (недели 1–2)
По одному языку в два-три дня, с примером на этом языке и находками из реальных проектов:

| Сообщество | Что показать |
|---|---|
| r/golang | cobra: `strings.ToLower` перед циклом |
| r/cpp | CLI11: `leader.size()` перед циклом |
| r/rust | bat: `Regex::new` → `OnceLock` |
| r/kotlin | ktlint: `Regex(...)` → `private val` |
| r/csharp | Newtonsoft.Json: 8 находок |
| r/java | commons-validator: `String.matches` → статический `Pattern` |
| r/php | PhpSpreadsheet: `new DateTimeZone` → статическая переменная |
| r/dart | dio: `RegExp` → `static final` |
| r/lua | lapis: `tostring` перед циклом |
| r/scala, r/groovy | честно: на sbt, Play, Grails и Apache Groovy находок нет |

Перед каждым постом — сверка правил сообщества. Тексты пишет Антон.

Рассылки: PyCoder's Weekly, Python Weekly, Golang Weekly, Rust Weekly, JavaScript Weekly, PHP Weekly, Kotlin Weekly, Dart Weekly. У каждой своя форма.

### Фаза 3. Контент, который убеждает (недели 2–6)
- Серия «что GHOST нашёл в реальном проекте»: diff, почему патч безопасен, что проверить.
- Статья на dev.to с раскрытием ИИ.
- Доклад на митапе.
- Сбор обратной связи: issues, ложные срабатывания, список «что не поддерживается и почему».

### Фаза 4. Доказательства и удержание
- Замеры для 2–3 языков на реальных функциях: гипотеза превращается в измерение, и только тогда на странице могут появиться цифры.
- Ответы на issues в течение суток, релизы раз в две недели.

## 4. Факт-лист для постов

### Языки и проверка

| Language | --lang | Checked with | Fixtures (positive + negative) | Test file |
|---|---|---|---|---|
| Python | python | Inflection 0.5.1: 455 library tests, 760 timing pairs | measured study | studies/GHOST-04 |
| JavaScript | javascript | node 26.15.1 | 37 (16 + 21) | tests/test_lang_javascript.py |
| TypeScript | javascript | tsc 7.1.2 --strict | 9 (6 + 3) | tests/test_lang_javascript.py |
| Go | go | go 1.27.5 | 15 (8 + 7) | tests/test_lang_go.py |
| Java | java | javac 21.0.13.1 | 17 (8 + 9) | tests/test_lang_java.py |
| C# | csharp | .NET SDK 8.0.428 | 14 (7 + 7) | tests/test_lang_csharp.py |
| C | c | gcc 16.2.0 -std=c11 | 42 (27 + 15) | tests/test_lang_c.py |
| C++ | cpp | g++ 16.2.0 -std=c++20 | 47 (21 + 26) | tests/test_lang_cpp.py |
| Rust | rust | cargo check · rustc 1.100.1 | 38 (18 + 20) | tests/test_lang_rust.py |
| Kotlin | kotlin | kotlinc 2.5.0 | 40 (16 + 24) | tests/test_lang_kotlin.py |
| PHP | php | php 8.5.14 (php -l) | 37 (13 + 24) | tests/test_lang_php.py |
| Dart | dart | dart analyze 3.14.5 | 38 (17 + 21) | tests/test_lang_dart.py |
| Lua | lua | luac 5.4.8 (luac -p) | 36 (17 + 19) | tests/test_lang_lua.py |
| Scala | scala | scalac 3.10.1 | 46 (19 + 27) | tests/test_lang_scala.py |
| Groovy | groovy | groovyc 4.0.34 | 55 (26 + 29) | tests/test_lang_groovy.py |
| Ruby | ruby | ruby 4.0.10 (ruby -c) | 42 (12 + 30) | tests/test_lang_ruby.py |
| Perl | perl | perl 5.44 (perl -c) | 34 (11 + 23) | tests/test_lang_perl.py |
| PowerShell | powershell | PowerShell 5.1 (parser) | 51 (25 + 26) | tests/test_lang_powershell.py |

### Что GHOST нашёл в реальных проектах

- Go: spf13/cobra v1.8.1, `command.go:836` `SuggestionsFor` — `strings.ToLower(typedName)` вынесено перед циклом; патч собран `go build` и прошёл `go vet`.
- C++: CLIUtils/CLI11 2.5.0, `StringTools_inl.hpp:88` `fix_newlines` — `leader.size()` вынесено перед циклом; патч собран `g++`.
- Rust: sharkdp/bat v0.24.0 — `Regex::new` → `OnceLock` (`acknowledgements.rs:150`), `comma_separator.len()` перед циклом (`main.rs:157` и `:164`); все три патча собирает `cargo check`. В ripgrep 14.1.1 находок нет: все вызовы `Regex::new` принимают переменную.
- Kotlin: pinterest/ktlint 1.3.1 — пять вызовов `Regex(...)` в тестах → `private val`; патч собран `kotlinc`.
- C#: JamesNK/Newtonsoft.Json 13.0.3 — 8 находок, например `ConvertUtils.cs:1541`.
- Java: apache/commons-validator `ISSNValidator.java:116` — `String.matches` → статический `Pattern`; commons-text `StringLookupFactory.java:329`.
- PHP: PHPOffice/PhpSpreadsheet 1.29.0 — четыре вызова `new DateTimeZone('UTC')` → статическая переменная; исправленные файлы проходят `php -l`.
- Dart: cfug/dio 5.7.0 `form_data.dart:134` — `RegExp` → `static final`; патч проходит `dart analyze`. В dart-lang/markdown 7.2.1 и jonataslaw/getx 4.6.1 — по 6 находок.
- Lua: leafo/lapis v1.16.0 — два инварианта; исправленные файлы проходят `luac -p`, один прогон совпал по выводу.
- JavaScript: в lodash одна находка во вендорном тесте, в axios — ни одной.
- C: zlib 1.3.1 и исходники Lua 5.4.8 — ни одной находки.
- Scala: sbt 1.10.7 (1487 файлов) и Play 3.0.6 (765) — ни одной находки.
- Groovy: Grails 6.2.0 (765) и Apache Groovy 4.0.34 (2624) — ни одной находки.
- Ruby: стандартная библиотека Ruby 4.0.10 — два инварианта (`openssl/x509.rb:254`, `prism/lex_compat.rb:523`); исправленные файлы проходят `ruby -c`, сокращённые примеры дают тот же вывод. В jekyll 4.4.1 и sinatra 4.1.1 находок нет.
- Perl: mojolicious/mojo v9.40 — 170 находок (все `qr//` в подпрограммах), libwww-perl 6.72 — 2; все исправленные файлы при повторном сканировании чисты, пять файлов компилируются `perl -c` и до, и после правки.
- PowerShell: PowerShell/PowerShell 7.4.6 — две находки (`tools/packaging/packaging.psm1:1150`, `test/perf/benchmarks/assets/compiler.test.ps1:2538`); исправленные файлы разбираются тем же парсером без новых ошибок, сокращённый пример даёт тот же вывод. В PSReadLine 2.3.6 находок нет.

## 5. Чек-лист перед каждой публикацией
- Текст написан тем, кто публикует (если площадка запрещает ИИ-текст).
- Нет обещаний ускорения для языков без замеров.
- Нет просьб об апвоутах, комментариях, репостах.
- Ссылка ведёт на страницу, где всё работает.
- Готовность отвечать на вопросы и критику.

## 6. Журнал продвижения (24 декабря 2026)

Сделано:
- Метаданные репозитория: описание и 20 тем сохранены, проверены после перезагрузки страницы.
- PyCoder's Weekly, Groovy Weekly, Kotlin Weekly — ссылки отправлены, подтверждения получены.
- PowerShell Weekly — комментарий с предложением отправлен, ждёт модерации владельца.

Закрыто без отправки:
- analysis-tools.dev: не подходит по критериям (возраст не меньше 6 месяцев, не меньше 20 звёзд,
  больше одного участника). Репозиторий создан 21.12.2026, звёзд 0, участник один. PR не
  открывался. По возрасту можно подавать не раньше 21.06.2027, и только если к тому времени
  будут звёзды и второй участник.
- Cooperpress (JavaScript, Node, Go, Ruby Weekly и другие): форма на сайте не работает — ссылка
  Airtable отозвана владельцем.
- Python Weekly: открытой формы на сайте не найдено.
- This Week in Rust: правила прямо отказывают текстам, написанным LLM, и PR для инструментов.
- This Week in Dart: не обновляется с мая 2023 года.
- .NET Foundation newsletter: репозиторий переехал (404).
- Perl Weekly, Scala Times, PHP Weekly, Python Bytes, console.dev: принимают только письма.
  Почтовый ящик в рабочей среде не подключён, письма от имени Антона не отправлялись.

Лицензия:
- 27.12.2026 Антон добавил в репозиторий AGPL-3.0 (коммит 471ebae), README это отмечает. Пункт
  «нет лицензии» снят. Для analysis-tools.dev лицензию теперь можно указать, но по возрасту,
  звёздам и участникам проект по-прежнему не проходит (см. выше).

Состояние на 30.12.2026:
- В репозитории (main): продукт целиком, плюс коммиты 030587f и 471ebae.
- Эти два файла (PLAN.md и DRAFTS.md) лежат в репозитории в папке promotion/; рабочая копия
  .ghost-web/publish04 синхронизирована с main.
- Вне репозитория: facts.py (вспомогательный скрипт), отчёты полевых прогонов
  (.ghost-web/reports), скрипты и копии проектов (.ghost-web/sweep), компиляторы (.toolchains).
