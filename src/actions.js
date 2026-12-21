function readNote(n) {
  const copies = [
    null,
    [
      t("Мы передвинули две строки. Этого хватило.", "Two rows were enough."),
      t(
        "Представьте, что вы ищете в списке две фамилии, раз за разом. Если обе стоят в самом начале, открывать справочник быстрее, чем составлять к нему указатель. А если вторая фамилия в самом конце?",
        "Imagine looking up the same two names in a directory. If they are both at the top, checking the list is cheaper than building an index. What if the second name is at the very end?",
      ),
      t(
        "В нашем примере 1 024 строки и 128 запросов. Мы поменяли местами вторую и последнюю строки. При поиске в начале индекс оказался в 5,86 раза медленнее перебора. Во второй раскладке он оказался в 34,78 раза быстрее. Содержимое ответов не изменилось.",
        "We took 1,024 rows and 128 queries, then swapped the second and last rows. In the first layout the index was 5.86 times slower than a scan. In the other it was 34.78 times faster. Every answer stayed the same.",
      ),
      t(
        "Но самый важный вопрос оказался другим. Зачем повторять поиск по списку, если ключей всего два? Мы добавили ещё один способ — запоминать уже найденное. В дополнительной проверке он выиграл в обеих раскладках.",
        "The interesting part was the comparison we left out. There were only two keys. Why not remember the first answer to each? In a follow-up that method won in both layouts.",
      ),
      t(
        "Первый опыт — специально сконструированный пример, а не измерение скорости готовых приложений. Подробности последующей проверки — в FINDINGS.md в архиве 01.",
        "The first experiment is a constructed example, not an application benchmark. FINDINGS.md in archive 01 covers the follow-up.",
      ),
    ],
    [
      t(
        "Список, который Python читал снова и снова",
        "The list Python kept reading",
      ),
      t(
        "В метаданных пакета может быть несколько строк с одним и тем же заголовком. Например, каждая зависимость получает свою строку Requires-Dist. Чтобы собрать значения одного поля, get_all просматривает заголовки. И затем может сделать это ещё раз для того же имени.",
        "A package can repeat a header. Each dependency, for example, can have its own Requires-Dist line. To gather all values of that field, get_all scans the headers. It can then scan them again for the very same name.",
      ),
      t(
        "Мы сохранили результат до конца одного преобразования, не удаляя из документа повторяющиеся значения. На двадцати файлах вместо 618 вызовов хватило 68, а JSON остался тем же до последнего байта.",
        "We kept the result for the duration of a single conversion without removing any values. Across twenty files the count fell from 618 to 68. The JSON stayed identical down to the last byte.",
      ),
      t(
        "На CPython 3.15.3 время сократилось по медиане на 37,32%, 40,85% и 36,48% в трёх процессах. В первом это около 222 микросекунд на файл по медиане разностей.",
        "On CPython 3.15.3, three processes showed median savings of 37.32%, 40.85% and 36.48%. The first saved about 222 microseconds per file by the median difference.",
      ),
      t(
        "Чтение с диска сюда не входит. На коротком документе без повторов сам кеш может стоить дороже, чем сэкономит.",
        "Disk reads are not included. For a short document with no duplicates the cache itself can cost more than it saves.",
      ),
    ],
    [
      t(
        "Мы проверили даже те семь раундов, где проиграли",
        "We kept the seven rounds we lost",
      ),
      t(
        "Сначала мы запоминали ответы. Но по каждому новому имени всё равно приходилось снова просматривать заголовки. Следующая идея: разложить их по группам сразу, сохранив порядок и все значения.",
        "We started by caching answers. Each new name still triggered another pass through the headers. The next idea: group them up front while keeping order and every value.",
      ),
      t(
        "Для проверки мы собрали локальный каталог из метаданных 100 выпусков PyPI. В каждом раунде три варианта находили пакеты, сортировали их, читали файлы, разбирали текст и создавали общий JSON. Во всех случаях он совпал — 1 118 485 байт.",
        "We built a local inventory from the metadata of 100 PyPI releases. In every round, three implementations discovered and sorted the packages, read and parsed their files and emitted a combined JSON document. All 1,118,485 bytes matched.",
      ),
      t(
        "Один проход обошёл кеш в 83 раундах из 90. По медианам отдельных процессов выигрыш составил от 14,21% до 20,81%. Порядок вариантов мы меняли случайно, а выигрыши считали внутри каждого раунда.",
        "One pass beat the cache in 83 of 90 rounds. Across the six processes, median time saved ranged from 14.21% to 20.81%. We randomized the order and compared the times within each round.",
      ),
      t(
        "Это одна машина с прогретым файловым кешем. Алгоритм разработан отдельно. Автоматический сканер не нашёл ни одного варианта, который мы готовы рекомендовать для внедрения.",
        "These are warm-file tests on one host. The algorithm was developed separately. The automated scanner produced no change we could recommend for deployment.",
      ),
    ],
  ];
  const v = copies[n];
  dialog(
    "GHOST / 0" + n + "   ·   " + t("Коротко", "Reading note"),
    '<article class="reader"><h3>' +
      v[0] +
      "</h3>" +
      v
        .slice(1, -1)
        .map((p) => "<p>" + p + "</p>")
        .join("") +
      '<p class="small">' +
      v.at(-1) +
      '</p></article><div class="actions">' +
      download("ghost-0" + n + ".pdf", "PDF · EN") +
      '<button data-check="' +
      n +
      '">' +
      t("К цифрам", "Check data") +
      '</button><button data-cite="' +
      n +
      '">BibTeX</button>' +
      download(
        "GHOST-0" + n + ".zip",
        t("Код и данные", "Code and data"),
        "code",
      ) +
      "</div>",
  );
}
function bytes(f) {
  const b = atob(files[f].b64),
    v = new Uint8Array(b.length);
  for (let i = 0; i < b.length; i++) v[i] = b.charCodeAt(i);
  return v;
}
function read(f) {
  return new TextDecoder().decode(bytes(f));
}
function objectURL(f) {
  const ext = f.split(".").pop();
  return URL.createObjectURL(
    new Blob([bytes(f)], {
      type:
        {
          pdf: "application/pdf",
          zip: "application/zip",
          bib: "text/plain;charset=utf-8",
          csv: "text/csv;charset=utf-8",
          diff: "text/plain;charset=utf-8",
        }[ext] || "application/octet-stream",
    }),
  );
}
function saveFile(f) {
  if (!(f in files)) return;
  const href = objectURL(f),
    a = document.createElement("a");
  a.download = f;
  a.href = href;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 60000);
}
function dialog(title, content) {
  const m = $("modal");
  $("dialogtitle").textContent = title;
  $("inner").innerHTML =
    content + '<div class="fallback" role="status" id="feedback"></div>';
  if (!m.open) m.showModal();
  m.scrollTop = 0;
  $("close").focus();
}
$("close").onclick = () => $("modal").close();
$("modal").addEventListener("click", (e) => {
  if (
    e.target === $("modal") &&
    e.clientX < $("modal").getBoundingClientRect().left
  )
    $("modal").close();
});
function citation(n) {
  const f = "ghost-0" + n + ".bib";
  dialog(
    "GHOST-0" + n + "  /  BibTeX",
    '<p class="small">' +
      t(
        "Запись для ссылки на неопубликованную работу. @Balanov — автор проекта; научное авторство не присвоено автоматически.",
        "Citation for an unpublished work. @Balanov maintains the project; a research byline has not been inferred.",
      ) +
      '</p><pre id="bib">' +
      esc(read(f)) +
      '</pre><div class="actions"><button class="solid" data-copy="bib">' +
      t("Копировать", "Copy") +
      "</button>" +
      download(f, ".bib") +
      download("CITATIONS.bib", t("Все три", "All three")) +
      "</div>",
  );
}
function inspection(id) {
  let text = "",
    formula = "",
    source = "",
    grid = "",
    links = "";
  const btn = (f, s) => download(f, s);
  const id3 = id === 3;
  if (id3) {
    const stats = inventory();
    text = t(
      "У каждого раунда три времени, измеренные при одинаковой работе. Строки A — первый цикл, B — повтор. Порядок вариантов был случайным.",
      "Each round has three times for the same work. A marks the original cycle, B its repeat. We randomized the order of the methods.",
    );
    formula =
      t(
        "Победа: grouped < cached. Считаем все 90 пар.",
        "Win: grouped < cached. Count all 90 matched pairs.",
      ) +
      "\n" +
      stats.map((x) => x.wins).join(" + ") +
      " = " +
      stats.reduce((a, b) => a + b.wins, 0) +
      " / " +
      db.rounds.length +
      "\n\n" +
      t("Сэкономлено по процессу:", "Time saved per process:") +
      "\n100 × (1 − median(grouped_ms / cached_ms))";
    source =
      "GHOST-03/[recheck/]inventory/run{1,2,3}/timings.csv · case = ALL · ns ÷ 1,000,000";
    links =
      btn("inventory-ms.csv", "90 " + t("раундов", "rounds") + " · CSV") +
      btn("GHOST-02.diff", t("Кеш · diff", "Cache · diff")) +
      btn("GHOST-03.diff", t("Один проход · diff", "One pass · diff")) +
      btn("tests.csv", t("Тесты", "Tests") + " · CSV");
    grid = table(
      [
        t("Серия", "Series"),
        "#",
        "CPython · ms",
        t("Кеш · мс", "Cache · ms"),
        t("Проход · мс", "Pass · ms"),
        t("Экономия", "Saved"),
      ],
      db.rounds.map((x) => [
        letter(x),
        x.round,
        num(x.stock, 4),
        num(x.cached, 4),
        num(x.grouped, 4),
        num(100 * (1 - x.grouped / x.cached)) + "%",
      ]),
    );
  }
  if (id === 1) {
    text = t(
      "31 парный раунд на каждую раскладку. Ниже первичный опыт и его повтор. График на странице использует первичный опыт. Микросекунды на пакет из 128 запросов.",
      "31 paired rounds per layout. Both the original and the rerun are shown here. The chart uses the original. Times are in microseconds per 128 queries.",
    );
    formula =
      "near: median(eager / scan) = " +
      num(swap("near", 1).ratio) +
      "×\nfar:  median(scan / eager) = " +
      num(swap("far", 1).ratio) +
      "×";
    source =
      "GHOST-01-recheck/clean/ghost-transfer/{results,rerun}/swap.csv · total_ns / loops / 1,000";
    links = btn("swap-us.csv", "124 " + t("пары", "pairs") + " · CSV");
    grid = table(
      [
        t("Цикл", "Cycle"),
        t("Ключ", "Layout"),
        "#",
        "Scan · µs",
        "Index · µs",
        "Deferred · µs",
      ],
      db.swaps.map((v) => [
        v.batch,
        v.layout,
        v.round,
        num(v.scan, 3),
        num(v.eager, 3),
        num(v.defer, 3),
      ]),
    );
  }
  if (id === 2) {
    const g = metadata(view.trial + 1);
    text = t(
      "Каждая строка здесь — один выпуск. В файле замеров — все 900 пар: 20 выпусков × 15 раундов × 3 процесса. Число вызовов измеряли отдельно, по одному преобразованию на файл.",
      "Each row here is one release. The timing file has all 900 pairs: 20 releases × 15 rounds × 3 processes. Calls were counted separately, one conversion per file.",
    );
    formula =
      "get_all(): " +
      totals().join(" → ") +
      "\n" +
      t("На выпуск", "Per release") +
      ": r = median(cached / stock)\n100 × (1 − median(r)) = " +
      num(g.delta) +
      "%  ·  " +
      t("процесс ", "process ") +
      (view.trial + 1);
    source =
      "GHOST-02/reproduction/extension/run{1,2,3}/{observations,inputs}.csv · new / pipeline · elapsed_ns / loops / 1,000. " +
      t(
        "Здесь измеряли прототип cached() из reproduction/extension/candidates.py в архиве 02. Патч для CPython сравнивали отдельно в опыте 03.",
        "This measures the cached() prototype in reproduction/extension/candidates.py in archive 02. The CPython patch was compared separately in study 03.",
      );
    links =
      btn("metadata-us.csv", "900 " + t("пар", "pairs") + " · CSV") +
      btn("header-calls.csv", "get_all() · CSV");
    grid = table(
      [
        t("Выпуск", "Release"),
        "get_all()",
        "CPython · µs",
        t("Кеш · мкс", "Cache · µs"),
        t("Экономия", "Saved"),
      ],
      g.items.map((x) => [
        x.name,
        x.calls + " → " + x.kept,
        num(x.stock, 2),
        num(x.cached, 2),
        num((1 - x.ratio) * 100) + "%",
      ]),
    );
  }
  if (id === 4) {
    const v = verdicts();
    text = t(
      "Нужны и попадания, и промахи, и прямая связь с тестовыми входами. Синтетической проверки скорости недостаточно. Все 48 решений — отказ. Код сторонних пакетов не исполнялся.",
      "Require hits, misses and a direct link to test inputs. A fast synthetic test is not enough. All 48 decisions were abstentions. Third-party package code was not executed.",
    );
    formula =
      "hits = " +
      v.hits +
      "\nqueries = 48 × 172 = " +
      v.queries +
      "\nabstain_support = " +
      v.rejected;
    source =
      "GHOST-03/release-decisions.csv · GHOST-03/fixture-evidence/coverage.csv";
    links = btn("decisions.csv", t("Решения · CSV", "Decisions · CSV"));
    grid = table(
      [
        "ID",
        t("Проект", "Project"),
        t("Строка", "Line"),
        t("Попадания", "Hits"),
        t("Промахи", "Misses"),
        t("Решение", "Decision"),
      ],
      db.decisions.map((v) => [
        v.id,
        v.project,
        v.line,
        v.hits,
        v.misses,
        v.decision,
      ]),
    );
  }
  const n = id === 4 ? 3 : id;
  dialog(
    sectionTitles()[id],
    "<p>" +
      text +
      "</p><pre>" +
      esc(formula) +
      '</pre><div class="meta">' +
      esc(source) +
      '</div><div class="actions">' +
      links +
      download(
        "GHOST-0" + n + ".zip",
        t("Весь опыт", "Study archive"),
        "code",
      ) +
      "</div>" +
      grid +
      '<p class="small">' +
      t(
        "Таблица округлена для чтения. CSV содержит значения с исходной точностью.",
        "The table is rounded for readability. The CSV keeps the underlying precision.",
      ) +
      "</p>",
  );
}
async function copy(id) {
  const el = $(id);
  const status = $("modal").open ? $("feedback") : $("receipt");
  try {
    await navigator.clipboard.writeText(el.textContent);
    status.textContent = t("Скопировано.", "Copied.");
  } catch {
    const range = document.createRange();
    range.selectNodeContents(el);
    const select = window.getSelection();
    select.removeAllRanges();
    select.addRange(range);
    status.textContent = t(
      "Текст выделен. Нажмите Ctrl+C или ⌘C.",
      "Text selected. Press Ctrl+C or ⌘C.",
    );
  }
}
// Chart CSVs are generated with plain numeric cells and restricted project IDs.
function csv(f) {
  const [h, ...lines] = read(f).trim().split(/\r?\n/);
  const keys = h.split(",");
  return lines.map((s) => {
    const row = s.split(",");
    if (row.length !== keys.length) throw Error(f);
    return Object.fromEntries(
      keys.map((k, i) => [k, Number.isFinite(+row[i]) ? +row[i] : row[i]]),
    );
  });
}
async function recalc() {
  const out = $("receipt");
  out.textContent = t("Сверяем пары…", "Checking pairs…");
  try {
    let digests = 0;
    const all = [
      "inventory-ms.csv",
      "swap-us.csv",
      "metadata-us.csv",
      "header-calls.csv",
      "decisions.csv",
      "tests.csv",
    ];
    for (const f of all) {
      if (globalThis.crypto?.subtle) {
        const h = await crypto.subtle.digest("SHA-256", bytes(f));
        if (
          Array.from(new Uint8Array(h), (x) =>
            x.toString(16).padStart(2, "0"),
          ).join("") !== files[f].sha
        )
          throw Error(f);
        digests++;
      }
    }
    const pairs = csv(all[0]),
      swapdata = csv(all[1]),
      mc = csv(all[2]),
      hdr = csv(all[3]),
      dec = csv(all[4]),
      tests = csv(all[5]);
    const must = (x) => {
      if (!x) throw Error("data");
    };
    must(
      pairs.length === 90 &&
        new Set(pairs.map((v) => [v.batch, v.worker, v.round].join(":")))
          .size === 90 &&
        pairs.filter((v) => v.grouped < v.cached).length === 83,
    );
    must(
      mc.length === 900 &&
        swapdata.length === 124 &&
        hdr.length === 20 &&
        dec.length === 48 &&
        tests.length === 12,
    );
    for (const g of inventory()) {
      const rr = pairs.filter((x) => letter(x) === g.id);
      must(
        rr.length === 15 &&
          Math.abs(saving(rr, "grouped", "cached") - g.cache) < 1e-8,
      );
    }
    for (const i of [1, 2, 3]) {
      const per = hdr.map((v) => {
        const rr = mc.filter((x) => x.worker === i && x.release === v.release);
        must(rr.length === 15);
        return medianRatio(rr, "cached", "stock");
      });
      must(Math.abs(100 * (1 - meanMiddle(per)) - metadata(i).delta) < 1e-8);
    }
    for (const key of ["near", "far"])
      for (const n of [1, 2]) {
        const rr = swapdata.filter((x) => x.batch === n && x.layout === key);
        must(
          rr.length === 31 &&
            Math.abs(
              (key === "near"
                ? medianRatio(rr, "eager", "scan")
                : medianRatio(rr, "scan", "eager")) - swap(key, n).ratio,
            ) < 1e-8,
        );
      }
    must(
      hdr.reduce((n, v) => n + v.stock, 0) === 618 &&
        hdr.reduce((n, v) => n + v.cached, 0) === 68 &&
        dec.reduce((n, v) => n + v.hits, 0) === 0 &&
        dec.reduce((n, v) => n + v.misses, 0) === 8256 &&
        dec.every((v) => v.decision === "abstain_support"),
    );
    must(
      tests.filter(
        (x) =>
          x.module === "all" &&
          x.passed === 88 &&
          x.skipped === 4 &&
          x.errors === 0 &&
          x.failures === 0,
      ).length === 3,
    );
    out.textContent =
      t(
        "Сошлось: 124 пары, 900 пар и 83 победы из 90. Рекомендаций: 0 из 48. ",
        "Matched: 124 pairs, 900 pairs, 83 wins out of 90. Recommendations: 0 of 48. ",
      ) +
      (digests === 6
        ? t("Проверены 6 хешей SHA-256.", "6 SHA-256 digests checked.")
        : t(
            "Проверены числа; SHA-256 в этом браузере недоступен.",
            "Numbers checked; SHA-256 unavailable in this browser.",
          ));
  } catch {
    out.textContent = t(
      "Проверка не прошла. Не полагайтесь на эти значения; сверьте с архивом.",
      "Verification failed. Do not rely on these values; check the archives.",
    );
  }
}
function update() {
  document.documentElement.lang = t("ru", "en");
  document.title = t(
    "GHOST — исследования скорости Python",
    "GHOST — Python performance studies",
  );
  $("ru").setAttribute("aria-pressed", String(!view.english));
  $("en").setAttribute("aria-pressed", String(view.english));
  $("receipt").textContent = "";
  renderGrid();
  study();
  pub();
  $("theme").setAttribute("aria-label", t("Сменить тему", "Switch theme"));
}
function route(move) {
  const route = location.hash.match(/^#study-(1|2|3|4)$/);
  if (route) {
    view.pane = +route[1];
    study();
    if (move) $("studies").scrollIntoView({ block: "start" });
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const a = b.dataset;
  if (a.file) {
    saveFile(a.file);
    return;
  }
  if (a.check) inspection(+a.check);
  if (a.cite) citation(+a.cite);
  if (a.read) readNote(+a.read);
  if (a.copy) copy(a.copy);
  if (a.id) {
    view.pane = +a.id;
    study();
    try {
      history.pushState(null, "", "#study-" + a.id);
    } catch {
      location.hash = "study-" + a.id;
    }
  }
  if (a.switch) {
    view[a.switch] = +a.index;
    study();
    const focus = $("story").querySelector(
      '[data-switch="' + a.switch + '"][aria-pressed="true"]',
    );
    if (focus) focus.focus({ preventScroll: true });
  }
});
$("en").onclick = () => {
  view.english = true;
  update();
};
$("ru").onclick = () => {
  view.english = false;
  update();
};
$("theme").onclick = () => {
  const night = document.documentElement.classList.toggle("night");
  $("theme").innerHTML = icon(night ? "sun" : "moon");
  $("theme").setAttribute("aria-pressed", String(night));
};
$("recalc").onclick = recalc;
document
  .querySelectorAll("i[data-icon]")
  .forEach((i) => (i.outerHTML = icon(i.dataset.icon)));
window.addEventListener("hashchange", () => route(true));
view.english = location.search.includes("lang=en");
update();
route(true);
