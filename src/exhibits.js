"use strict";
const $ = (id) => document.getElementById(id);
const db = JSON.parse($("facts").textContent),
  files = JSON.parse($("blobs").textContent);
const view = {
  english: false,
  round: 0,
  pane: 1,
  layout: 0,
  trial: 0,
  run: 0,
  dialog: null,
};
const t = (ru, en) => (view.english ? en : ru);
const num = (n, p = 2) =>
  Number(n).toLocaleString(t("ru-RU", "en-US"), {
    maximumFractionDigits: p,
    minimumFractionDigits: p,
  });
const meanMiddle = (seq) => {
  let a = seq.slice().sort((x, y) => x - y);
  if (!a.length) throw Error("No observations");
  return (a[(a.length - 1) >> 1] + a[a.length >> 1]) / 2;
};
const medianRatio = (rows, a, b) => meanMiddle(rows.map((v) => v[a] / v[b]));
const saving = (rows, a, b) => 100 * (1 - medianRatio(rows, a, b));
const sectionTitles = () => [
  null,
  t("01 · Две строки", "01 · Two rows"),
  t("02 · Цена повторов", "02 · Repeated work"),
  t("03 · Весь каталог", "03 · Full inventory"),
  t("Где эксперимент подвёл", "Where the test failed"),
];
const icon = (name) =>
  '<i data-icon="' +
  name +
  '"><svg aria-hidden="true" viewBox="0 0 24 24"><use href="#' +
  name +
  '"/></svg></i>';
const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const letter = (x) => (x.batch === 1 ? "A" : "B") + x.worker;
const ms = (n) => num(n) + t(" мс", " ms");
const switcher = (kind, labels, current) =>
  '<div class="switch">' +
  labels
    .map(
      (s, i) =>
        '<button data-switch="' +
        kind +
        '" data-index="' +
        i +
        '" aria-pressed="' +
        (i === current) +
        '">' +
        s +
        "</button>",
    )
    .join("") +
  "</div>";
const download = (f, label, ic = "down") =>
  '<button class="button" data-file="' +
  f +
  '">' +
  icon(ic) +
  esc(label) +
  "</button>";
const openCheck = (id) =>
  '<button class="primary ref" data-check="' +
  id +
  '">' +
  t("Проверить цифры", "Check the numbers") +
  icon("open") +
  "</button>";
function table(headers, rows) {
  return (
    '<div class="tray" tabindex="0"><table><thead><tr>' +
    headers.map((s) => "<th>" + esc(s) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (v) =>
          "<tr>" + v.map((s) => "<td>" + esc(s) + "</td>").join("") + "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function chart(labels, values, unit, colors = []) {
  const max = Math.max(...values);
  return (
    '<div class="bars">' +
    labels
      .map(
        (label, i) =>
          '<div class="bar"><span>' +
          esc(label) +
          '</span><div class="track"><i class="' +
          (colors[i] || "") +
          '" style="width:' +
          (100 * values[i]) / max +
          '%"></i></div><strong>' +
          num(values[i]) +
          " " +
          unit +
          "</strong></div>",
      )
      .join("") +
    "</div>"
  );
}
function inventory() {
  return Array.from({ length: 6 }, (_, i) => {
    let rows = db.rounds.filter(
      (r) => r.batch === 1 + Math.floor(i / 3) && r.worker === 1 + (i % 3),
    );
    return {
      id: letter(rows[0]),
      rows,
      wins: rows.filter((x) => x.grouped < x.cached).length,
      cache: saving(rows, "grouped", "cached"),
      stock: saving(rows, "grouped", "stock"),
      medians: ["stock", "cached", "grouped"].map((k) =>
        meanMiddle(rows.map((v) => v[k])),
      ),
    };
  });
}
function swap(layout, series) {
  const rows = db.swaps.filter(
    (x) => x.layout === layout && x.batch === series,
  );
  return {
    rows,
    ratio:
      layout === "near"
        ? medianRatio(rows, "eager", "scan")
        : medianRatio(rows, "scan", "eager"),
    times: ["scan", "eager", "defer"].map((k) =>
      meanMiddle(rows.map((r) => r[k])),
    ),
  };
}
function metadata(worker) {
  const items = db.fields.map((item) => {
    const rows = db.measure.filter(
      (x) => x.worker === worker && x.release === item.release,
    );
    return {
      name: item.release,
      calls: item.stock,
      kept: item.cached,
      ratio: medianRatio(rows, "cached", "stock"),
      stock: meanMiddle(rows.map((x) => x.stock)),
      cached: meanMiddle(rows.map((x) => x.cached)),
    };
  });
  return {
    items,
    delta: 100 * (1 - meanMiddle(items.map((x) => x.ratio))),
    passed: items.filter((x) => x.ratio <= 0.8).length,
  };
}
function totals() {
  return db.fields.reduce((r, x) => [r[0] + x.stock, r[1] + x.cached], [0, 0]);
}
function verdicts() {
  return {
    n: db.decisions.length,
    hits: db.decisions.reduce((s, x) => s + Number(x.hits), 0),
    queries: db.decisions.reduce(
      (s, x) => s + Number(x.hits) + Number(x.misses),
      0,
    ),
    rejected: db.decisions.filter((x) => x.decision === "abstain_support")
      .length,
  };
}
function round(i, focus = false) {
  const old = $("ghosts").querySelector("[aria-pressed=true]");
  if (old) {
    old.setAttribute("aria-pressed", "false");
    old.tabIndex = -1;
  }
  view.round = i;
  const btn = $("ghosts").querySelector('[data-round="' + i + '"]');
  btn.setAttribute("aria-pressed", "true");
  btn.tabIndex = 0;
  if (focus) btn.focus({ preventScroll: true });
  const r = db.rounds[i],
    loss = r.cached < r.grouped,
    diff = Math.abs(r.cached - r.grouped);
  $("round").textContent =
    letter(r) + " · " + t("раунд ", "round ") + r.round + " / 15";
  $("timings").innerHTML =
    "<span>" +
    t("Кеш ", "Cache ") +
    ms(r.cached) +
    "</span><span>" +
    t("Проход ", "Pass ") +
    ms(r.grouped) +
    '</span><b class="' +
    (loss ? "loss" : "") +
    '">' +
    (loss ? t("Кеш выиграл ", "Cache won by ") : t("Выигрыш ", "Saved ")) +
    ms(diff) +
    "</b>";
}
function renderGrid() {
  const gr = inventory();
  $("score").textContent = gr.reduce((s, g) => s + g.wins, 0);
  $("ghosts").innerHTML = gr
    .map(
      (g, j) =>
        '<div class="ghostrow"><small>' +
        g.id +
        "</small>" +
        g.rows
          .map((r, i) => {
            const l = r.cached < r.grouped;
            return (
              '<button tabindex="-1" data-round="' +
              (15 * j + i) +
              '" class="dot ' +
              (l ? "lost" : "") +
              '" aria-label="' +
              g.id +
              " / " +
              r.round +
              ": " +
              t("кеш ", "cache ") +
              ms(r.cached) +
              ", " +
              t("проход ", "pass ") +
              ms(r.grouped) +
              '"><svg aria-hidden="true" viewBox="0 0 30 34"><use href="#' +
              (l ? "boo2" : "boo") +
              '"/></svg></button>'
            );
          })
          .join("") +
        "</div>",
    )
    .join("");
  round(view.round);
}
$("ghosts").addEventListener("pointerover", (e) => {
  const b = e.target.closest("[data-round]");
  if (b && e.pointerType === "mouse") round(+b.dataset.round);
});
$("ghosts").addEventListener("click", (e) => {
  const b = e.target.closest("[data-round]");
  if (b) round(+b.dataset.round, true);
});
$("ghosts").addEventListener("keydown", (e) => {
  const delta = { ArrowDown: 15, ArrowUp: -15, ArrowRight: 1, ArrowLeft: -1 }[
    e.key
  ];
  if (delta) {
    e.preventDefault();
    round((view.round + delta + 90) % 90, true);
  }
});
$("showloss").onclick = () => {
  const lost = db.rounds
    .map((r, i) => (r.grouped > r.cached ? i : -1))
    .filter((i) => i >= 0);
  round(lost.find((x) => x > view.round) ?? lost[0]);
};
function study() {
  const id = view.pane;
  document
    .querySelectorAll("[data-id]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(+b.dataset.id === id)),
    );
  let headline, explain, limit, chartBody;
  if (id === 1) {
    const v = swap(view.layout ? "far" : "near", 1);
    headline = t("Что изменят две строки?", "Can two rows change the answer?");
    explain = t(
      "В таблице 1 024 строки. Ищем ключ 0000 тридцать два раза, а затем 0001 ещё 96 раз. Поменяем местами строки 2 и 1 024. Запросы и ответы не изменятся.",
      "Start with 1,024 rows. Look up 0000 thirty-two times, then 0001 another 96 times. Swap rows 2 and 1,024. Same queries, same answers.",
    );
    limit = t(
      "Это специально построенный пример. Когда мы добавили кеш для двух разных ключей, он обошёл оба варианта. Так появился следующий опыт.",
      "This is a constructed example. Caching just the two distinct keys beat both methods in a follow-up. That gave us our next question.",
    );
    chartBody =
      switcher(
        "layout",
        [
          t("Ключ в начале", "Key near start"),
          t("Ключ в конце", "Key near end"),
        ],
        view.layout,
      ) +
      '<div class="divider takeaway">' +
      t("Индекс ", "Index ") +
      num(v.ratio) +
      "× " +
      (view.layout ? t("быстрее", "faster") : t("медленнее", "slower")) +
      "</div>" +
      chart(
        [
          t("Перебор", "Scan"),
          t("Индекс", "Index"),
          t("Отложенный", "Deferred"),
        ],
        v.times,
        t("мкс", "µs"),
        ["grey", "", "grey"],
      ) +
      '<p class="small">' +
      t(
        "Время на 128 запросов, медианы 31 раунда. Коэффициент вычислен внутри пар. CPython 3.13.12.",
        "Time for 128 queries, medians over 31 rounds. Factors are calculated within pairs. CPython 3.13.12.",
      ) +
      "</p>";
  }
  if (id === 2) {
    const g = metadata(view.trial + 1),
      v = totals();
    headline = t(
      "Зачем 82 вызова для четырёх полей?",
      "Why 82 calls for four fields?",
    );
    explain = t(
      "У Sphinx несколько заголовков повторяются. Стандартная библиотека заново собирает их значения при каждом упоминании. В нашем варианте ответ хранится ровно до конца одного преобразования.",
      "In Sphinx metadata several headers repeat. Python gathers the entire group each time a name appears. Our alternative keeps the result only for this conversion.",
    );
    limit = t(
      "У Sphinx число вызовов get_all упало с 82 до 4, а на всех 20 выпусках — с 618 до 68. Это файлы в памяти, без чтения с диска.",
      "For Sphinx, calls to get_all fell from 82 to 4; across all 20 releases, from 618 to 68. The input is already in memory, so disk reads are excluded.",
    );
    chartBody =
      '<div class="row"><b>' +
      t("Процесс", "Process") +
      "</b>" +
      switcher("trial", ["1", "2", "3"], view.trial) +
      '</div><div class="divider takeaway">−' +
      num(g.delta) +
      "% " +
      t("времени", "time") +
      '</div><div class="miniature">' +
      g.items
        .map(
          (x) =>
            '<span title="' +
            esc(x.name) +
            " · " +
            num(100 * (1 - x.ratio)) +
            '%" class="' +
            (x.ratio > 0.8 ? "miss" : "") +
            '" style="height:' +
            Math.max(3, (1 - x.ratio) * 100) +
            '%"></span>',
        )
        .join("") +
      '</div><p class="small">' +
      t(
        "Высота — доля сэкономленного времени. Сплошные столбцы — выигрыш ≥20%: ",
        "Height shows time saved. Solid bars indicate ≥20% saved: ",
      ) +
      g.passed +
      '/20. CPython 3.15.3.</p><p class="tinycode">get_all() · ' +
      v.join(" → ") +
      "</p>";
  }
  if (id === 3) {
    const a = inventory()[view.run];
    headline = t(
      "А если прочитать весь каталог?",
      "What if we read the full inventory?",
    );
    explain = t(
      "Берём 100 настоящих файлов METADATA. Находим пакеты, сортируем, читаем файлы и собираем единый JSON. Один проход группирует поля сразу, не возвращаясь за каждым именем.",
      "Start with 100 real METADATA files. Discover and sort the packages, read their files and serialize one JSON inventory. The new version groups fields without rescanning for each name.",
    );
    limit = t(
      "Шесть процессов на одном ПК, с прогретым файловым кешем. Патч разработан отдельно, не найден автоматическим сканером.",
      "Six processes on one machine with warm files. This patch was developed separately, not found by the automated scanner.",
    );
    chartBody =
      switcher(
        "run",
        inventory().map((x) => x.id),
        view.run,
      ) +
      '<div class="divider takeaway">−' +
      num(a.cache) +
      "% " +
      t("к кешу", "vs. cache") +
      "</div>" +
      chart(
        ["CPython", t("Кеш", "Cache"), t("Один проход", "One pass")],
        a.medians,
        t("мс", "ms"),
        ["grey", "grey", ""],
      ) +
      '<p class="small">' +
      t(
        "A — основной цикл, B — повтор. Столбцы — медианы времени. Процент — медиана изменений в 15 парах.",
        "A is the primary cycle, B the repeat. Bars are median times. The percentage uses 15 within-round comparisons.",
      ) +
      "</p>";
  }
  if (id === 4) {
    const v = verdicts();
    headline = t("Почему мы отклонили 48 идей", "Why we set aside 48 ideas");
    explain = t(
      "Сканер предложил ускорить проверку принадлежности. На вид всё работало: 41 вариант прошёл первые проверки скорости. Но ни одно из 172 отложенных имён не встретилось ни в одном наборе.",
      "The scanner suggested faster membership checks. The first speed gates looked good for 41 candidates. But none of the 172 held-out names were in any of the sets.",
    );
    limit = t(
      "Измерялся только промах, а не поведение программы. Поэтому ни один из этих патчей мы не рекомендуем.",
      "We measured only misses, not application behavior. We do not recommend any of those patches.",
    );
    chartBody =
      '<div class="takeaway">' +
      v.hits +
      " / " +
      num(v.queries, 0) +
      " " +
      t("попаданий", "hits") +
      "</div>" +
      chart(
        [t("Условно", "Conditional"), t("Отклонено", "Rejected")],
        [
          db.decisions.filter((x) => x.timing === "conditional").length,
          db.decisions.filter((x) => x.timing === "reject").length,
        ],
        "",
        ["grey", "burn"],
      )
        .replaceAll(".00 ", " ")
        .replaceAll(",00 ", " ") +
      '<p class="small">' +
      t(
        "Итоговая проверка репрезентативности остановила все 48 вариантов.",
        "The final coverage check stopped all 48 candidates.",
      ) +
      "</p>";
  }
  $("story").innerHTML =
    '<div class="storygrid"><article><h3>' +
    headline +
    "</h3><p>" +
    explain +
    '</p><p class="small">' +
    limit +
    "</p>" +
    openCheck(id) +
    '</article><div class="figure">' +
    chartBody +
    "</div></div>";
}
function pub() {
  const title = [
    "Two rows reverse a Python lookup optimization",
    "Revisiting repeated metadata lookups in CPython 3.15.3",
    "One pass or a cache? A paired inventory of 100 Python distributions",
  ];
  const desc = [
    t(
      "Как порядок данных меняет выбор алгоритма",
      "How data order changes the preferred algorithm",
    ),
    t(
      "Проверка кеша на новой версии Python",
      "Testing the cache on a newer runtime",
    ),
    t(
      "Что осталось от ускорения после добавления чтения файлов",
      "How much of the gain survives file reads",
    ),
  ];
  $("pubs").innerHTML = [3, 2, 1]
    .map(
      (n) =>
        '<article class="pub"><span class="paper">0' +
        n +
        '</span><div><h3 lang="en">' +
        title[n - 1] +
        '</h3><p class="small">' +
        desc[n - 1] +
        '</p><div class="meta">' +
        (n === 1
          ? t("Рукопись · 4 стр.", "Draft · 4 pp.")
          : t("Заметка · 1 стр.", "Note · 1 p.")) +
        ' · 20.12.2026</div></div><div class="pubactions"><button class="button" data-read="' +
        n +
        '">' +
        t("Читать", "Read") +
        "</button>" +
        download("ghost-0" + n + ".pdf", "PDF") +
        '<button data-cite="' +
        n +
        '" class="button">' +
        icon("quotes") +
        "BibTeX</button></div></article>",
    )
    .join("");
  $("downloads").innerHTML = [3, 2, 1]
    .map((n) => {
      const f = "GHOST-0" + n + ".zip";
      return (
        '<div class="download"><div><b>GHOST-0' +
        n +
        " · " +
        [
          t("Первые проверки", "Pilot & follow-up"),
          t("Репликация и патчи", "Replication & patches"),
          t("Полный каталог", "Full inventory"),
        ][n - 1] +
        '</b><p class="small">' +
        [
          "CPython 3.13 · check.py",
          "CPython 3.15.3 · verify.py",
          "CPython 3.15.3 · ghost03.py verify",
        ][n - 1] +
        " · " +
        num(files[f].size / 1024, 0) +
        " KiB</p></div>" +
        download(f, t("Код + данные", "Code + data"), "code") +
        "</div>"
      );
    })
    .join("");
  $("hashes").innerHTML = Object.keys(files)
    .filter(
      (f) => f.endsWith(".zip") || f.endsWith(".pdf") || f.endsWith(".csv"),
    )
    .map((f) => "<div><b>" + f + "</b><br>" + files[f].sha + "</div>")
    .join("");
}
