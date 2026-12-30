# Заготовки для продвижения

Черновики ниже — не для публикации без твоего просмотра. Там, где площадка запрещает
ИИ-текст (Hacker News, r/Python, Python Discourse, Habr), готового текста нет: только факты,
по которым ты пишешь сам.

## 1. Hacker News — пишешь сам

Правила: нельзя постить сгенерированный или отредактированный ИИ-текст; Show HN — только то,
что можно сразу попробовать; нельзя просить друзей голосовать или комментировать; заголовок
без капса и восклицательных знаков. Нужно быть на сайте весь день.

Факты, которые стоит включить:
- GHOST читает исходники локально, не запускает и не импортирует их. Нужен Python 3.12, без pip.
- Две узкие проверки: объект из литералов, который можно создать один раз; чистый вызов в цикле,
  который можно вынести перед циклом.
- 18 языков: Python и ещё 17.
- Каждый пример и его патч в тестах собирается настоящим инструментом (javac, dotnet build,
  go build, cargo check с крейтом regex, kotlinc, scalac, groovyc, gcc, g++, php -l, dart analyze,
  luac -p, ruby -c, perl -c, парсер PowerShell, node --check, tsc --strict).
- На реальных проектах есть находки: cobra, CLI11, bat, ktlint, Newtonsoft.Json, PhpSpreadsheet,
  dio, mojo. В sbt, Play, Grails, Apache Groovy, zlib, ripgrep, jekyll и sinatra находок нет.
- Замеров скорости для новых языков нет. Измерена только история с Python: патч underscore()
  в Inflection 0.5.1 сэкономил 12,92% времени на полной задаче EC2 JSON в одной серии и 12,93%
  в повторе; 455 тестов библиотеки прошли.
- Не покрыты Swift, R, Objective-C (не было портативного компилятора для проверки патчей),
  Zig и Solidity (нет безопасного кандидата для двух проверок).
- ИИ помогал с кодом, экспериментами и текстами — это сказано на сайте.

Чего не писать: обещаний ускорения для языков без замеров; «автоматическая оптимизация»;
«ИИ находит узкие места»; что патчи приняты в чужие проекты.

## 2. dev.to — черновик статьи (ИИ-текст разрешён с раскрытием)

Правила dev.to: ИИ-статьи разрешены при раскрытии (#ABotWroteThis или в тексте), факты должны
быть проверены, нельзя продвигать бизнес и курсы, комментарии пишет человек.

Заголовок: A local scanner, seventeen more languages, and what it found in real projects

Текст:

GHOST is a small local tool I have been building. It reads source code, never runs or imports
it, and points at two narrow shapes of repeated work.

1. A stateless object built from literal arguments inside a function — a compiled regular
   expression, a formatter, a time zone — that could be built once.
2. A pure call on a name that nothing in the file changes, found inside a loop, that could be
   computed before the loop.

It started as a Python tool with a measured case study on the Inflection library. This week it
learned seventeen more languages: JavaScript, TypeScript, Go, Java, C#, C, C++, Rust, Kotlin,
PHP, Dart, Lua, Scala, Groovy, Ruby, Perl and PowerShell.

What I checked before saying anything

Every example in the test suite, and every patch the scanner writes for it, is built by a real
tool: javac, dotnet build, go build, cargo check with the regex crate, kotlinc, scalac, groovyc,
gcc, g++, php -l, dart analyze, luac -p, ruby -c, perl -c, the PowerShell parser, node --check
and tsc --strict. A patch that only looks right does not pass.

Then I ran it on real projects. Some of the things it found:

- spf13/cobra: strings.ToLower(typedName) inside the loop over commands.
- CLIUtils/CLI11: leader.size() inside a loop over lines.
- sharkdp/bat: Regex::new(...).unwrap() on every call.
- pinterest/ktlint: five Regex(...) calls in test helpers.
- JamesNK/Newtonsoft.Json: eight places that build a Regex per call.
- PHPOffice/PhpSpreadsheet: new DateTimeZone('UTC') in four methods.
- cfug/dio: a RegExp built on every call.
- mojolicious/mojo: 170 qr// expressions inside subroutines.

Where it found nothing I left it at that: sbt, Play, Grails, Apache Groovy, zlib, ripgrep,
jekyll, sinatra.

What it does not do

There are no timings for these languages. A patch that compiles is a hypothesis for your
workload, so every finding carries the status needs_workload. Only the Python case is measured:
on the Inflection underscore() patch the full EC2 JSON task took 12.92% less time in one run and
12.93% in a repeat.

Swift, R and Objective-C are not covered, because I had no portable compiler to check the
patches. Zig and Solidity are not covered, because neither check has a safe candidate there.

Try it

https://balanov.github.io/ghost-research/ — the page has one example per language. The scanner
needs Python 3.12 and nothing else:

    python -I -B ghost.py scan ../my-project ../ghost-report

It writes sites.json and *.unverified.diff; nothing in your project is changed.

Раскрытие в конце статьи (обязательно): This article was written with the help of an AI
assistant. The tool, its tests and the measurements were produced with AI assistance too, as the
site says.

## 3. Telegram — короткий пост

Обновил GHOST: теперь он читает не только Python, а 18 языков — JavaScript, TypeScript, Go,
Java, C#, C, C++, Rust, Kotlin, PHP, Dart, Lua, Scala, Groovy, Ruby, Perl, PowerShell.

Ищет две вещи: объект, который можно создать один раз (скомпилированный шаблон, форматтер,
часовой пояс), и чистый вызов в цикле, который можно вынести перед циклом. Каждый патч в
тестах собирается настоящим компилятором.

На реальных проектах нашлись находки в cobra, CLI11, bat, ktlint, Newtonsoft.Json,
PhpSpreadsheet, dio и mojo. Замеров скорости для новых языков нет — измерена только история с
Python: патч underscore() в Inflection сэкономил 12,9% времени на полной задаче.

Сайт: https://balanov.github.io/ghost-research/

## 4. X / LinkedIn — короткий пост (английский)

GHOST now reads 18 languages. It looks for two narrow things: an object that could be built
once, and a pure call inside a loop that could move before it. Every patch in its tests is
built by a real compiler (javac, go build, cargo check, kotlinc, ...). Real findings in cobra,
CLI11, bat, ktlint, Newtonsoft.Json, PhpSpreadsheet, dio. No timings for the new languages —
only the Python case is measured. https://balanov.github.io/ghost-research/

## 5. Рассылки — описание для формы (2–3 предложения)

GHOST is a local scanner that reads source code without running it and suggests two narrow
kinds of change: build a stateless object once instead of on every call, and move a pure call
out of a loop. It now covers Python plus seventeen other languages; every patch in its tests is
built by a real compiler, and there are no timings for the new languages (only the Python
Inflection case is measured). https://balanov.github.io/ghost-research/

## 6. Reddit и Habr — пишешь сам

Reddit: у каждого сообщества свои правила (флейр, текстовый пост, запрет ИИ-контента, дни
проектов). Перед постом сверь правила. Факты — те же, что для Hacker News, плюс пример на
языке сообщества.

Habr: правила запрещают рекламу и самопиар (кроме блогов компаний и однократного хаба
«Я пиарюсь») и тексты, сгенерированные нейросетями или отредактированные с их помощью.
Уместна статья-разбор опыта: что искали, что нашли, почему патч безопасен, что нужно
проверить. Пишешь сам.

## 7. Отправлено 24 декабря 2026 — точные тексты

Всё ниже ушло под именем Антона с адресом balanov_anton@bk.ru (в формах Google — из его
Google-аккаунта). Тексты писал ИИ-ассистент; в каждом есть строка об ИИ-участии. Переносы
строк в файле — только оформление, слова те же.

### PyCoder's Weekly — подтверждено («Thanks!»)

- URL: https://github.com/Balanov/ghost-research
- Author: Anton Balanov
- Title: GHOST: a local scanner that finds repeated work in Python and 17 other languages and writes proposed patches
- Description (439 символов): GHOST reads a project folder and proposes patches that move loop-invariant work (a regex, a pure call) out of loops, without running or editing your code. On Inflection 0.5.1 its patch for underscore() made a 7,665-name JSON task 12.9% faster in two runs (455 tests passed); a single call showed no gain. It also reads 17 more languages; there, patches compile but have no timings. AI assisted with implementation, experiments and writing.
- Your Name: Anton Balanov; Your Email Address: balanov_anton@bk.ru; Twitter: пусто.

### Groovy Weekly — ответ записан

- Title: GHOST now reads Groovy: a local scanner that finds repeated work in loops and writes proposed patches
- Date: 2026-12-24; Link: https://github.com/Balanov/ghost-research; Kind: Release; Project: Groovy
- Who are you: Anton Balanov (balanov_anton@bk.ru)
- Comment: GHOST is a local scanner: point it at a project folder and it proposes patches for work that is repeated inside functions and loops — for example a Pattern.compile(..) call or a pure method call that does not depend on the loop variable. It only reads the files; each suggestion is saved as a patch. For Groovy the rules look for Pattern.compile(..), pure method calls and Math.* calls in loops. Every patch in the test suite (55 fixtures) is compiled with groovyc 4.0.34. Honest field result: on Grails 6.2.0 and Apache Groovy 4.0.34 (3,389 files) the rules reported no candidates, so expect it to be quiet on most Groovy code. There are no timings for Groovy; every finding is a hypothesis for your own workload. GHOST also reads Python and 16 more languages. The Python side has paired timing experiments (Inflection 0.5.1); for the other languages the patches are only checked with the real toolchain. Try it (Python 3.12+, offline): git clone https://github.com/Balanov/ghost-research && python -I -B ghost.py scan ../my-project ../ghost-report --lang groovy. AI assisted with implementation, experiments and writing.

### Kotlin Weekly — подтверждено («Thank you for your link submission!»)

- Поле формы: https://github.com/Balanov/ghost-research — GHOST reads Kotlin: a local scanner that finds repeated work in functions and loops (for example Regex(...) rebuilt on every call) and writes proposed patches. Scan of ktlint 1.3.1 (1,077 Kotlin files): 5 findings; the patches compile with kotlinc 2.5.0. No timings — every finding is a hypothesis for your workload. AI-assisted project.

### PowerShell Weekly — комментарий отправлен, ждёт модерации владельца

- Name: Anton Balanov; Email: balanov_anton@bk.ru; Website: https://github.com/Balanov
- Comment: Suggestion for a future issue: GHOST, a local scanner that reads source code and proposes patches for work repeated inside functions and loops (for example [regex]::new(...) or a pure method call that does not depend on the loop variable). It only reads files; each suggestion is saved as a patch. It reads PowerShell and 17 other languages. On PowerShell/PowerShell 7.4.6 it reported two findings, and the patched files parse with the PowerShell parser without new errors. There are no timings: every finding is a hypothesis for your own workload. Python is the only language with measurements. https://github.com/Balanov/ghost-research — AI-assisted project.
