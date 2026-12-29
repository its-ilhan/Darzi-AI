// Small building blocks shared by every screen.

// ---------- safe HTML ----------
const RAW = Symbol("raw");
export const raw = (s) => ({ [RAW]: String(s) });
export function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function part(v) {
  if (v === null || v === undefined || v === false) return "";
  if (Array.isArray(v)) return v.map(part).join("");
  if (typeof v === "object" && RAW in v) return v[RAW];
  return esc(v);
}
// html`<p>${userText}</p>` escapes everything except values wrapped in raw() or nested html`` results
export function html(strings, ...values) {
  let out = strings[0];
  values.forEach((v, i) => { out += part(v) + strings[i + 1]; });
  return raw(out);
}
export function render(el, content) {
  el.innerHTML = part(content);
  hydrateIcons(el);
}

// ---------- icons ----------
const ICONS = {
  mirror: '<path d="M6 21V10a6 7 0 0 1 12 0v11z"/><path d="M4 21h16"/>',
  hanger: '<path d="M12 7a2 2 0 1 1 2-2"/><path d="M12 7v2L3 16a1 1 0 0 0 .6 1.8h16.8A1 1 0 0 0 21 16l-9-7"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  person: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  settings: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  upload: '<path d="M12 15V4M7 9l5-5 5 5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5"/><path d="M4 20h16"/>',
  star: '<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>',
  starFill: '<path fill="currentColor" d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>',
  compare: '<path d="M12 3v18"/><path d="M8 7H4v10h4M16 7h4v10h-4"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.2 0 1.6-1 1.1-1.9-.6-1-.1-2.1 1.1-2.1H17a4 4 0 0 0 4-4c0-5.5-4-10-9-10z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
  refresh: '<path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v5h-5"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5v.5"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  open: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v6H4V6h6"/>',
  timer: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2M10 2h4"/>',
};
export function icon(name) {
  return raw(`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`);
}
export function hydrateIcons(root = document) {
  root.querySelectorAll("svg[data-icon]").forEach((svg) => {
    const name = svg.getAttribute("data-icon");
    svg.removeAttribute("data-icon");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = ICONS[name] || "";
  });
}

// ---------- formatting ----------
export const CATEGORY_LABEL = { tops: "Top", bottoms: "Bottom", "one-pieces": "Full set or long" };
export const PHOTO_TYPE_LABEL = { model: "Someone wearing it", "flat-lay": "Laid flat or on a hanger" };
export function price(n) {
  if (n === null || n === undefined || n === "") return "";
  return "৳" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 });
}
export function timeAgo(iso) {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  if (s < 86400 * 7) return `${Math.round(s / 86400)} days ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
export function duration(sec) {
  if (sec === null || sec === undefined || Number.isNaN(sec)) return "";
  sec = Math.max(0, Math.round(sec));
  if (sec < 60) return `${sec}s`;
  const m = Math.floor(sec / 60), s = sec % 60;
  return s ? `${m} min ${s}s` : `${m} min`;
}
export function estimate(seconds) {
  if (!seconds) return "";
  if (seconds < 50) return "under a minute";
  const min = seconds / 60;
  if (min < 1.5) return "about a minute";
  return `about ${Math.round(min)} min`;
}

// ---------- toasts ----------
export function toast(message, kind = "ok") {
  const box = document.getElementById("toasts");
  const t = document.createElement("div");
  t.className = `toast ${kind === "error" ? "error" : ""}`;
  t.innerHTML = part(html`${icon(kind === "error" ? "alert" : "check")}<span>${message}</span>`);
  box.append(t);
  while (box.children.length > 3) box.firstElementChild.remove();
  setTimeout(() => t.remove(), kind === "error" ? 7000 : 3500);
}
export function showError(e) {
  toast(e && e.message ? e.message : String(e), "error");
}

// ---------- dialogs ----------
// openDialog(build) -> Promise resolved with whatever close(value) is called with (undefined on Esc)
export function openDialog({ title, body, footer, onMount, wide = false }) {
  return new Promise((resolve) => {
    const dlg = document.createElement("dialog");
    if (wide) dlg.style.width = "min(720px, calc(100vw - 32px))";
    dlg.innerHTML = part(html`<form method="dialog" class="dlg" novalidate>
      <div class="dlg-head"><h2>${title}</h2>
        <button type="button" class="btn ghost icon sm" data-close aria-label="Close">${icon("close")}</button></div>
      <div class="dlg-body">${body}</div>
      ${footer ? html`<div class="dlg-foot">${footer}</div>` : ""}
    </form>`);
    document.body.append(dlg);
    let result;
    const close = (value) => { result = value; dlg.close(); };
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    dlg.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => close(undefined)));
    dlg.querySelector("form").addEventListener("submit", (e) => e.preventDefault());
    dlg.showModal();
    if (onMount) onMount(dlg, close);
  });
}

export async function confirmDialog({ title, message, confirm = "Delete", danger = true, checkbox = null }) {
  let checked = false;
  const ok = await openDialog({
    title,
    body: html`<p>${message}</p>${checkbox ? html`<label class="switch"><input type="checkbox" data-check><span class="track"></span><span class="txt"><b>${checkbox}</b></span></label>` : ""}`,
    footer: html`<button type="button" class="btn" data-close>Cancel</button>
      <button type="button" class="btn ${danger ? "danger solid" : "primary"}" data-yes>${confirm}</button>`,
    onMount: (dlg, close) => {
      dlg.querySelector("[data-yes]").addEventListener("click", () => {
        const box = dlg.querySelector("[data-check]");
        checked = box ? box.checked : false;
        close(true);
      });
      dlg.querySelector("[data-yes]").focus();
    },
  });
  return { ok: ok === true, checked };
}

// ---------- files ----------
export function pickFile(accept = "image/*") {
  return new Promise((resolve) => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = accept;
    input.addEventListener("change", () => resolve(input.files[0] || null));
    input.click();
  });
}

// A drop area that previews the chosen image. Returns {get file()}.
export function dropzone(el, { label = "Drop a photo here, or click to choose one" } = {}) {
  let file = null, url = null;
  const show = () => {
    el.innerHTML = part(file
      ? html`<img src="${url}" alt="Chosen photo"><input type="file" accept="image/*" aria-label="Choose another photo">`
      : html`<div>${icon("upload")}<b>${label}</b><div class="small muted">JPG, PNG or WEBP, up to 15 MB</div></div><input type="file" accept="image/*" aria-label="${label}">`);
    el.querySelector("input").addEventListener("change", (e) => set(e.target.files[0]));
  };
  const set = (f) => {
    if (!f) return;
    if (!f.type.startsWith("image/")) { toast("That file isn't an image. Use a JPG, PNG or WEBP photo.", "error"); return; }
    if (url) URL.revokeObjectURL(url);
    file = f; url = URL.createObjectURL(f); show();
  };
  el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("over"); });
  el.addEventListener("dragleave", () => el.classList.remove("over"));
  el.addEventListener("drop", (e) => { e.preventDefault(); el.classList.remove("over"); set(e.dataTransfer.files[0]); });
  show();
  return { get file() { return file; } };
}

// ---------- camera ----------
export const cameraAvailable = () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);

// Opens the camera, lets the person take a photo (now, or with a 5-second timer). Resolves a JPEG Blob or null.
export function takePhoto() {
  let stream = null, blob = null;
  return openDialog({
    title: "Take a photo",
    body: html`<div class="camera-view"><video autoplay playsinline muted></video><div class="countdown" hidden></div></div>
      <p class="hint">Stand back so your body shows down to the knees, face the camera, and keep your arms a little away from your sides.</p>
      <p class="hint" data-cam-error hidden></p>`,
    footer: html`<button type="button" class="btn" data-timer>${icon("timer")} In 5 seconds</button>
      <button type="button" class="btn primary" data-snap>${icon("camera")} Take photo</button>`,
    onMount: async (dlg, close) => {
      const video = dlg.querySelector("video");
      const err = dlg.querySelector("[data-cam-error]");
      const buttons = dlg.querySelectorAll("[data-timer],[data-snap]");
      const stop = () => { if (stream) stream.getTracks().forEach((t) => t.stop()); stream = null; };
      dlg.addEventListener("close", stop);
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 1920 }, height: { ideal: 1920 } }, audio: false });
        if (!dlg.open) { stop(); return; }
        video.srcObject = stream;
      } catch (e) {
        err.hidden = false;
        err.textContent = e.name === "NotAllowedError"
          ? "The browser wasn't allowed to use the camera. Allow camera access in the address bar, then try again."
          : "No camera was found. Upload a photo instead.";
        buttons.forEach((b) => (b.disabled = true));
        return;
      }
      const snap = () => {
        if (!video.videoWidth) return;
        const c = document.createElement("canvas");
        c.width = video.videoWidth; c.height = video.videoHeight;
        c.getContext("2d").drawImage(video, 0, 0);   // saved un-mirrored, so text on clothes reads correctly
        c.toBlob((b) => { blob = b; close(blob); }, "image/jpeg", 0.95);
      };
      dlg.querySelector("[data-snap]").addEventListener("click", snap);
      dlg.querySelector("[data-timer]").addEventListener("click", () => {
        const cd = dlg.querySelector(".countdown");
        buttons.forEach((b) => (b.disabled = true));
        let n = 5;
        cd.hidden = false; cd.textContent = n;
        const t = setInterval(() => {
          n -= 1;
          if (!dlg.open) { clearInterval(t); return; }
          if (n <= 0) { clearInterval(t); cd.hidden = true; snap(); } else cd.textContent = n;
        }, 1000);
      });
    },
  }).then((r) => r || null);
}

// ---------- misc ----------
export function debounce(fn, ms = 250) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
