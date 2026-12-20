// The page's own file browser: Open (pick one or more parts), New and Save a Copy As (pick a
// folder, type a name). A browser page can't look at local folders, so the server lists them
// (/api/file/browse: folders and .ofs parts only, names only). The desktop app uses the
// system's dialogs instead, and falls back to this where the window system has none.
import { $, esc, post, toast } from "./api.js";
import { askConfirm } from "./confirm.js";

const LAST_DIR = "openfusion.browse.dir";
const FOLDER_ICON = `<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M2 5.5A1.5 1.5 0 0 1 3.5 4h4l2 2h7A1.5 1.5 0 0 1 18 7.5v7a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 2 14.5z" fill="currentColor" opacity=".55"/></svg>`;
const PART_ICON = `<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M10 2.5 16.5 6v8L10 17.5 3.5 14V6z" fill="var(--accent)"/><path d="M10 2.5 16.5 6 10 9.5 3.5 6z" fill="color-mix(in srgb, var(--accent) 65%, white)"/></svg>`;

const TITLES = {
  open: ["Open parts", "Each part opens in its own tab. Ctrl-click to pick several."],
  new: ["New part", "Pick a folder and name the part."],
  save_as: ["Save a copy as", "A copy of this part, in the folder you pick."],
};

// What the name box holds, as a file name: "bracket" and "bracket.ofs" are the same part.
export function partFileName(name) {
  const n = String(name || "").trim();
  if (!n) return { error: "Give the part a name" };
  if (/[\\/:\0]/.test(n) || n.startsWith(".")) return { error: "A name can't contain / \\ or : (or start with a dot)" };
  return { file: n.toLowerCase().endsWith(".ofs") ? n : n + ".ofs" };
}

export function fmtSize(n) {
  return n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;
}

export class FileBrowser {
  // mode: open | new | save_as. opts.name: the name box to start with; opts.path: where to start.
  constructor(app, mode, opts = {}) {
    this.app = app; this.mode = mode; this.el = $("files-panel");
    this.data = null; this.error = ""; this.picked = new Set(); this.cursor = -1;
    this.hidden = false; this.carryOn = true; this.busy = false;
    this.name = opts.name || "";
    this.el.hidden = false;
    this.el.onclick = (e) => { if (e.target === this.el) this.app.closeFiles(); };
    this.el.innerHTML = `<div class="fb-card" role="dialog" aria-label="${esc(TITLES[mode][0])}"><p class="dc-empty">Loading…</p></div>`;
    let start = opts.path;
    if (!start) { try { start = localStorage.getItem(LAST_DIR) || null; } catch (e) { start = null; } }
    this.go(start, true);
  }

  close() { this.el.hidden = true; this.el.innerHTML = ""; this.el.onclick = null; }

  rows() { return this.data ? [...this.data.dirs.map((d) => ({ ...d, dir: true })), ...this.data.files] : []; }

  async go(path, fallback = false) {
    try {
      this.data = await post("/api/file/browse", { path: path || null, hidden: this.hidden });
      this.error = "";
      try { localStorage.setItem(LAST_DIR, this.data.path); } catch (e) { /* private mode */ }
    } catch (e) {
      if (fallback && path) return this.go(null);       // the remembered folder is gone: start somewhere sensible
      this.error = e.message;
      if (!this.data) { this.el.innerHTML = `<div class="fb-card"><p class="dc-err">${esc(this.error)}</p></div>`; return; }
    }
    this.picked.clear(); this.cursor = -1;
    if (this.data.picked) {
      const i = this.rows().findIndex((r) => !r.dir && r.name === this.data.picked);
      if (i >= 0) { this.cursor = i; this.pick(i, false); }
    }
    this.render();
    const list = this.el.querySelector(".fb-list");
    if (list && this.mode === "open") list.focus();
  }

  pick(i, add) {
    const r = this.rows()[i];
    if (!r || r.dir) return;
    if (this.mode === "open") {
      if (add) { this.picked.has(r.path) ? this.picked.delete(r.path) : this.picked.add(r.path); } else { this.picked = new Set([r.path]); }
    } else {
      this.name = r.name.replace(/\.ofs$/i, "");
    }
  }

  render() {
    const d = this.data, [title, sub] = TITLES[this.mode];
    const rows = this.rows();
    const recent = (d.recent || []).filter((r) => this.mode === "open").slice(0, 8);
    const rowHtml = (r, i) => {
      const sel = !r.dir && (this.mode === "open" ? this.picked.has(r.path) : this.name && r.name.replace(/\.ofs$/i, "") === this.name);
      return `<li role="option" aria-selected="${!!sel}"><button type="button" tabindex="-1" class="fb-row${r.dir ? " dir" : ""}${sel ? " sel" : ""}${i === this.cursor ? " cur" : ""}" data-i="${i}" title="${esc(r.path)}">
        ${r.dir ? FOLDER_ICON : PART_ICON}<span class="nm">${esc(r.dir ? r.name : r.name.replace(/\.ofs$/i, ""))}</span>${r.open ? `<span class="tag">open</span>` : ""}
        <span class="meta">${r.dir ? "" : `${esc(r.modified)} · ${fmtSize(r.size)}`}</span></button></li>`;
    };
    const saving = this.mode !== "open";
    const action = this.mode === "open" ? "Open" : this.mode === "new" ? "Create" : "Save copy";
    this.el.innerHTML = `<div class="fb-card" role="dialog" aria-label="${esc(title)}">
      <div class="pp-head"><b>${esc(title)}</b><span>${esc(sub)}</span><button type="button" class="pp-x" aria-label="Close">×</button></div>
      <div class="fb-bar">
        <button type="button" class="fb-up" title="Up one folder (Backspace)" aria-label="Up one folder" ${d.parent ? "" : "disabled"}>↑</button>
        <nav class="fb-crumbs" aria-label="Folder">${d.crumbs.map((c, i) => `<button type="button" data-go="${esc(c.path)}"${i === d.crumbs.length - 1 ? ' aria-current="location"' : ""}>${esc(c.name)}</button>`).join('<span aria-hidden="true">/</span>')}</nav>
        <input class="fb-path" value="${esc(d.path)}" aria-label="Folder path (type one and press Enter)" spellcheck="false" autocomplete="off">
      </div>
      <div class="fb-body">
        <nav class="fb-places" aria-label="Places"><h2>Places</h2>
          ${d.places.map((p) => `<button type="button" data-go="${esc(p.path)}" title="${esc(p.path)}"${p.path === d.path ? ' aria-current="true"' : ""}>${esc(p.label)}</button>`).join("")}
          ${recent.length ? `<h2>Recent</h2>${recent.map((r) => `<button type="button" data-recent="${esc(r.path)}" title="${esc(r.path)}">${esc(r.name)}<small>${esc(r.folder)}</small></button>`).join("")}` : ""}
        </nav>
        <ul class="fb-list" role="listbox" tabindex="0" aria-label="Folders and parts in ${esc(d.display)}" ${this.mode === "open" ? 'aria-multiselectable="true"' : ""}>
          ${rows.map(rowHtml).join("") || `<li class="dc-empty">${d.dirs.length || d.files.length ? "" : "No folders or parts here."}</li>`}
          ${d.truncated ? `<li class="dc-empty">This folder has more entries than are shown.</li>` : ""}
        </ul>
      </div>
      <div class="dc-err${this.busy ? " fb-busy" : ""}" role="status">${this.busy ? esc(this.busyText) : esc(this.error)}${saving && !d.writable ? `${this.error ? " · " : ""}You can't save in this folder.` : ""}</div>
      <div class="fb-foot">
        ${saving ? `<label class="fb-name">Name <input id="fb-name" value="${esc(this.name)}" spellcheck="false" autocomplete="off" placeholder="part name"><span class="ext">.ofs</span></label>`
          : `<span class="fb-picked">${this.picked.size ? `${this.picked.size === 1 ? esc([...this.picked][0].split(/[\\/]/).pop()) : `${this.picked.size} parts`}` : "Pick a part"}</span>`}
        ${this.mode === "save_as" ? `<label class="dc-check"><input type="checkbox" id="fb-carry" ${this.carryOn ? "checked" : ""}> carry on in the copy</label>` : ""}
        <label class="dc-check fb-hidden"><input type="checkbox" id="fb-hidden" ${this.hidden ? "checked" : ""}> hidden folders</label>
        <span class="fb-gap"></span>
        <button type="button" data-cancel>Cancel</button>
        <button type="button" class="primary" data-ok ${this.busy ? "disabled" : ""}>${this.busy ? "Working…" : action}</button>
      </div></div>`;
    this.bind();
  }

  bind() {
    const q = (s) => this.el.querySelector(s);
    q(".pp-x").onclick = () => this.app.closeFiles();
    q("[data-cancel]").onclick = () => this.app.closeFiles();
    q("[data-ok]").onclick = () => this.submit();
    q(".fb-up").onclick = () => this.data.parent && this.go(this.data.parent);
    this.el.querySelectorAll("[data-go]").forEach((b) => (b.onclick = () => this.go(b.dataset.go)));
    this.el.querySelectorAll("[data-recent]").forEach((b) => (b.onclick = () => this.open([b.dataset.recent])));
    const path = q(".fb-path");
    path.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") { e.preventDefault(); this.go(path.value.trim()); }
      if (e.key === "Escape") this.app.closeFiles();
    });
    q("#fb-hidden").onchange = (e) => { this.hidden = e.target.checked; this.go(this.data.path); };
    const carry = q("#fb-carry");
    if (carry) carry.onchange = () => (this.carryOn = carry.checked);
    const name = q("#fb-name");
    if (name) {
      name.oninput = () => { this.name = name.value; this.el.querySelectorAll(".fb-row.sel").forEach((r) => r.classList.remove("sel")); };
      name.addEventListener("keydown", (e) => {
        e.stopPropagation();
        if (e.key === "Enter") { e.preventDefault(); this.submit(); }
        if (e.key === "Escape") this.app.closeFiles();
      });
    }
    const list = q(".fb-list");
    list.querySelectorAll("[data-i]").forEach((b) => {
      const i = +b.dataset.i, r = this.rows()[i];
      b.onclick = (e) => {
        if (r.dir) return this.go(r.path);
        const mod = e.ctrlKey || e.metaKey || e.shiftKey;
        // a double click opens the part; timed here because the first click redraws the rows,
        // so the browser never sees two clicks on one element
        const again = !mod && this.lastClick && this.lastClick.i === i && e.timeStamp - this.lastClick.t < 450;
        this.lastClick = again ? null : { i, t: e.timeStamp };
        if (again) { this.mode === "open" ? this.open([r.path]) : this.submit(); return; }
        this.cursor = i; this.error = ""; this.pick(i, mod); this.render();
        const n = q("#fb-name"); if (n) n.focus(); else q(".fb-list").focus();
      };
    });
    list.addEventListener("keydown", (e) => this.listKey(e));
    if (name && this.mode !== "open" && !this.focused) { this.focused = true; name.focus(); name.select(); }
  }

  listKey(e) {
    const rows = this.rows();
    e.stopPropagation();
    if (e.key === "Escape") { this.app.closeFiles(); return; }
    if (e.key === "Backspace") { e.preventDefault(); if (this.data.parent) this.go(this.data.parent); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!rows.length) return;
      this.cursor = Math.max(0, Math.min(rows.length - 1, this.cursor + (e.key === "ArrowDown" ? 1 : -1)));
      this.pick(this.cursor, false);
      this.render();
      const l = this.el.querySelector(".fb-list"); l.focus();
      const c = l.querySelector(".fb-row.cur"); if (c) c.scrollIntoView({ block: "nearest" });
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      const r = rows[this.cursor];
      if (r && r.dir) return this.go(r.path);
      this.submit();
    }
  }

  async open(paths) {
    if (this.busy) return;
    if (!paths.length) { this.error = "Pick a part to open"; this.render(); return; }
    await this.run("open", { paths }, paths.length > 1 ? `Opened ${paths.length} parts` : null);
  }

  async submit() {
    if (this.busy) return;
    if (this.mode === "open") return this.open([...this.picked]);
    const n = partFileName(this.name);
    if (n.error) { this.error = n.error; this.render(); const i = this.el.querySelector("#fb-name"); if (i) i.focus(); return; }
    const exists = this.data.files.find((f) => f.name.toLowerCase() === n.file.toLowerCase());
    if (this.mode === "new") {
      if (exists) { this.error = `${n.file} already exists here. Open it, or pick another name.`; this.render(); return; }
      return this.run("new", { folder: this.data.path, name: n.file }, `New part ${n.file}`);
    }
    let overwrite = false;
    if (exists) {
      if (exists.open) { this.error = `${n.file} is open in a tab; close it first, or pick another name.`; this.render(); return; }
      overwrite = await askConfirm({ title: `Replace ${n.file}?`, message: `A part called ${n.file} is already in ${this.data.display}. Replacing it overwrites it with a copy of this part.`, ok: "Replace", danger: true });
      if (!overwrite) return;
    }
    await this.run("save_as", { folder: this.data.path, name: n.file, open: this.carryOn, overwrite },
      this.carryOn ? `Saved ${n.file}; this tab works in it now` : `Saved a copy: ${n.file}`);
  }

  async run(act, body, message) {
    this.busy = true; this.error = "";
    // opening builds the part before its tab appears; a big one can take minutes, so say so
    this.busyText = act === "open" ? `Building ${(body.paths || []).map((x) => x.split(/[\\/]/).pop()).join(", ")}… a big part can take a few minutes; its tab opens when the model is built.`
      : "Working…";
    this.render();
    let out;
    const send = () => post("/api/file/" + act, body);
    try { out = act === "open" ? await this.app.whileBuilding(body.paths.map((x) => x.split(/[\\/]/).pop()).join(", "), send) : await send(); } catch (e) { this.busy = false; this.error = e.message; this.render(); return; }
    this.busy = false;
    this.app.closeFiles();
    await this.app.refresh();
    if (message) toast(message);
    return out;
  }
}
