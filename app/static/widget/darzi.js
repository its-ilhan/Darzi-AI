/* Darzi-AI for any clothing website.
 *
 *   <script src="https://YOUR-DARZI-SERVER/static/widget/darzi.js" defer></script>
 *   <button data-darzi-try="ITEM_ID">Try it on</button>
 *   <button data-darzi-size="ITEM_ID">Find my size</button>
 *
 * The tailor chat bubble appears by itself. To leave it out, add data-chat="off" to the script line.
 * Everything opens in its own window and its styles can't clash with the shop's (shadow DOM).
 *
 * For the shop's own code:
 *   Darzi.item = "ITEM_ID"      which product the page shows (null when none), so the chat knows
 *   "darzi:size" event          {itemId, size}: a size was recommended
 *   "darzi:product" event       {itemId}: a product was tapped in the chat. Call preventDefault() and open
 *                               its page. Without that, the try-on window opens.
 */
(() => {
  if (window.Darzi) return;
  const BASE = new URL(document.currentScript.src, location.href).origin;
  const CHAT = document.currentScript.dataset.chat !== "off";
  const url = (p) => (p ? new URL(p, BASE).href : "");
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem("darzi-" + k)) ?? d; } catch { return d; } },
    set(k, v) { try { v === null ? localStorage.removeItem("darzi-" + k) : localStorage.setItem("darzi-" + k, JSON.stringify(v)); } catch { /* private window */ } },
  };
  async function api(method, path, body) {
    const init = { method };
    if (body instanceof FormData) init.body = body;
    else if (body) { init.body = JSON.stringify(body); init.headers = { "Content-Type": "application/json" }; }
    let r;
    try { r = await fetch(BASE + path, init); } catch { throw new Error("Can't connect right now. Check your internet and try again."); }
    if (r.status === 204) return null;
    const j = await r.json().catch(() => null);
    if (!r.ok) {
      const e = new Error(typeof j?.detail === "string" ? j.detail : "Something went wrong. Please try again.");
      e.status = r.status; throw e;
    }
    return j;
  }

  const CSS = `
:host { all: initial; }
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
dialog { --ink: #1b2147; --soft: #5b6287; --line: #d9dce6; --indigo: #2b3a8c; --tint: #eceffa; --gold: #f0a81c; --red: #b5352b; --ok: #24684b;
  width: min(900px, calc(100vw - 24px)); height: min(680px, calc(100dvh - 24px)); max-width: none; max-height: none; padding: 0; border: 0; border-radius: 12px;
  background: #fff; color: var(--ink); font: 400 15px/1.5 "Hanken Grotesk", "Segoe UI", system-ui, sans-serif; overflow: hidden; color-scheme: light; }
dialog::backdrop { background: rgba(18, 22, 48, 0.55); }
.wrap { display: grid; grid-template-columns: 1fr 1fr; height: 100%; }
h2, h3, p, ul { margin: 0; }
h2 { font: 500 26px/1.15 "Bodoni Moda", Didot, Georgia, serif; }
button, input { font: inherit; color: inherit; }
button { cursor: pointer; }
:focus-visible { outline: 2px solid var(--indigo); outline-offset: 2px; }
.stage { position: relative; min-height: 0; background: #e9ebf1; overflow: hidden; }
.stage > img, .stage video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
.stage video { object-fit: cover; transform: scaleX(-1); background: #000; }
.stage .chip { position: absolute; left: auto; right: 16px; top: auto; bottom: 16px; width: 84px; height: 112px; object-fit: cover; border: 3px solid #fff; border-radius: 8px; box-shadow: 0 4px 18px rgba(20, 24, 60, 0.25); }
.stage .tag { position: absolute; left: 16px; top: 16px; padding: 4px 10px; border-radius: 99px; background: rgba(18, 22, 48, 0.78); color: #fff; font-size: 13px; }
.dim > img:first-child { opacity: 0.5; }
.count { position: absolute; inset: 0; display: grid; place-items: center; color: #fff; font: 600 110px "Bodoni Moda", Georgia, serif; text-shadow: 0 2px 20px rgba(0, 0, 0, 0.6); }
.side { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.head { display: flex; justify-content: space-between; align-items: start; gap: 12px; padding: 24px 24px 14px; }
.head p { color: var(--soft); }
.x { flex: none; width: 40px; height: 40px; margin: -8px -8px 0 0; border: 0; border-radius: 8px; background: none; font-size: 26px; line-height: 1; }
.x:hover { background: var(--tint); }
.tabs { display: flex; gap: 22px; margin: 0 24px; border-bottom: 1px solid var(--line); }
.tabs button { padding: 8px 0 10px; border: 0; border-bottom: 2px solid transparent; background: none; font-weight: 600; color: var(--soft); }
.tabs button[aria-selected="true"] { color: var(--indigo); border-color: var(--indigo); }
.body { flex: 1; min-height: 0; overflow: auto; padding: 20px 24px; display: flex; flex-direction: column; gap: 16px; }
.foot { padding: 14px 24px 20px; border-top: 1px solid var(--line); display: grid; gap: 8px; }
.b { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 46px; padding: 0 16px; border: 1px solid var(--line); border-radius: 8px; background: #fff; font-weight: 600; text-decoration: none; color: inherit; }
.b:hover { border-color: var(--soft); }
.b.main { min-height: 52px; border: 0; background: var(--gold); color: #261a00; font-size: 16px; }
.b.main:hover { background: #dd9708; }
.b:disabled { opacity: 0.5; cursor: not-allowed; }
.b.on { background: var(--tint); border-color: var(--indigo); color: var(--indigo); }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.hint { color: var(--soft); font-size: 14px; }
.t { padding: 0; border: 0; background: none; color: var(--indigo); font-weight: 600; text-decoration: underline; text-underline-offset: 3px; text-align: left; }
.links { display: flex; flex-wrap: wrap; gap: 8px 20px; }
.err { padding: 12px 14px; border-radius: 8px; background: #f8e4e2; color: #7d1f17; }
.test { padding: 10px 14px; border-radius: 8px; background: #fdf0d3; color: #573b00; font-size: 14px; }
label.f { display: grid; gap: 6px; font-weight: 600; font-size: 14px; }
.in { position: relative; }
.in input { width: 100%; height: 46px; padding: 0 46px 0 12px; border: 1px solid var(--line); border-radius: 8px; background: #fff; font-weight: 400; font-size: 16px; }
.in input:focus { outline: none; border-color: var(--indigo); box-shadow: 0 0 0 3px var(--tint); }
.in span { position: absolute; right: 12px; top: 11px; color: var(--soft); font-weight: 400; }
.seg { display: inline-flex; padding: 3px; border-radius: 8px; background: #eceef4; }
.seg button { min-height: 34px; padding: 0 14px; border: 0; border-radius: 6px; background: none; font-weight: 600; font-size: 14px; color: var(--soft); }
.seg button[aria-pressed="true"] { background: #fff; color: var(--ink); box-shadow: 0 1px 3px rgba(20, 24, 60, 0.15); }
.segs { display: flex; flex-wrap: wrap; gap: 10px; }
.answer { display: grid; grid-template-columns: auto 1fr; gap: 4px 18px; align-items: center; padding: 16px 18px; border-radius: 10px; background: var(--tint); }
.answer .big { font: 600 46px/1 "Bodoni Moda", Georgia, serif; color: var(--indigo); }
.answer b { font-size: 16px; }
.why { padding-left: 18px; display: grid; gap: 6px; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th { text-align: left; font-weight: 600; color: var(--soft); }
th, td { padding: 7px 6px; border-bottom: 1px solid var(--line); }
tr.pick td { font-weight: 700; }
.tight { color: var(--red); } .good { color: var(--ok); } .loose { color: var(--soft); }
.bar { height: 6px; border-radius: 3px; background: #e4e7f0; overflow: hidden; }
.bar i { display: block; height: 100%; background: var(--gold); transition: width 0.6s; }
.vers { display: flex; gap: 8px; flex-wrap: wrap; }
.vers button { width: 58px; height: 77px; padding: 0; border: 2px solid transparent; border-radius: 6px; overflow: hidden; background: #e9ebf1; }
.vers button[aria-pressed="true"] { border-color: var(--indigo); }
.vers img { width: 100%; height: 100%; object-fit: cover; display: block; }
@media (max-width: 720px) {
  dialog { width: 100vw; height: 100dvh; border-radius: 0; margin: 0; }
  .wrap { grid-template-columns: 1fr; grid-template-rows: 40% 1fr; } .wrap.size { grid-template-rows: 0 1fr; }
  .head { padding: 14px 18px 8px; } .tabs { margin: 0 18px; } .body { padding: 14px 18px; } .foot { padding: 10px 18px 14px; } h2 { font-size: 22px; }
}
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }`;

  let dlg, S = null, timer = null, stream = null;

  function build() {
    const host = document.createElement("div");
    document.body.append(host);
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `<style>${CSS}</style><dialog aria-label="Darzi-AI"></dialog>`;
    dlg = root.querySelector("dialog");
    dlg.addEventListener("close", () => { stopCamera(); clearTimeout(timer); S = null; });
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  }
  function stopCamera() { if (stream) stream.getTracks().forEach((t) => t.stop()); stream = null; }

  async function open(itemId, tab = "try") {
    if (!dlg) build();
    const me = { itemId, tab, item: null, person: null, job: null, jobs: [], show: 0, before: false, cam: false, busy: false, err: "",
      info: null, advice: null, m: store.get("size", { chest: "", waist: "", unit: "in", fit: "regular" }) };
    S = me;
    dlg.innerHTML = `<div class="wrap"><div class="stage"></div><div class="side"><div class="head"><p>Loading</p><button class="x" aria-label="Close">&times;</button></div></div></div>`;
    dlg.querySelector(".x").onclick = () => dlg.close();
    if (!dlg.open) dlg.showModal();
    const pid = store.get("person", null);
    try {
      const [item, info, person] = await Promise.all([api("GET", `/api/shop/items/${encodeURIComponent(itemId)}`),
        api("GET", "/api/shop/info"), pid ? api("GET", `/api/shop/photos/${encodeURIComponent(pid)}`).catch(() => null) : null]);
      if (S !== me) return;
      Object.assign(me, { item, info, person });
    } catch (e) { if (S === me) { me.err = e.status === 404 ? "This item isn't available to try on." : e.message; } }
    if (S === me) paint();
  }

  // ---------- drawing ----------
  const busyJob = () => S.job && (S.job.status === "queued" || S.job.status === "running");
  const results = () => S.jobs.flatMap((j) => j.pictures);
  function paint() {
    const s = S, it = s.item;
    const focus = dlg.getRootNode().activeElement?.dataset?.k;
    const scroll = dlg.querySelector(".body")?.scrollTop || 0;
    dlg.innerHTML = `<div class="wrap ${s.tab === "size" ? "size" : ""}"><div class="stage ${busyJob() ? "dim" : ""}">${stage()}</div>
      <div class="side"><div class="head"><div><h2>${esc(it ? it.name : "Darzi-AI")}</h2></div><button class="x" data-k="x" aria-label="Close">&times;</button></div>
      ${it ? `<div class="tabs" role="tablist"><button role="tab" data-k="t1" data-tab="try" aria-selected="${s.tab === "try"}">See it on you</button>
        ${it.sizes.length ? `<button role="tab" data-k="t2" data-tab="size" aria-selected="${s.tab === "size"}">Find your size</button>` : ""}</div>` : ""}
      <div class="body">${s.err ? `<p class="err" role="alert">${esc(s.err)}</p>` : ""}${!it ? "" : s.tab === "size" ? sizeBody() : tryBody()}</div>
      ${it && foot() ? `<div class="foot">${foot()}</div>` : ""}</div></div>`;
    bind();
    dlg.querySelector(".body").scrollTop = scroll;
    if (focus) dlg.querySelector(`[data-k="${focus}"]`)?.focus();
    if (s.cam && stream) dlg.querySelector("video").srcObject = stream;
  }
  function stage() {
    const s = S, r = results()[s.show];
    if (!s.item) return "";
    if (s.tab === "try" && s.cam) return `<video autoplay playsinline muted></video>`;
    const chip = `<img class="chip" src="${url(s.item.thumb_url)}" alt="${esc(s.item.name)}">`;
    if (s.tab === "try" && r && !busyJob()) return s.before
      ? `<img src="${url(s.person?.image_url)}" alt="Your photo"><span class="tag">Before</span>`
      : `<img src="${url(r)}" alt="You in the ${esc(s.item.name)}">`;
    if (s.tab === "try" && s.person) return `<img src="${url(s.person.image_url)}" alt="Your photo">${chip}`;
    return `<img src="${url(s.item.image_url)}" alt="${esc(s.item.name)}" style="object-fit:cover">`;
  }
  const testNote = () => (S.info?.test_mode ? `<p class="test">The AI model is switched off right now, so the clothing is only pasted on.</p>` : "");
  const seconds = () => (S.info?.seconds || 60) + 5;
  const wait = (sec) => (sec < 50 ? "less than a minute" : sec < 100 ? "about a minute and a half" : `about ${Math.round(sec / 60)} minutes`);
  function tryBody() {
    const s = S;
    if (s.cam) return `<p>Stand back until you can see yourself down to the knees. Face the camera with your arms a little away from your body.</p>`;
    if (busyJob()) {
      const gone = (Date.now() - new Date(s.job.started_at || s.job.created_at)) / 1000, all = seconds();
      const ahead = s.job.ahead;
      return `<div style="display:grid;gap:12px" aria-live="polite"><b>${ahead ? `${ahead} ahead of you` : "Dressing you"}</b><div class="bar"><i style="width:${ahead ? 4 : Math.min(96, 6 + (gone / all) * 90)}%"></i></div>
        <p class="hint">This takes ${wait(all * (ahead + 1))}. You can find your size while you wait.</p></div>`;
    }
    const rs = results();
    if (rs.length) return `${testNote()}
      ${rs.length > 1 ? `<div class="vers" role="group" aria-label="Versions">${rs.map((r, i) => `<button data-k="v${i}" data-ver="${i}" aria-pressed="${i === s.show}" aria-label="Version ${i + 1}"><img src="${url(r)}" alt=""></button>`).join("")}</div>` : ""}
      <div class="two"><button class="b ${s.before ? "on" : ""}" data-k="before" data-act="before" aria-pressed="${s.before}">${s.before ? "Show after" : "Show before"}</button>
        <a class="b" href="${url(rs[s.show])}" download="try-on.jpg" target="_blank" rel="noopener">Save picture</a></div>
      <p class="hint">This picture shows the look, not the exact fit. For the fit, use Find your size.</p>
      <div class="links"><button class="t" data-act="change">Use a different photo</button><button class="t" data-act="forget">Delete my photo</button></div>`;
    if (s.person) return `${testNote()}<p>Ready when you are. This takes ${wait(seconds())}.</p>
      <div class="links"><button class="t" data-act="change">Use a different photo</button><button class="t" data-act="forget">Delete my photo</button></div>`;
    return `${testNote()}<p>Add a photo of yourself and see how this looks on you.</p>
      <div class="two"><button class="b" data-k="cam" data-act="camera" ${s.busy ? "disabled" : ""}>Take a photo</button><button class="b" data-k="up" data-act="upload" ${s.busy ? "disabled" : ""}>${s.busy ? "Saving" : "Upload a photo"}</button></div>
      <ul class="why hint"><li>Stand straight and face the camera.</li><li>Use daylight if you can.</li><li>Show your body down to the knees.</li></ul>
      <p class="hint">Your photo is only used to make your try-on pictures. You can delete it here at any time${s.info?.keep_days ? `, and it's deleted by itself after ${s.info.keep_days} ${s.info.keep_days === 1 ? "day" : "days"}` : ""}.</p>`;
  }
  function sizeBody() {
    const { m, advice: a } = S;
    const field = (k, label, tip) => `<label class="f">${label}<div class="in"><input data-k="${k}" data-in="${k}" inputmode="decimal" autocomplete="off" value="${esc(m[k])}" placeholder="${m.unit === "in" ? tip[0] : tip[1]}"><span>${m.unit}</span></div></label>`;
    const seg = (k, opts) => `<div class="seg">${opts.map(([v, l]) => `<button data-k="${k}${v}" data-seg="${k}" data-v="${v}" aria-pressed="${m[k] === v}">${l}</button>`).join("")}</div>`;
    let out = `<div class="two">${field("chest", "Chest", ["38", "97"])}${field("waist", "Waist", ["32", "81"])}</div>
      <div class="segs">${seg("unit", [["in", "Inches"], ["cm", "Centimetres"]])}${seg("fit", [["regular", "Regular fit"], ["loose", "Loose fit"]])}</div>
      <p class="hint">Measure your body, not your clothes. Chest: around the fullest part. Waist: around your belly button, relaxed.</p>`;
    if (!a) return out;
    const f = (x) => (m.unit === "cm" ? Math.round(x * 2.54) : x);
    out += `<div class="answer" aria-live="polite"><span class="big">${esc(a.size || "–")}</span><div><b>${a.size ? `Get size ${esc(a.size)}` : "None of these sizes will fit you well"}</b>
      ${a.what === "blouse size" ? `<br><span class="hint">This is the size of the blouse. The sharee itself fits everyone.</span>` : ""}</div></div>
      <ul class="why">${a.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      ${a.tips.length ? `<div><b>Good to know</b><ul class="why hint" style="margin-top:6px">${a.tips.map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>` : ""}
      <table><thead><tr><th>Size</th><th>Chest</th>${a.sizes.some((r) => r.waist) ? "<th>Waist</th>" : ""}<th>On you</th></tr></thead><tbody>${a.sizes.map((r) =>
        `<tr class="${r.size === a.size ? "pick" : ""}"><td>${esc(r.size)}</td><td>${f(r.chest)}</td>${a.sizes.some((x) => x.waist) ? `<td>${r.waist ? f(r.waist) : ""}</td>` : ""}<td class="${r.verdict}">${{ tight: "Too tight", good: "Fits", loose: "Loose" }[r.verdict]}</td></tr>`).join("")}</tbody></table>
      <p class="hint">${a.chart_source === "shop" ? "From this shop's size chart." : "From a standard chart for this kind of garment. The shop's own sizes may differ a little."}</p>`;
    return out;
  }
  function foot() {
    const s = S;
    if (s.tab === "size") return `<button class="b main" data-k="find" data-act="find">Find my size</button>`;
    if (s.cam) return `<div class="two"><button class="b" data-act="timer">In 5 seconds</button><button class="b main" data-act="snap">Take photo</button></div><button class="t" data-act="nocam">Cancel</button>`;
    if (busyJob() || !s.person) return "";
    return `<button class="b main" data-k="go" data-act="go" ${s.busy ? "disabled" : ""}>${results().length ? "Make another version" : "Try it on"}</button>`;
  }

  // ---------- doing ----------
  function bind() {
    const on = (sel, ev, fn) => dlg.querySelectorAll(sel).forEach((el) => el.addEventListener(ev, () => fn(el)));
    dlg.querySelector(".x").onclick = () => dlg.close();
    on("[data-tab]", "click", (b) => { stopCamera(); Object.assign(S, { tab: b.dataset.tab, err: "", cam: false }); paint(); });
    on("[data-ver]", "click", (b) => { S.show = Number(b.dataset.ver); S.before = false; paint(); });
    on("[data-in]", "input", (i) => { S.m[i.dataset.in] = i.value; store.set("size", S.m); });
    dlg.querySelectorAll("[data-in]").forEach((i) => i.addEventListener("keydown", (e) => { if (e.key === "Enter") act.find(); }));
    on("[data-seg]", "click", (b) => {
      const { seg, v } = b.dataset, m = S.m;
      if (seg === "unit" && m.unit !== v) for (const k of ["chest", "waist"]) {
        const n = parseFloat(m[k]);
        if (n) m[k] = String(v === "cm" ? Math.round(n * 2.54) : Math.round(n / 2.54 * 2) / 2);
      }
      m[seg] = v; store.set("size", m);
      if (seg === "fit" && S.advice) act.find(); else paint();
    });
    on("[data-act]", "click", (b) => act[b.dataset.act](b));
  }
  async function savePhoto(blob, name) {
    const me = S;
    if (!blob) return;
    Object.assign(me, { busy: true, err: "" }); paint();
    try {
      const form = new FormData(); form.append("image", blob, name);
      const p = await api("POST", "/api/shop/photos", form);
      store.set("person", p.id);
      Object.assign(me, { person: p, jobs: [], job: null, show: 0 });
    } catch (e) { me.err = e.message; }
    me.busy = false;
    if (S === me) paint();
  }
  async function watch(me) {
    if (S !== me) return;
    try { me.job = await api("GET", `/api/shop/tryons/${me.job.id}`); } catch (e) { if (e.status === 404) { me.job = null; me.err = "That try-on was deleted. Please try again."; } }
    if (S !== me) return;
    if (me.job?.status === "done") { me.jobs.push(me.job); me.job = null; me.show = results().length - 1; me.before = false; }
    else if (me.job?.status === "error") { me.err = me.job.error || "The try-on didn't work. Please try again."; me.job = null; }
    else timer = setTimeout(() => watch(me), 1500);
    if (me.tab === "try" || !me.job) paint();
  }
  const act = {
    upload() {
      const i = document.createElement("input"); i.type = "file"; i.accept = "image/*";
      i.onchange = () => i.files[0] && savePhoto(i.files[0], i.files[0].name); i.click();
    },
    async camera() {
      const me = S; me.err = "";
      try {
        const got = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 1920 }, height: { ideal: 1920 } } });
        if (S !== me) { got.getTracks().forEach((t) => t.stop()); return; }
        stream = got; me.cam = true;
      } catch (e) {
        me.err = e?.name === "NotAllowedError" ? "The browser blocked the camera. Allow it in the address bar, or upload a photo." : "No camera was found. Upload a photo instead.";
      }
      if (S === me) paint();
    },
    nocam() { stopCamera(); S.cam = false; paint(); },
    snap() {
      const v = dlg.querySelector("video");
      if (!v?.videoWidth) return;
      const c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight; c.getContext("2d").drawImage(v, 0, 0);
      stopCamera(); S.cam = false; const me = S;
      c.toBlob((b) => S === me && savePhoto(b, "camera.jpg"), "image/jpeg", 0.95);
    },
    timer() {
      const me = S, box = document.createElement("div"); let n = 5;
      dlg.querySelectorAll(".foot .b").forEach((b) => (b.disabled = true));
      box.className = "count"; box.textContent = n; dlg.querySelector(".stage").append(box);
      const t = setInterval(() => { n -= 1; if (S !== me || !me.cam) return clearInterval(t); if (n) box.textContent = n; else { clearInterval(t); act.snap(); } }, 1000);
    },
    reset() { store.set("person", null); Object.assign(S, { person: null, jobs: [], show: 0, before: false, err: "" }); paint(); },
    // Both remove the photo and its try-on pictures from the server, so nothing is left behind
    change() { return act.forget(); },
    async forget() {
      const me = S;
      try { await api("DELETE", `/api/shop/photos/${me.person.id}`); } catch (e) { if (e.status !== 404) { me.err = e.message; paint(); return; } }
      if (S === me) act.reset();
    },
    before() { S.before = !S.before; paint(); },
    async go() {
      const me = S; Object.assign(me, { busy: true, err: "" }); paint();
      try {
        me.job = await api("POST", "/api/shop/tryons", { photo_id: me.person.id, item_id: me.itemId });
      } catch (e) { me.err = e.message; }
      me.busy = false;
      if (S !== me) return;
      paint(); if (me.job) timer = setTimeout(() => watch(me), 700);
    },
    async find() {
      const me = S, m = me.m, num = (x) => { const n = parseFloat(String(x).replace(",", ".")); return Number.isFinite(n) ? (m.unit === "cm" ? n / 2.54 : n) : null; };
      me.err = "";
      if (num(m.chest) === null) { me.advice = null; me.err = "Add your chest measurement first."; paint(); return; }
      try {
        me.advice = await api("POST", "/api/shop/size", { item_id: me.itemId, chest: num(m.chest), waist: num(m.waist), preference: m.fit });
        if (me.advice.size) window.dispatchEvent(new CustomEvent("darzi:size", { detail: { itemId: me.itemId, size: me.advice.size } }));
      } catch (e) { me.advice = null; me.err = e.message; }
      if (S !== me) return;
      paint(); dlg.querySelector(me.err ? ".err" : ".answer")?.scrollIntoView({ block: "start" });
    },
  };

  document.addEventListener("click", (e) => {
    const b = e.target.closest?.("[data-darzi-try],[data-darzi-size]");
    if (!b) return;
    e.preventDefault();
    open(b.dataset.darziTry || b.dataset.darziSize, b.dataset.darziTry ? "try" : "size");
  });

  // ==================================================================== the tailor chat
  const CHAT_CSS = `
:host { all: initial; }
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
.root { --ink: #1b2147; --soft: #5b6287; --line: #d9dce6; --indigo: #2b3a8c; --tint: #eceffa; --gold: #f0a81c;
  position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; color: var(--ink); font: 400 15px/1.45 "Hanken Grotesk", "Segoe UI", system-ui, sans-serif; color-scheme: light; }
button, textarea { font: inherit; color: inherit; }
button { cursor: pointer; }
:focus-visible { outline: 2px solid var(--indigo); outline-offset: 2px; }
.bubble { display: flex; align-items: center; gap: 10px; height: 54px; padding: 0 20px 0 16px; border: 0; border-radius: 27px; background: var(--indigo); color: #fff; font-weight: 600; box-shadow: 0 6px 24px rgba(20, 24, 60, 0.32); }
.bubble:hover { background: #22307a; }
.bubble svg { width: 24px; height: 24px; }
.panel:focus { outline: none; }
.panel { display: flex; flex-direction: column; width: 384px; height: min(620px, calc(100dvh - 40px)); border-radius: 14px; background: #fff; box-shadow: 0 12px 48px rgba(20, 24, 60, 0.32); overflow: hidden; }
.top { display: flex; align-items: center; gap: 12px; padding: 12px 8px 12px 16px; background: var(--indigo); color: #fff; }
.top div { flex: 1; min-width: 0; }
.top b { display: block; font: 500 20px/1.2 "Bodoni Moda", Didot, Georgia, serif; }
.top small { font-size: 13px; opacity: 0.85; }
.top button { min-width: 40px; height: 40px; padding: 0 10px; border: 0; border-radius: 8px; background: none; font-size: 13px; font-weight: 600; }
.top button:hover { background: rgba(255, 255, 255, 0.15); }
.top .close { font-size: 26px; line-height: 1; }
.top :focus-visible { outline-color: #fff; }
.log { flex: 1; min-height: 0; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 10px; overscroll-behavior: contain; }
.m { max-width: 86%; padding: 10px 14px; border-radius: 14px; white-space: pre-wrap; overflow-wrap: anywhere; }
.m.a { align-self: flex-start; background: var(--tint); border-bottom-left-radius: 4px; }
.m.u { align-self: flex-end; background: var(--ink); color: #fff; border-bottom-right-radius: 4px; }
.m.err { background: #f8e4e2; color: #7d1f17; }
.m .t { display: block; margin-top: 6px; padding: 0; border: 0; background: none; color: inherit; font-weight: 600; text-decoration: underline; }
.note { color: var(--soft); font-size: 13px; }
.cards { display: flex; gap: 10px; overflow-x: auto; margin: 0 -16px; padding: 2px 16px 8px; scroll-snap-type: x proximity; flex: none; }
.card { flex: 0 0 142px; scroll-snap-align: start; scroll-margin-left: 16px; display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
.card .go { flex: 1; display: flex; flex-direction: column; justify-content: flex-start; padding: 0; border: 0; background: none; text-align: left; }
.card img { display: block; width: 100%; height: 150px; object-fit: cover; background: #f1f0ec; }
.card span { display: block; padding: 8px 10px 0; font-weight: 600; font-size: 14px; line-height: 1.3; }
.card i { display: block; padding: 2px 10px 8px; font-style: normal; font-size: 13px; color: var(--soft); }
.card .try { margin: 0 8px 8px; min-height: 36px; border: 0; border-radius: 7px; background: var(--gold); color: #261a00; font-weight: 600; font-size: 14px; }
.card .try:hover { background: #dd9708; }
.size { display: grid; grid-template-columns: auto 1fr; gap: 14px; align-items: center; padding: 12px 14px; border: 1px solid var(--line); border-radius: 12px; font-size: 14px; }
.size strong { min-width: 40px; text-align: center; font: 600 36px/1 "Bodoni Moda", Georgia, serif; color: var(--indigo); }
.size p { margin: 2px 0 0; color: var(--soft); }
.starts { display: flex; flex-wrap: wrap; gap: 8px; }
.starts button { min-height: 38px; padding: 6px 14px; border: 1px solid var(--indigo); border-radius: 19px; background: #fff; color: var(--indigo); font-weight: 600; font-size: 14px; text-align: left; }
.starts button:hover { background: var(--tint); }
.dots { display: flex; gap: 5px; padding: 15px 14px; }
.dots i { width: 7px; height: 7px; border-radius: 50%; background: var(--indigo); animation: d 1.1s infinite; }
.dots i:nth-child(2) { animation-delay: 0.15s; } .dots i:nth-child(3) { animation-delay: 0.3s; }
@keyframes d { 0%, 60%, 100% { opacity: 0.25; } 30% { opacity: 1; } }
form { display: flex; align-items: flex-end; gap: 8px; margin: 0; padding: 12px; border-top: 1px solid var(--line); }
textarea { flex: 1; min-width: 0; height: 44px; max-height: 120px; padding: 11px 14px; border: 1px solid var(--line); border-radius: 22px; background: #fff; font-size: 16px; line-height: 20px; resize: none; }
textarea:focus { outline: none; border-color: var(--indigo); box-shadow: 0 0 0 3px var(--tint); }
.send { flex: none; height: 44px; padding: 0 18px; border: 0; border-radius: 22px; background: var(--indigo); color: #fff; font-weight: 600; }
.send:disabled { opacity: 0.45; cursor: not-allowed; }
.fine { margin: 0; padding: 0 16px 10px; color: var(--soft); font-size: 12px; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 520px) { .root { right: 14px; bottom: 14px; } .root.open { inset: 0; } .panel { width: 100%; height: 100dvh; border-radius: 0; } }
@media (prefers-reduced-motion: reduce) { .dots i { animation: none; } }`;
  const ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16v11H11l-5 4v-4H4z"/><path d="M8.5 9h7M8.5 12h4.5"/></svg>`;
  const HELLO = "Assalamu alaikum! I'm Darzi, your tailor. Tell me what you're looking for, or give me your measurements and I'll find your size. English, Bangla or Banglish, all fine.";
  const STARTS = ["I want a red shirt", "Eid er jonno Panjabi dekhan", "Help me find my size"];
  const keep = {
    get() { try { const m = JSON.parse(sessionStorage.getItem("darzi-chat")); return Array.isArray(m) ? m : []; } catch { return []; } },
    set(m) { try { sessionStorage.setItem("darzi-chat", JSON.stringify(m.slice(-40))); } catch { /* private window */ } },
  };
  const taka = (n) => (n === null || n === undefined ? "" : "৳" + Number(n).toLocaleString("en-IN"));
  let chatRoot, C = null;

  function buildChat() {
    const host = document.createElement("div");
    document.body.append(host);
    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `<style>${CHAT_CSS}</style><div class="root"></div>`;
    chatRoot = shadow.querySelector(".root");
    C = { open: false, busy: false, error: "", msgs: keep.get(), draft: "", run: 0 };
    // Keys typed in the chat shouldn't trigger the shop's own shortcuts
    for (const ev of ["keydown", "keyup", "keypress"]) host.addEventListener(ev, (e) => e.stopPropagation());
    paintChat();
  }
  function setOpen(open) {
    C.open = open; paintChat();
    (open ? chatRoot.querySelector("textarea") : chatRoot.querySelector(".bubble"))?.focus({ preventScroll: true });
  }
  function messageHTML(m, i) {
    if (m.role === "user") return `<div class="m u"><span class="sr">You: </span>${esc(m.text)}</div>`;
    const s = m.size;
    return `<div class="m a"><span class="sr">Darzi: </span>${esc(m.text)}</div>
      ${s && s.size ? `<div class="size"><strong>${esc(s.size)}</strong><div><b>${esc(s.for_name || "Your size")}${s.what === "blouse size" ? ", blouse" : ""}</b><p>${esc(s.reasons[0])}</p></div></div>` : ""}
      ${m.items?.length ? `<div class="cards" role="group" aria-label="Products">${m.items.map((p) => `<div class="card"><button type="button" class="go" data-p="${esc(p.id)}"><img src="${esc(url(p.thumb_url))}" alt=""><span>${esc(p.name)}</span><i>${taka(p.price)}</i></button>
        <button type="button" class="try" data-t="${esc(p.id)}" aria-label="Try on ${esc(p.name)}">Try it on</button></div>`).join("")}</div>` : ""}
      ${m.notice ? `<p class="note" style="margin:0">${esc(m.notice)}</p>` : ""}`;
  }
  function paintChat() {
    chatRoot.classList.toggle("open", C.open);
    if (!C.open) {
      chatRoot.innerHTML = `<button type="button" class="bubble">${ICON} Ask Darzi</button>`;
      chatRoot.querySelector(".bubble").onclick = () => setOpen(true);
      return;
    }
    if (!chatRoot.querySelector(".panel")) {
      chatRoot.innerHTML = `<section class="panel" role="dialog" aria-label="Chat with Darzi" tabindex="-1"><div class="top"><div><b>Darzi</b><small>Your tailor</small></div>
          <button type="button" class="new">New chat</button><button type="button" class="close" aria-label="Close chat">&times;</button></div>
        <div class="log" role="log" aria-live="polite"></div>
        <form><textarea rows="1" maxlength="1000" placeholder="Write a message" aria-label="Write a message"></textarea><button class="send">Send</button></form>
        <p class="fine">Replies come from AI and can be wrong. Don't share private details.</p></section>`;
      const box = chatRoot.querySelector("textarea");
      box.value = C.draft;
      const grow = () => { box.style.height = "44px"; box.style.height = Math.min(120, box.scrollHeight + 2) + "px"; };
      box.oninput = () => { C.draft = box.value; grow(); sendState(); };
      // isComposing: Enter that only finishes a word in a Bangla keyboard must not send
      box.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); say(box.value); } };
      chatRoot.querySelector("form").onsubmit = (e) => { e.preventDefault(); say(box.value); };
      chatRoot.querySelector(".close").onclick = () => setOpen(false);
      chatRoot.querySelector(".new").onclick = () => { C.run += 1; Object.assign(C, { msgs: [], error: "", busy: false }); keep.set([]); paintLog(); box.focus(); };
      chatRoot.querySelector(".panel").onkeydown = (e) => { if (e.key === "Escape") setOpen(false); };
      chatRoot.querySelector(".log").onclick = (e) => {
        const b = e.target.closest("button");
        if (!b) return;
        if (b.dataset.t) open(b.dataset.t, "try");
        else if (b.dataset.p) {
          const ev = new CustomEvent("darzi:product", { detail: { itemId: b.dataset.p }, cancelable: true });
          if (window.dispatchEvent(ev)) open(b.dataset.p, "try");
          else if (matchMedia("(max-width: 520px)").matches) setOpen(false);       // show the page behind the chat
        } else if (b.dataset.s) say(b.dataset.s);
        else if (b.dataset.again !== undefined) send();
      };
    }
    paintLog();
  }
  const sendState = () => { chatRoot.querySelector(".send").disabled = C.busy || !C.draft.trim(); };
  function paintLog() {
    const log = chatRoot.querySelector(".log");
    if (!log) return;
    const inLog = log.contains(chatRoot.getRootNode().activeElement);
    log.innerHTML = `<div class="m a">${esc(HELLO)}</div>
      ${C.msgs.length ? "" : `<div class="starts">${STARTS.map((s) => `<button type="button" data-s="${esc(s)}">${esc(s)}</button>`).join("")}</div>`}
      ${C.msgs.map(messageHTML).join("")}
      ${C.busy ? `<div class="m a dots" role="status" aria-label="Darzi is writing"><i></i><i></i><i></i></div>` : ""}
      ${C.error ? `<div class="m a err" role="alert">${esc(C.error)}<button type="button" class="t" data-again>Try again</button></div>` : ""}`;
    // Show the start of a long answer, not only its end
    const users = log.querySelectorAll(".m.u"), last = users[users.length - 1];
    log.scrollTop = last && !C.busy && !C.error ? Math.min(log.scrollHeight, last.offsetTop - log.offsetTop - 12) : log.scrollHeight;
    if (inLog) chatRoot.querySelector(".panel").focus({ preventScroll: true });     // the button that was pressed is gone now
    sendState();
  }
  function say(text) {
    text = text.trim();
    if (!text || C.busy) return;
    C.msgs.push({ role: "user", text });
    C.draft = "";
    const box = chatRoot.querySelector("textarea");
    box.value = ""; box.style.height = "44px";
    send();
  }
  async function send() {
    const run = ++C.run;
    Object.assign(C, { busy: true, error: "" }); keep.set(C.msgs); paintLog();
    const m = store.get("size", {}), inch = (v) => { const n = parseFloat(v); return Number.isFinite(n) ? +(m.unit === "cm" ? n / 2.54 : n).toFixed(1) : null; };
    try {
      const r = await api("POST", "/api/shop/chat", {
        messages: C.msgs.slice(-20).map((x) => ({ role: x.role, text: x.text.slice(0, 2000), products: (x.items || []).map((p) => p.id) })),
        item_id: window.Darzi.item || null, chest: inch(m.chest), waist: inch(m.waist) });
      if (run !== C.run) return;                      // a new chat was started meanwhile
      C.msgs.push({ role: "assistant", text: r.reply, size: r.size, notice: r.notice,
        items: r.products.map(({ id, name, price, thumb_url }) => ({ id, name, price, thumb_url })) });
      if (r.size?.size && r.size.item_id) window.dispatchEvent(new CustomEvent("darzi:size", { detail: { itemId: r.size.item_id, size: r.size.size } }));
    } catch (e) {
      if (run !== C.run) return;
      C.error = e.message;
    }
    C.busy = false; keep.set(C.msgs);
    if (C.open) paintLog();
  }

  window.Darzi = { open, item: null, chat: () => chatRoot && setOpen(true) };
  if (CHAT) { if (document.body) buildChat(); else document.addEventListener("DOMContentLoaded", buildChat); }
})();
