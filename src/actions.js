let past = null,
  priorFiles = null;
function raw(b64) {
  return Uint8Array.from(atob(b64), (x) => x.charCodeAt(0));
}
function save(name, data, type = "text/plain;charset=utf-8") {
  const a = document.createElement("a"),
    url = URL.createObjectURL(new Blob([data], { type }));
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
function legacy() {
  if (!past) past = read("past");
  if (!priorFiles) {
    const doc = new DOMParser().parseFromString(past, "text/html");
    priorFiles = JSON.parse(doc.getElementById("blobs").textContent);
  }
  return priorFiles;
}
function downloadPrior(name) {
  const item = legacy()[name];
  if (!item) return;
  save(
    name,
    raw(item.b64),
    name.endsWith(".pdf") ? "application/pdf" : "text/plain;charset=utf-8",
  );
}
function modal(title, body, wide = false) {
  const d = el("dialog");
  el("dialogTitle").textContent = title;
  d.classList.toggle("past", wide);
  el("inner").innerHTML = body;
  if (!d.open) d.showModal();
  d.scrollTop = 0;
  el("close").focus({ preventScroll: true });
}
function patch(name) {
  const s = db.evidence.scan.find((s) => s.function === name);
  if (!s) return;
  const lines = db.patches[name]
    .split(nl)
    .map(
      (l) =>
        `<span class="${l.startsWith("+") ? "plus" : l.startsWith("-") ? "minus" : ""}">${safe(l || " ")}</span>`,
    )
    .join("");
  modal(
    name + "() · " + s.path + ":" + s.line,
    `<pre class="codepatch" tabindex="0">${lines}</pre><p class="note">${tr("Так выглядит файл правки, который создал GHOST. Строки с минусом удаляются, с плюсом добавляются. Патч меняет и код, который выполняется при импорте.", "This is the original patch from GHOST. Minus lines are removed and plus lines added. This patch also changes what runs at import.")}</p><div class="actions"><button class="btn primary" data-getpatch="${name}">${icon("save")} ${tr("Скачать diff", "Download diff")}</button><button class="btn" data-goresult="${name}">${tr("Сравнить время", "Compare timings")} →</button></div><details><summary>Inflection · MIT</summary><pre>${safe(db.mit)}</pre></details>`,
  );
}
function table() {
  const rows = selected();
  const context = db[view.run].context.cases[view.case];
  const cells = rows
    .map(
      (v) =>
        `<tr><td>${v.worker ? "P" + v.worker + " · " : ""}#${v.pair}</td><td>${v.first}</td><td>${v.base_ns}</td><td>${v.patch_ns}</td><td class="${v.patch_ns < v.base_ns ? "plus" : "minus"}">${pct(100 * (1 - v.patch_ns / v.base_ns))}</td></tr>`,
    )
    .join("");
  modal(
    labels()[view.case] + " · " + (view.run === "evidence" ? "A" : "B"),
    `<p class="note">${tr("В каждой строке два замера в наносекундах. Колонка «Первым» показывает, какая версия запускалась первой: base (оригинал) или patch (с правкой). Отрицательная экономия означает, что патч работал медленнее.", "Nanoseconds. Negative savings mean the patch was slower. First shows which version ran first.")}</p><div class="tray" tabindex="0"><table><thead><tr>${[tr("Пара", "Pair"), tr("Первым", "First"), tr("До · нс", "Base · ns"), tr("После · нс", "Patch · ns"), tr("Экономия", "Saved")].map((t) => `<th>${t}</th>`).join("")}</tr></thead><tbody>${cells}</tbody></table></div><p class="note">${tr("Одинаковый результат", "Matching output")} · ${fmt(context.output_bytes, 0)} B · SHA-256</p><pre>${context.sha}</pre><button class="btn" data-csv>${icon("save")} ${tr("Вся серия", "Full run")} · CSV</button>`,
  );
}
function archive(id) {
  if (!past) past = read("past");
  modal(
    tr("Архив GHOST · 01–03", "GHOST archive · 01–03"),
    '<iframe title="GHOST 01–03" sandbox="allow-scripts allow-downloads allow-popups allow-popups-to-escape-sandbox"></iframe>',
    true,
  );
  const frame = el("inner").querySelector("iframe");
  const init =
    "view.english = " + String(view.en) + "; view.pane = " + (id || 1) + ";";
  const html = past
    .replace('view.english = location.search.includes("lang=en");', init)
    .replace(
      '<html lang="ru">',
      '<html lang="ru"' +
        (document.documentElement.classList.contains("night")
          ? ' class="night"'
          : "") +
        ">",
    );
  frame.srcdoc = id
    ? html.replace(
        "update();" + nl + "route(true);",
        "update();" +
          nl +
          'route(true);document.getElementById("studies").scrollIntoView({behavior:"instant"});',
      )
    : html;
}
function cite(n) {
  const file = "ghost-0" + n + ".bib";
  const bib = new TextDecoder().decode(raw(legacy()[file].b64));
  modal(
    "GHOST-0" + n + " / BibTeX",
    `<pre id="bib">${safe(bib)}</pre><button class="btn" data-legacy="${file}">${icon("save")} .bib</button>`,
  );
}
function library() {
  const t = tr;
  const entries = [
    null,
    [
      t("Поиск по списку и построение индекса", "List search or an index"),
      t(
        "Как перестановка двух строк меняет время поиска при одинаковых запросах.",
        "How swapping two rows changes search time for the same queries.",
      ),
    ],
    [
      t("Чтение метаданных Python-пакетов", "Reading Python package metadata"),
      t(
        "На 20 файлах метаданных кеш сократил число вызовов get_all() с 618 до 68.",
        "Across 20 metadata files, caching cut get_all() calls from 618 to 68.",
      ),
    ],
    [
      t("Обработка каталога за один проход", "One pass through an inventory"),
      t(
        "Ручная правка обошла кеш в 83 из 90 сравнений. Из 48 автоматически найденных вариантов ни один не прошёл все проверки.",
        "A manual edit beat the cache in 83 of 90 pairs. None of the 48 automatically generated candidates passed every check.",
      ),
    ],
    [
      t(
        "Преобразование имён полей в Inflection",
        "Converting field names in Inflection",
      ),
      t(
        "Четыре патча GHOST, тесты библиотеки и два прогона на данных EC2 и S3.",
        "Four GHOST patches, the library’s own tests and two runs on EC2 and S3 data.",
      ),
    ],
  ];
  el("libraryRows").innerHTML = [4, 3, 2, 1]
    .map(
      (n) =>
        `<article class="paperline"><b class="digit">0${n}</b><div><h3>${entries[n][0]}</h3><p>${entries[n][1]}</p></div><div class="actions">${n === 4 ? `<a class="btn" href="#flow">${t("Разбор", "Walkthrough")}</a><a class="btn" href="https://github.com/Balanov/ghost-research/tree/main/studies/GHOST-04">GitHub ↗</a><button class="btn" data-kit>${icon("save")} ZIP</button>` : `<button class="btn" data-past="${n}">${t("Разбор", "Study")} ↗</button><button class="btn" data-legacy="ghost-0${n}.pdf">${icon("save")} PDF</button><button class="btn" data-cite="${n}">BibTeX</button>`}</div></article>`,
    )
    .join("");
}
function commands() {
  active("cmd", view.cmd);
  const t = tr;
  const cmds = {
    scan: [
      "scan ../my-project ../ghost-out",
      t(
        "Замените ../my-project на путь к своему проекту. GHOST создаст папку ../ghost-out для отчёта. Если она уже есть, укажите другое имя за пределами проекта.",
        "Replace ../my-project with your source directory. Choose a path outside it for the report. GHOST creates ../ghost-out, so that folder must not exist yet.",
      ),
      t(
        "В sites.json вы найдёте список предложений. Для первых 12 GHOST сохранит правки в файлах *.unverified.diff. Ошибки разбора попадут в errors.json.",
        "Open sites.json for all findings. GHOST writes *.unverified.diff patches for the first 12. The errors.json file lists files the scanner could not parse.",
      ),
    ],
    lang: [
      "scan ../my-project ../ghost-out --lang go",
      t(
        "По умолчанию GHOST сканирует все поддерживаемые языки. Флаг --lang оставляет один язык, а команда langs выводит полный список. Замените ../my-project на путь к своему проекту и ../ghost-out на новую папку за его пределами.",
        "GHOST scans every supported language by default. The --lang flag keeps one language, and the langs command prints the full list. Replace ../my-project with your source directory and ../ghost-out with a new folder outside it.",
      ),
      t(
        "Отчёт такой же, как для Python: sites.json и *.unverified.diff. Для других языков патчи проверены компилятором, но не измерены по скорости.",
        "The report is the same as for Python: sites.json and *.unverified.diff. For other languages the patches are compiler-checked, not timed.",
      ),
    ],
    demo: [
      "demo ../inflection-report",
      t(
        "Команда скачает исходники Inflection 0.5.1 с PyPI (15 КБ), сверит контрольную сумму и проанализирует файлы без запуска библиотеки.",
        "Downloads 15 KB from PyPI, checks the hash and scans the Inflection sources without running them.",
      ),
      t(
        "В папке inflection-report появятся четыре патча и отчёт sites.json. Статус needs_workload означает, что для оценки правки нужен тест на типичной для вас задаче.",
        "Expect four patches and sites.json. The needs_workload status means you still need a representative test.",
      ),
    ],
    verify: [
      "verify",
      t(
        "Команда сверит контрольные суммы файлов и результаты обеих версий, затем пересчитает показатели по 760 парам замеров. Интернет не нужен.",
        "Offline audit, no third-party code execution. Checks data integrity, matching output, and all 760 pairs.",
      ),
      t(
        "В терминале появятся итоги серий A и B по сохранённым данным.",
        "Both recorded runs printed in the terminal. No new measurements are taken.",
      ),
    ],
    repeat: [
      "repeat ../field-cache ../field-new",
      t(
        "Для нового эксперимента с Inflection нужны CPython 3.15.3, Git и интернет при первой загрузке. Укажите новую папку для результатов. Перед запуском изучите field.py: команда выполняет код библиотеки и её тесты.",
        "To rerun the Inflection experiment, use CPython 3.15.3, Git and a new output directory. The first download needs internet access. Review field.py first: the command runs the library and its tests.",
      ),
      t(
        "В папке field-new будут замеры (pairs.csv), результаты тестов (tests.json) и параметры эксперимента (context.json).",
        "See field-new for the timings (pairs.csv), test results (tests.json) and run details (context.json).",
      ),
    ],
  };
  const [arg, desc, answer] = cmds[view.cmd];
  el("commandBody").innerHTML =
    `<div class="cmdline"><pre id="cmd">python -I -B ghost.py ${arg}</pre><button id="copy" aria-label="${t("Копировать команду", "Copy command")}" title="${t("Копировать", "Copy")}">${icon("copy")}</button></div><p>${desc}</p><p><strong>${t("Результат:", "Output:")}</strong> ${answer}</p>`;
  el("feedback").textContent = "";
  el("kitInfo").innerHTML =
    `${Math.ceil(kit.size / 1024)} KiB · ${t("сканер, пример и замеры", "scanner, harness and results")}<br><a href="https://github.com/Balanov/ghost-research">${t("Исходники на GitHub", "Source on GitHub")} ↗</a>`;
}
function median(a) {
  const arr = a.slice().sort((x, y) => x - y);
  return (arr[(arr.length - 1) >> 1] + arr[arr.length >> 1]) / 2;
}
async function digest(b) {
  const raw = await crypto.subtle.digest("SHA-256", b);
  return Array.from(new Uint8Array(raw), (x) =>
    x.toString(16).padStart(2, "0"),
  ).join("");
}
async function verify() {
  const receipt = el("receipt");
  receipt.classList.remove("fail");
  receipt.textContent = tr("Сверяю данные…", "Checking data…");
  let total = 0,
    hashed = 0;
  const check = (ok) => {
    if (!ok) throw Error("Mismatch");
  };
  try {
    for (const run of ["evidence", "repeat"]) {
      const data = db[run];
      if (globalThis.crypto?.subtle) {
        check(
          (await digest(new TextEncoder().encode(data.csv))) === data.digest,
        );
        hashed++;
      }
      const rows = parse(data.csv);
      check(rows.length === 380);
      total += rows.length;
      check(
        Object.keys(data.tests).length === 5 &&
          Object.values(data.tests).every(
            (x) => x.exit === 0 && x.passed === 455,
          ),
      );
      for (const key of order) {
        const a = rows.filter((r) => r.case === key);
        const ref = data.report[key];
        const jobs = key === "cold" ? [0] : [1, 2, 3];
        const stats = (vals, m) => {
          check(
            vals.length === m.pairs &&
              vals.every(
                (x) =>
                  x.base_ns > 0 &&
                  x.patch_ns > 0 &&
                  x.patch_sha === x.base_sha &&
                  x.base_sha === data.context.cases[key].sha,
              ),
          );
          check(m.wins === vals.filter((x) => x.patch_ns < x.base_ns).length);
          check(
            Math.abs(
              100 * (1 - median(vals.map((x) => x.patch_ns / x.base_ns))) -
                m.saved,
            ) < 1e-8,
          );
          check(
            median(vals.map((x) => x.base_ns)) / 1e6 === m.base_ms &&
              median(vals.map((x) => x.patch_ns)) / 1e6 === m.patch_ms &&
              median(vals.map((x) => x.base_ns - x.patch_ns)) / 1e6 ===
                m.delta_ms,
          );
        };
        stats(a, ref);
        check(a.length === jobs.length * 20);
        jobs.forEach((n, i) => {
          const v = a.filter((r) => r.worker === n);
          check(
            new Set(v.map((x) => x.pair)).size === 20 &&
              v.every((x) => x.pair >= 1 && x.pair <= 20),
          );
          check(
            ["base", "patch"].every(
              (arm) => v.filter((x) => x.first === arm).length === 10,
            ),
          );
          stats(v, ref.workers[i]);
        });
        if (key !== "cold")
          check(
            (ref.verdict === "pass") === ref.workers.every((x) => x.saved >= 5),
          );
      }
    }
    if (hashed === 2) check((await digest(raw(kit.b64))) === kit.sha);
    receipt.textContent =
      tr(
        "Все " + total + " пар замеров проверены. ",
        "Checked " + total + " timing pairs. ",
      ) +
      (hashed === 2
        ? tr(
            "Оба CSV и ZIP сверены по SHA-256.",
            "Both CSVs and the ZIP verified by SHA-256.",
          )
        : tr("SHA-256 недоступен.", "SHA-256 unavailable."));
  } catch {
    receipt.classList.add("fail");
    receipt.textContent = tr(
      "Расхождение. Сверьте данные с файлами в GitHub.",
      "Mismatch. Check the source files on GitHub.",
    );
  }
}
async function copy() {
  const line = el("cmd");
  try {
    await navigator.clipboard.writeText(line.textContent);
    el("feedback").textContent = tr("Скопировано.", "Copied.");
  } catch {
    const range = document.createRange();
    range.selectNodeContents(line);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    el("feedback").textContent = tr(
      "Текст выделен. Нажмите Ctrl+C или ⌘C.",
      "Text selected. Press Ctrl+C or ⌘C.",
    );
  }
}
function setCase(k, scroll = false) {
  view.case = k;
  view.pair = 0;
  drawResults();
  if (scroll) el("numbers").scrollIntoView({ block: "start" });
}
function outputCsv() {
  save(
    "GHOST-04-" + (view.run === "evidence" ? "A" : "B") + "-pairs.csv",
    db[view.run].csv,
    "text/csv;charset=utf-8",
  );
}
function paint() {
  document.documentElement.lang = tr("ru", "en");
  document.title = tr(
    "GHOST · Анализ кода и предложения по ускорению",
    "GHOST · Local code analyzer for loops and functions",
  );
  el("ru").setAttribute("aria-pressed", String(!view.en));
  el("en").setAttribute("aria-pressed", String(view.en));
  el("theme").setAttribute("aria-label", tr("Сменить тему", "Switch theme"));
  renderHero();
  renderCounts();
  renderStory();
  drawResults();
  commands();
  library();
  el("receipt").textContent = "";
  el("notice").textContent = db.mit;
}
function goHash() {
  const h = location.hash.slice(1);
  if (["study-1", "study-2", "study-3", "study-4"].includes(h))
    archive(Number(h.slice(-1)));
  if (h === "studies") el("library").scrollIntoView();
  if (h === "replicate") el("start").scrollIntoView();
}
el("dialog").addEventListener("close", () => {
  el("inner").replaceChildren();
  if (location.hash.startsWith("#study-")) {
    try {
      history.replaceState(null, "", "#library");
    } catch {}
  }
});
el("seePairs").onclick = () => {
  view.run = "evidence";
  setCase(view.scope);
};
el("numbers").addEventListener("keydown", (e) => {
  const k = e.target.closest("[data-pair]");
  if (!k) return;
  const items = selected().length;
  const cols = matchMedia("(max-width:560px)").matches ? 10 : 20;
  const dx = { ArrowRight: 1, ArrowLeft: -1, ArrowUp: -cols, ArrowDown: cols }[
    e.key
  ];
  if (dx) {
    e.preventDefault();
    updatePair((view.pair + items + dx) % items, true);
  }
});
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset,
    id = b.id;
  if (id === "ru" || id === "en") {
    view.en = id === "en";
    paint();
  }
  if (id === "theme") {
    b.setAttribute(
      "aria-pressed",
      String(document.documentElement.classList.toggle("night")),
    );
  }
  if (id === "sampleBtn") {
    view.sample = (view.sample + 1) % samples.length;
    sample();
  }
  if (d.scope) {
    view.scope = d.scope;
    renderHero();
  }
  if (d.step !== undefined || id === "nextStep") {
    view.step = id === "nextStep" ? view.step + 1 : Number(d.step);
    renderStory();
    if (id === "nextStep")
      el("steps")
        .querySelector("[aria-pressed=true]")
        .focus({ preventScroll: true });
  }
  if (d.patch) patch(d.patch);
  if (d.getpatch)
    save(
      db.evidence.scan.find((x) => x.function === d.getpatch)
        .unverified_preview,
      db.patches[d.getpatch],
    );
  if (d.goresult) {
    el("dialog").close();
    setCase(d.goresult, true);
  }
  if (d.skipcase) setCase(d.skipcase, true);
  if (d.run) {
    view.run = d.run;
    view.pair = 0;
    drawResults();
  }
  if (d.case) {
    setCase(d.case);
    el("worklist")
      .querySelector("[aria-pressed=true]")
      .focus({ preventScroll: true });
  }
  if (d.pair !== undefined) updatePair(Number(d.pair));
  if (id === "slower") {
    const a = selected().flatMap((v, i) => (v.patch_ns > v.base_ns ? [i] : []));
    if (a.length) updatePair(a.find((i) => i > view.pair) ?? a[0]);
  }
  if (id === "recalc") verify();
  if (id === "rowsBtn") table();
  if (id === "getCsv" || d.csv !== undefined) outputCsv();
  if (d.kit !== undefined)
    save("GHOST-04.zip", raw(kit.b64), "application/zip");
  if (d.cmd) {
    view.cmd = d.cmd;
    commands();
  }
  if (id === "copy") copy();
  if (d.past !== undefined) archive(Number(d.past));
  if (d.legacy) downloadPrior(d.legacy);
  if (d.cite) cite(d.cite);
  if (id === "close") el("dialog").close();
});
window.addEventListener("hashchange", goHash);
paint();
goHash();
