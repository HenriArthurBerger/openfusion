// A small yes/no question in the page (closing a tab with unsaved changes, replacing a file).
// Native confirm() boxes don't show in every desktop web view, so the app draws its own.
import { $, esc } from "./api.js";

export function askConfirm({ title, message, ok = "OK", cancel = "Cancel", danger = false }) {
  const el = $("confirm");
  return new Promise((resolve) => {
    const prev = document.activeElement;
    el.innerHTML = `<div class="cf-card" role="alertdialog" aria-modal="true" aria-labelledby="cf-title" aria-describedby="cf-msg">
      <b id="cf-title">${esc(title)}</b><p id="cf-msg">${esc(message)}</p>
      <div class="cf-btns"><button type="button" data-no>${esc(cancel)}</button>
        <button type="button" data-yes class="${danger ? "danger-fill" : "primary"}">${esc(ok)}</button></div></div>`;
    el.hidden = false;
    const done = (v) => {
      el.hidden = true; el.innerHTML = ""; document.removeEventListener("keydown", key, true);
      if (prev && prev.focus) prev.focus();
      resolve(v);
    };
    const key = (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); done(false); }
      else if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); done(true); }
      else e.stopPropagation();      // the app's shortcuts stay quiet while the question is up
    };
    document.addEventListener("keydown", key, true);
    el.querySelector("[data-yes]").onclick = () => done(true);
    el.querySelector("[data-no]").onclick = () => done(false);
    el.onclick = (e) => { if (e.target === el) done(false); };
    el.querySelector(danger ? "[data-no]" : "[data-yes]").focus();
  });
}
