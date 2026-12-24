"use strict";
// Language switcher in the hero: one panel per language, a colour per language,
// and an automatic step that stops as soon as the reader takes over.
const hero = el("top");
const bar = hero.querySelector(".langbar");
const tabs = Array.from(bar.querySelectorAll('[role="tab"]'));
const progress = hero.querySelector(".langprogress");
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const SLIDE_MS = 6500;
const FIRST_MS = 11000; // the measured Python example stays longer on the first screen
let slideTimer = null;
let slideCount = 0;
let slideHeld = false; // the pointer or the focus is inside an interactive part of the hero
let slideManual = calm.matches; // the reader chose a language, or asked for no motion
let slideVisible = true;

function showLang(code, byReader) {
  const tab = tabs.find((t) => t.dataset.lang === code);
  if (!tab) return;
  hero.dataset.lang = code;
  hero.style.setProperty("--lang", tab.style.getPropertyValue("--c"));
  hero.style.setProperty("--lang-night", tab.style.getPropertyValue("--n"));
  hero.style.setProperty("--lang-dark", tab.style.getPropertyValue("--d"));
  tabs.forEach((t) => {
    const on = t === tab;
    t.setAttribute("aria-selected", String(on));
    t.tabIndex = on ? 0 : -1;
  });
  hero
    .querySelectorAll("[data-for]")
    .forEach((n) => n.classList.toggle("on", n.dataset.for === code));
  if (bar.scrollWidth > bar.clientWidth) {
    bar.scrollTo({
      left: tab.offsetLeft - bar.clientWidth / 2 + tab.offsetWidth / 2,
      behavior: calm.matches ? "auto" : "smooth",
    });
  }
  if (byReader) slideManual = true;
  startSlide();
}
function startSlide() {
  stopSlide();
  progress.classList.remove("run");
  if (slideManual || !slideVisible || document.hidden) return;
  const wait = slideCount === 0 ? FIRST_MS : SLIDE_MS;
  progress.style.setProperty("--tick", wait + "ms");
  void progress.offsetWidth;
  progress.classList.add("run");
  if (slideHeld) return;
  slideTimer = setTimeout(() => {
    slideCount += 1;
    const i = tabs.findIndex((t) => t.dataset.lang === hero.dataset.lang);
    showLang(tabs[(i + 1) % tabs.length].dataset.lang, false);
  }, wait);
}
function stopSlide() {
  if (slideTimer) clearTimeout(slideTimer);
  slideTimer = null;
}
function hold(on) {
  slideHeld = on;
  hero.classList.toggle("held", on);
  if (on) stopSlide();
  else startSlide();
}
bar.addEventListener("click", (e) => {
  const tab = e.target.closest('[role="tab"]');
  if (tab) showLang(tab.dataset.lang, true);
});
bar.addEventListener("keydown", (e) => {
  const i = tabs.indexOf(document.activeElement);
  if (i < 0) return;
  const n = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
  if (n === undefined) return;
  e.preventDefault();
  const tab = tabs[(n + tabs.length) % tabs.length];
  showLang(tab.dataset.lang, true);
  tab.focus();
});
[bar, hero.querySelector(".panels")].forEach((part) => {
  part.addEventListener("pointerenter", () => hold(true));
  part.addEventListener("pointerleave", () => hold(false));
});
hero.addEventListener("focusin", () => hold(true));
hero.addEventListener("focusout", (e) => {
  if (!hero.contains(e.relatedTarget)) hold(false);
});
document.addEventListener("visibilitychange", startSlide);
calm.addEventListener("change", (e) => {
  if (e.matches) slideManual = true;
  startSlide();
});
if ("IntersectionObserver" in window) {
  new IntersectionObserver(
    (entries) => {
      slideVisible = entries[0].isIntersecting;
      startSlide();
    },
    { threshold: 0.2 },
  ).observe(hero);
}
document.documentElement.classList.add("js");
showLang("python", false);
