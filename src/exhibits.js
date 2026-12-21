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
      "времени для схемы EC2: JSON → 7 665 имён → JSON",
      "time for the EC2 model: JSON → 7,665 names → JSON",
    ),
    underscore: tr(
      "времени на 7 665 имён без обработки JSON",
      "time on 7,665 names without the JSON work",
    ),
    cold: tr(
      "импорт + один вызов. Патч выиграл 11 из 20 пар.",
      "import + one call. The patch won 11 of 20 pairs.",
    ),
  }[key];
  const bar = (b, n) =>
    `<div class="meter ${b ? "b" : ""}"><span>${b ? tr("С патчем", "Patched") : tr("Оригинал", "Original")}</span><div class="track"><i style="width:${(100 * n) / Math.max(m.base_ms, m.patch_ms)}%"></i></div><span>${ms(n)}</span></div>`;
  el("heroResults").innerHTML =
    `<div class="meterhead ${cold ? "neutral" : ""}"><strong>${cold ? tr("Без явного выигрыша", "No clear gain") : "−" + pct(m.saved)}</strong><span>${caption}</span></div>` +
    bar(false, m.base_ms) +
    bar(true, m.patch_ms);
  el("seePairs").textContent =
    tr("К " + m.pairs + " парам", "See " + m.pairs + " pairs") + " ↘";
}
function renderCounts() {
  const counts = db.trace;
  const rows = [
    ["re._compile", tr("Поиск шаблона в кеше", "Pattern lookups")],
    ["Pattern.sub", tr("Вызовы замены", "Substitution calls")],
    ["re._compiler.compile", tr("Компиляции шаблона", "Pattern compilations")],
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
      t("Сканер · без запуска чужого кода", "Scanner · no target execution"),
      t("Четыре функции с повторяющимися вызовами", "Four places worth a look"),
      t(
        "На входе — папка с четырьмя файлами Python. GHOST разобрал их синтаксис и обнаружил вызовы re.sub с постоянными шаблонами. Выберите строку, чтобы увидеть настоящий diff.",
        "GHOST parsed all four Python files and spotted calls to re.sub with fixed patterns. Pick a row to read its actual diff.",
      ),
      `<div class="codebox">${db.evidence.scan.map((s) => `<button class="found" data-patch="${s.function}"><b>${s.function}()</b><span>L${s.line}</span><span>${s.variants.length} ${t("вар.", "alts")} ↗</span></button>`).join("")}</div>`,
      t(
        "18 вариантов. Для каждой функции взяли первый, без отбора по скорости.",
        "18 alternatives. First preview per function, not the fastest of 18.",
      ),
    ],
    [
      t("Сканер · без ручной правки", "Scanner · no manual edits"),
      t(
        "Два шаблона вынесены из функции",
        "Two regexes move outside the function",
      ),
      t(
        "В underscore() один и тот же код вызывается для каждого имени. GHOST предлагает один раз создать два объекта шаблонов и вызывать их методы напрямую.",
        "Each name goes through the same calls in underscore(). GHOST proposes creating the two pattern objects once and using their methods directly.",
      ),
      `<div class="codebox"><div class="minus">− word = re.sub(pattern, repl, word)</div><div class="plus">+ rx = re.compile(pattern)  # ${t("при импорте", "at import")}</div><div class="plus">+ word = rx.sub(repl, word)</div></div><p class="note">${t("Схема одной замены. Python уже кеширует выражения: речь о более прямом вызове, а не о компиляции на каждом шаге.", "One simplified substitution. Python already caches patterns: this is a more direct call, not a full compilation avoided on every step.")}</p>`,
      `<button class="textlink" data-patch="underscore">${t("Полный diff", "Full diff")} ↗</button>`,
    ],
    [
      t(
        "Отдельная проверка · не часть scan",
        "Separate validation · not part of scan",
      ),
      t("Меняется скорость, а ответ?", "Did the output change?"),
      t(
        "Мы написали стенд и взяли описания API из Botocore. Каждый из четырёх патчей применяли к отдельной чистой копии Inflection. Ни один diff не исправляли вручную.",
        "We built a harness around API models from Botocore. Each preview was applied to its own clean copy of Inflection without hand edits.",
      ),
      `<div class="codebox"><div>${t("Оригинал", "Original")} · 455 / 455 ✓</div><div>${t("Каждая из 4 копий", "Each of 4 copies")} · 455 / 455 ✓</div><div class="add">EC2 · ${fmt(db.evidence.context.cases.ec2_json.output_bytes, 0)} ${t("байт совпали", "identical bytes")} ✓</div></div><p>${t("Проверены штатные тесты библиотеки и ответы на наших данных. Это не доказательство для любого входа.", "These are upstream tests and output checks on our inputs, not a proof for every input.")}</p>`,
      `<a class="textlink" href="https://github.com/Balanov/ghost-research/blob/main/studies/GHOST-04/evidence/tests.json">tests.json ↗</a>`,
    ],
    [
      t("Решение · для разработчика", "Decision · for the developer"),
      t("Для пакета имён — да. Для одного?", "For a batch, yes. For one call?"),
      t(
        "В каждом из трёх процессов экономия на EC2 была не меньше 5%. Во втором цикле на том же компьютере условие снова выполнилось.",
        "All three processes cleared the 5% threshold on EC2. The repeat on the same machine also passed.",
      ),
      `<div class="outcome">${t("Вынести на ревью для пакетной обработки. Не применять автоматически.", "Review for batch processing. Do not apply automatically.")}</div><p>${t("Импорт и один вызов: разница около 1%, выигрыш только в 11 из 20 пар в каждом цикле. Если это ваш сценарий, оставьте исходный код.", "For import plus a single call, the gap was about 1%, with just 11 wins in 20 pairs per run. For that scenario, keep the original.")}</p>`,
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
      "Разбор JSON → имена полей → underscore → новый JSON.",
      "Parse JSON → field names → underscore → new JSON.",
    ),
    s3_json: tr(
      "Тот же патч и другие данные. Входы S3 не смешаны с EC2.",
      "Same patch, different inputs. S3 data is kept apart from EC2.",
    ),
    underscore: tr(
      "Список имён уже в памяти. Без разбора и записи JSON.",
      "Field names already in memory. No JSON parsing or encoding.",
    ),
    camelize: tr(
      "Имена полей EC2 заранее переведены в snake_case.",
      "EC2 names converted to snake_case before timing.",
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
      "Свежий интерпретатор для каждой версии. Импорт + HTTPServerError → http_server_error. Сам запуск Python вне таймера.",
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
          ? t("Операция с JSON", "JSON task")
          : i === 2
            ? t("Отдельные функции", "Isolated functions")
            : i === 6
              ? t("Контроль", "Control")
              : "";
      return (
        (group ? `<span class="listgroup">${group}</span>` : "") +
        `<button class="work" data-case="${k}" aria-pressed="${k === key}"><span>${labels()[k]}</span>${k === "cold" ? `<em>${t("неясно", "unclear")}</em>` : `<b>−${pct(report[k].saved)}</b>`}</button>`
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
      ? t("Порог пройден", "Threshold met")
      : t("Нет явного выигрыша", "No clear gain");
  const note = cold
    ? t(
        "Патч выиграл лишь 11 пар из 20. Сравнение отдельных медиан и пар может дать разные знаки. Для одного вызова оставьте исходный код.",
        "Just 11 wins out of 20. Separate medians and paired ratios can point in opposite directions. For one call, keep the original.",
      )
    : t("Экономия по процессам: ", "Time saved per process: ") +
      r.workers.map((x) => pct(x.saved)).join(" · ");
  el("detail").innerHTML =
    `<div class="row space"><span class="metrichead">${t("Цикл", "Run")} ${view.run === "evidence" ? "A" : "B"} / ${r.pairs} ${t("пар", "pairs")}</span><span class="tag ${cold ? "caution" : ""}">${tag}</span></div><h3>${heading(key)}</h3><p>${explanation(key)}</p><div class="detailscore"><strong>${ms(r.base_ms)} → ${ms(r.patch_ms)}</strong><span>${t("В парах", "Paired")} −${pct(r.saved)}</span></div><div class="row measurelegend"><span>${t("Быстрее", "Faster")} · ${r.wins}</span><span class="loss">${t("Медленнее", "Slower")} · ${r.pairs - r.wins}</span>${r.pairs > r.wins ? `<button class="textlink" id="slower">${t("Показать проигрыш", "Show a loss")} ↗</button>` : ""}</div><div class="dots">${strips}</div><div class="pair" id="pair" aria-live="polite"></div><p class="note">${note}</p>`;
  updatePair(Math.min(view.pair, rows.length - 1));
  el("getCsv").innerHTML =
    icon("save") + " CSV · " + (view.run === "evidence" ? "A" : "B") + " (380)";
}
