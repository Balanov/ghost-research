"use strict";
const el = (id) => document.getElementById(id);
const read = (id) => JSON.parse(el(id).textContent);
const db = read("field");
const kit = read("kit");
const view = {
  en: new URLSearchParams(location.search).get("lang") === "en",
  scope: "ec2_json",
  step: 0,
  run: "evidence",
  case: "ec2_json",
  pair: 0,
  sample: 0,
  cmd: "scan",
};
const tr = (ru, en) => (view.en ? en : ru);
const fmt = (n, p = 2) =>
  Number(n).toLocaleString(tr("ru-RU", "en-US"), {
    minimumFractionDigits: p,
    maximumFractionDigits: p,
  });
const pct = (n) => fmt(n) + "%";
const ms = (n) => fmt(n) + tr(" мс", " ms");
const safe = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const nl = String.fromCharCode(10);
const icon = (id) =>
  `<svg class="ico" aria-hidden="true"><use href="#${id}"/></svg>`;
const active = (attr, v) =>
  document
    .querySelectorAll("button[data-" + attr + "]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset[attr] === String(v))),
    );
const order = [
  "ec2_json",
  "s3_json",
  "underscore",
  "camelize",
  "humanize",
  "parameterize",
  "cold",
];
const labels = () => ({
  ec2_json: tr("EC2 · весь JSON", "EC2 · full JSON"),
  s3_json: tr("S3 · весь JSON", "S3 · full JSON"),
  underscore: "underscore()",
  camelize: "camelize()",
  humanize: "humanize()",
  parameterize: "parameterize()",
  cold: tr("Импорт + вызов", "Import + call"),
});
const samples = [
  ["InstanceId", "instance_id"],
  ["SubnetIds", "subnet_ids"],
  ["ImageId", "image_id"],
  ["MaxResults", "max_results"],
  ["DryRun", "dry_run"],
];
function sample() {
  const [before, after] = samples[view.sample];
  el("before").textContent = before;
  el("after").textContent = after;
  el("sampleBtn").title = tr(
    "Другое имя из схемы EC2. Примеры не меняют замеры.",
    "Next example from EC2. Examples do not change the timings.",
  );
  el("sampleBtn").setAttribute(
    "aria-label",
    before + " → " + after + ". " + el("sampleBtn").title,
  );
}
function renderHero() {
  active("scope", view.scope);
  sample();
  const key = view.scope,
    m = db.evidence.report[key],
    cold = key === "cold";
  const caption = {
    ec2_json: tr(
      "времени на разбор JSON, обработку имён и сборку списка",
      "time to parse JSON, convert names and write the list",
    ),
    underscore: tr(
      "времени на преобразование готового списка имён",
      "time to convert names already in memory",
    ),
    cold: tr(
      "При импорте и одном вызове патч был быстрее в 11 из 20 сравнений.",
      "For import and one call, the patch was faster in 11 of 20 pairs.",
    ),
  }[key];
  const bar = (b, n) =>
    `<div class="meter ${b ? "b" : ""}"><span>${b ? tr("С патчем", "Patched") : tr("Оригинал", "Original")}</span><div class="track"><i style="width:${(100 * n) / Math.max(m.base_ms, m.patch_ms)}%"></i></div><span>${ms(n)}</span></div>`;
  el("heroResults").innerHTML =
    `<div class="meterhead ${cold ? "neutral" : ""}"><strong>${cold ? tr("Без явного выигрыша", "No clear gain") : "−" + pct(m.saved)}</strong><span>${caption}</span></div>` +
    bar(false, m.base_ms) +
    bar(true, m.patch_ms);
  el("seePairs").textContent =
    tr("Серия A: " + m.pairs + " пар", "Run A: " + m.pairs + " pairs") + " ↘";
}
function renderCounts() {
  const counts = db.trace;
  const rows = [
    ["re._compile", tr("Поиск шаблона в кеше", "Pattern lookups")],
    ["Pattern.sub", tr("Вызовы Pattern.sub", "Substitution calls")],
    ["re._compiler.compile", tr("Новые компиляции", "Pattern compilations")],
  ];
  el("counters").innerHTML =
    "<div><span>" +
    tr("За весь пакет", "Entire batch") +
    "</span><span>" +
    tr("Было", "Before") +
    "</span><span>" +
    tr("Стало", "After") +
    "</span></div>" +
    rows
      .map(
        ([key, label]) =>
          "<div><span>" +
          label +
          "</span><b>" +
          fmt(counts.base[key], 0) +
          "</b><b>" +
          fmt(counts.patch[key], 0) +
          "</b></div>",
      )
      .join("");
}
function renderStory() {
  active("step", view.step);
  const t = tr;
  const phases = [
    [
      t("Отчёт GHOST", "GHOST scan report"),
      t(
        "Четыре функции используют постоянные шаблоны",
        "Four functions use fixed patterns",
      ),
      t(
        "Мы передали сканеру все четыре Python-файла Inflection. GHOST нашёл вызовы re.sub с фиксированными регулярными выражениями. Выберите функцию, чтобы посмотреть предложенную правку.",
        "GHOST scanned all four Python files in the library. In the functions below, re.sub uses the same patterns on each call. Select a function to see its patch.",
      ),
      `<div class="codebox">${db.evidence.scan.map((s) => `<button class="found" data-patch="${s.function}"><b>${s.function}()</b><span>L${s.line}</span><span>${s.variants.length} ${t("вар.", "alts")} ↗</span></button>`).join("")}</div>`,
      t(
        "GHOST нашёл 18 вариантов и сохранил первый для каждой функции.",
        "GHOST listed 18 alternatives and saved the first one for each function.",
      ),
    ],
    [
      t(
        "Предложение GHOST для underscore()",
        "GHOST suggestion for underscore()",
      ),
      t("Подготовить шаблоны один раз", "Prepare both patterns at import"),
      t(
        "Имена полей меняются, а два регулярных выражения остаются прежними. GHOST предложил создать объекты шаблонов при импорте модуля. Тогда функция сможет сразу вызвать метод sub() у каждого из них.",
        "The field names change, but the two regular expressions stay the same. GHOST suggested storing both patterns when the module loads so each call can use their sub() methods directly.",
      ),
      `<div class="codebox"><div class="minus">− word = re.sub(pattern, repl, word)</div><div class="plus">+ rx = re.compile(pattern)  # ${t("при импорте", "at import")}</div><div class="plus">+ word = rx.sub(repl, word)</div></div><p class="note">${t("Здесь показан один шаблон в упрощённом виде. Прямой вызов метода позволяет пропустить поиск шаблона в кеше Python.", "This simplified example shows one pattern. Calling its method directly skips a lookup in Python’s pattern cache.")}</p>`,
      `<button class="textlink" data-patch="underscore">${t("Открыть полный патч", "Full diff")} ↗</button>`,
    ],
    [
      t("Проверка на копиях библиотеки", "Tests on separate copies"),
      t("Все версии прошли 455 тестов", "Every version passed all 455 tests"),
      t(
        "Каждый из четырёх патчей мы применили к отдельной копии Inflection без ручных правок. Затем запустили штатные тесты и сравнили результаты с оригиналом на одних и тех же данных.",
        "We applied each patch as written to a separate copy of Inflection. Then we ran the library’s own tests and compared each variant with the original on identical inputs.",
      ),
      `<div class="codebox"><div>${t("Оригинал", "Original")} · 455 / 455 ✓</div><div>${t("Каждая из 4 копий", "Each of 4 copies")} · 455 / 455 ✓</div><div class="add">EC2 · ${fmt(db.evidence.context.cases.ec2_json.output_bytes, 0)} ${t("байт совпали", "identical bytes")} ✓</div></div><p>${t("Для underscore() мы сравнили весь список имён из описания EC2. Обе версии выдали одинаковый JSON, байт в байт.", "For underscore(), we compared the complete list of EC2 field names. The JSON output matched byte for byte.")}</p>`,
      `<a class="textlink" href="https://github.com/Balanov/ghost-research/blob/main/studies/GHOST-04/evidence/tests.json">tests.json ↗</a>`,
    ],
    [
      t("Вывод по результатам замеров", "What the timings show"),
      t(
        "Патч ускорил обработку списка имён",
        "The patch helped on a large batch",
      ),
      t(
        "Обработка JSON с 7 665 именами полей заняла на 4,39 мс меньше в первой серии и на 4,73 мс меньше во второй. В каждом из трёх процессов время сократилось как минимум на 5%.",
        "Processing one JSON document with 7,665 field names saved 4.39 ms in run A and 4.73 ms in run B. All three processes saved at least 5% in both runs.",
      ),
      `<div class="outcome">${t("Если вы регулярно обрабатываете тысячи имён полей, проверьте этот патч на своих данных.", "If you batch thousands of names, try the patch on your own inputs.")}</div><p>${t("При импорте и одном вызове разница составила около 1%. В обеих сериях патч оказался быстрее лишь в 11 из 20 сравнений. Для разового вызова мы бы оставили исходный код.", "For import plus a single call, the gap was about 1%, with just 11 wins in 20 pairs per run. For that scenario, keep the original.")}</p>`,
      `<button class="textlink" data-skipcase="cold">${t("Посмотреть первый вызов", "Inspect first call")} ↓</button>`,
    ],
  ];
  const [stamp, title, copy, art, foot] = phases[view.step];
  el("scene").innerHTML =
    `<div><div class="stepstamp">${stamp}</div><h3>${title}</h3><p>${copy}</p>${art}</div><div class="actions"><span class="note">${foot}</span>${view.step < 3 ? `<button id="nextStep" class="btn">${t("Дальше", "Next")} ${icon("go")}</button>` : `<button class="btn primary" data-skipcase="ec2_json">${t("Все замеры", "All timings")} ↓</button>`}</div>`;
}
function parse(csv) {
  const [head, ...rest] = csv.trim().split(nl);
  const keys = head.split(",");
  return rest.map((line) => {
    const cells = line.split(",");
    if (cells.length !== keys.length) throw Error("CSV");
    return Object.fromEntries(
      keys.map((k, i) => [
        k,
        ["pair", "worker", "base_ns", "patch_ns"].includes(k)
          ? Number(cells[i])
          : cells[i],
      ]),
    );
  });
}
const all = { evidence: parse(db.evidence.csv), repeat: parse(db.repeat.csv) };
function selected() {
  return all[view.run]
    .filter((x) => x.case === view.case)
    .sort((a, b) => a.worker - b.worker || a.pair - b.pair);
}
function heading(key) {
  return (
    {
      ec2_json: tr(
        "7 665 имён из JSON-схемы EC2",
        "7,665 names from the EC2 schema",
      ),
      s3_json: tr(
        "1 346 имён из JSON-схемы S3",
        "1,346 names from the S3 schema",
      ),
      cold: tr(
        "Импорт и один вызов underscore()",
        "Import and one call to underscore()",
      ),
    }[key] ||
    key + "() · " + tr("7 665 строк в памяти", "7,665 strings in memory")
  );
}
function explanation(key) {
  return {
    ec2_json: tr(
      "Время включает разбор JSON, преобразование имён через underscore() и запись списка в JSON.",
      "Parse JSON → field names → underscore → new JSON.",
    ),
    s3_json: tr(
      "Мы повторили полную обработку JSON с тем же патчем для underscore() на описании API S3.",
      "We ran the full JSON task on the S3 API description with the same underscore() patch.",
    ),
    underscore: tr(
      "Мы подготовили список заранее и замерили только преобразование имён.",
      "Field names already in memory. No JSON parsing or encoding.",
    ),
    camelize: tr(
      "Функция переводит заранее подготовленные имена из snake_case в CamelCase.",
      "Convert EC2 names prepared in snake_case to CamelCase.",
    ),
    humanize: tr(
      "Из имён в snake_case получаем подписи для человека.",
      "Turn precomputed snake_case names into readable labels.",
    ),
    parameterize: tr(
      "Из заранее подготовленных подписей делаем строки для URL.",
      "Convert prepared field labels to URL slugs.",
    ),
    cold: tr(
      "Для каждой версии мы запустили новый процесс Python. Замеряли только импорт и преобразование HTTPServerError в http_server_error.",
      "Fresh interpreter per version. Import + HTTPServerError → http_server_error. Interpreter startup is excluded.",
    ),
  }[key];
}
function updatePair(index, focus = false) {
  const rows = selected();
  view.pair = index;
  const r = rows[index];
  const won = r.patch_ns < r.base_ns;
  document.querySelectorAll(".dot").forEach((btn, i) => {
    const on = i === index;
    btn.setAttribute("aria-pressed", String(on));
    btn.tabIndex = on ? 0 : -1;
    if (on && focus) btn.focus({ preventScroll: true });
  });
  el("pair").innerHTML =
    `<b>${r.worker ? "P" + r.worker + " · " : ""}#${r.pair}</b><span>${tr("До", "Before")} ${ms(r.base_ns / 1e6)}</span><span>${tr("После", "After")} ${ms(r.patch_ns / 1e6)}</span><strong class="${won ? "" : "bad"}">${won ? "−" : "+"}${ms(Math.abs(r.base_ns - r.patch_ns) / 1e6)}</strong>`;
}
function drawResults() {
  active("run", view.run);
  const report = db[view.run].report;
  const key = view.case;
  const r = report[key];
  const rows = selected();
  const cold = key === "cold";
  const t = tr;
  el("worklist").innerHTML = order
    .map((k, i) => {
      const group =
        i === 0
          ? t("Обработка JSON", "JSON task")
          : i === 2
            ? t("Отдельные функции", "Isolated functions")
            : i === 6
              ? t("Разовый запуск", "Single call")
              : "";
      return (
        (group ? `<span class="listgroup">${group}</span>` : "") +
        `<button class="work" data-case="${k}" aria-pressed="${k === key}"><span>${labels()[k]}</span>${k === "cold" ? `<em>${t("Неустойчиво", "Inconclusive")}</em>` : `<b>−${pct(report[k].saved)}</b>`}</button>`
      );
    })
    .join("");
  const strips = r.workers
    .map(
      (w, i) =>
        `<div class="strip"><label>${cold ? "*" : "P" + (i + 1)}</label>${rows
          .slice(i * 20, (i + 1) * 20)
          .map((v, j) => {
            const win = v.patch_ns < v.base_ns;
            const label =
              (cold ? "" : "P" + (i + 1) + " ") +
              "#" +
              v.pair +
              " · " +
              ms(v.base_ns / 1e6) +
              " → " +
              ms(v.patch_ns / 1e6);
            return `<button class="dot ${win ? "" : "loss"}" title="${label}" aria-label="${label}" data-pair="${i * 20 + j}">${win ? "−" : "+"}</button>`;
          })
          .join("")}</div>`,
    )
    .join("");
  const tag =
    r.verdict === "pass"
      ? t(
          "Экономия от 5% в каждом процессе",
          "At least 5% saved in each process",
        )
      : t("Нет явного выигрыша", "No clear gain");
  const note = cold
    ? t(
        "Патч был быстрее в 11 из 20 пар и медленнее в остальных 9. Процент рассчитан внутри пар, поэтому его знак может отличаться от разницы между медианами.",
        "The patch ran faster in 11 pairs and slower in 9. The percentage uses paired ratios, so it can point in the opposite direction to the difference between the medians.",
      )
    : t("Экономия по процессам P1, P2 и P3: ", "Time saved per process: ") +
      r.workers.map((x) => pct(x.saved)).join(" · ");
  el("detail").innerHTML =
    `<div class="row space"><span class="metrichead">${t("Серия", "Run")} ${view.run === "evidence" ? "A" : "B"} / ${r.pairs} ${t("пар", "pairs")}</span><span class="tag ${cold ? "caution" : ""}">${tag}</span></div><h3>${heading(key)}</h3><p>${explanation(key)}</p><div class="detailscore"><strong>${ms(r.base_ms)} → ${ms(r.patch_ms)}</strong><span>${t("По парам", "Paired change")} −${pct(r.saved)}</span></div><div class="row measurelegend"><span>${t("Быстрее", "Faster")} · ${r.wins}</span><span class="loss">${t("Медленнее", "Slower")} · ${r.pairs - r.wins}</span>${r.pairs > r.wins ? `<button class="textlink" id="slower">${t("Где патч медленнее", "Show a slower run")} ↗</button>` : ""}</div><div class="dots">${strips}</div><div class="pair" id="pair" aria-live="polite"></div><p class="note">${note}</p>`;
  updatePair(Math.min(view.pair, rows.length - 1));
  el("getCsv").innerHTML =
    icon("save") + " CSV · " + (view.run === "evidence" ? "A" : "B") + " (380)";
}
