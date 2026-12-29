// Studio: pick yourself, pick clothing, try it on, see the result in the mirror.
import { api } from "../api.js";
import {
  html, render, icon, toast, showError, pickFile, takePhoto, cameraAvailable, debounce, estimate,
  CATEGORY_LABEL, PHOTO_TYPE_LABEL,
} from "../ui.js";
import { stageHTML, bindStage, newViewState } from "../viewer.js";
import { refreshHealth, perVersionSeconds, state } from "../store.js";

const DEFAULT_OPTIONS = { versions: 2, color_fix: true, face_restore: true, upscale: true,
                          guidance: "1.5", steps: "30", seed: "", masked_mode: false };
// Remembered while the app is open, so leaving the studio and coming back keeps your choices
const memory = { personId: null, itemId: null, jobId: null, options: loadOptions() };

function loadOptions() {
  try {
    const saved = JSON.parse(localStorage.getItem("studio-options") || "{}");
    return { ...DEFAULT_OPTIONS, ...saved, seed: "" };
  } catch { return { ...DEFAULT_OPTIONS }; }
}
function saveOptions(o) {
  try { const { seed, ...rest } = o; localStorage.setItem("studio-options", JSON.stringify(rest)); } catch { /* private mode */ }
}

export async function mount(view, { params, isCurrent }) {
  const [people, items, recent] = await Promise.all([api.people(), api.catalogue(), api.history({ limit: 10 }), state.health || refreshHealth()]);
  if (!isCurrent()) return;

  const st = {
    people, items,
    personId: params.person || memory.personId,
    garment: null,                 // {kind: "item", id} | {kind: "file", file, url, category, photoType}
    filter: { cat: "", q: "" },
    options: memory.options,
    job: null, vs: newViewState(), busy: false,
  };
  if (!st.people.some((p) => p.id === st.personId)) st.personId = st.people[0] ? st.people[0].id : null;
  const itemId = params.item || memory.itemId;
  if (itemId && st.items.some((i) => i.id === itemId)) st.garment = { kind: "item", id: itemId };

  // Show the try-on you were looking at, or one that's still running
  const active = recent.items.find((j) => j.status === "queued" || j.status === "running");
  if (memory.jobId) {
    try { st.job = await api.job(memory.jobId); } catch { memory.jobId = null; }
  }
  if (active && (!st.job || st.job.status === "done" || st.job.status === "error") && active.id !== (st.job && st.job.id)) {
    if (!st.job || new Date(active.created_at) > new Date(st.job.created_at)) st.job = active;
  }
  if (!isCurrent()) return;

  let timer = null;
  const urls = [];
  const remember = () => {
    memory.personId = st.personId;
    memory.itemId = st.garment && st.garment.kind === "item" ? st.garment.id : null;
    memory.jobId = st.job ? st.job.id : null;
  };

  render(view, html`
    <div class="page-head"><div>
      <h1 class="display">Studio</h1>
      <p class="lede">Choose a photo of yourself and a piece of clothing, then press Try it on.</p>
    </div></div>
    <div class="studio">
      <div class="steps">
        <section class="step" id="you" aria-labelledby="you-h"></section>
        <section class="step" id="garment" aria-labelledby="garment-h"></section>
        <section class="step" id="options" aria-labelledby="options-h"></section>
        <div class="go" id="go"></div>
      </div>
      <div class="stage" id="stage" aria-label="Fitting mirror"></div>
    </div>`);
  const $ = (id) => view.querySelector(`#${id}`);

  // ---------- 1. you ----------
  function renderYou() {
    const cam = cameraAvailable();
    render($("you"), html`
      <div class="step-head"><span class="step-num">1</span><h2 id="you-h">You</h2>
        <div class="step-tools">
          <button type="button" class="btn sm" data-upload ${st.busy ? "disabled" : ""}>${icon("upload")} Upload</button>
          ${cam ? html`<button type="button" class="btn sm" data-camera ${st.busy ? "disabled" : ""}>${icon("camera")} Camera</button>` : ""}
        </div></div>
      ${st.people.length ? html`
        <div class="picker picker-scroll" role="group" aria-label="Saved photos">${st.people.map((p) => html`
          <button type="button" class="pick" aria-pressed="${String(p.id === st.personId)}" data-person="${p.id}"
            aria-label="${p.name || "Saved photo"}"><img src="${p.thumb_url}" alt="" loading="lazy"></button>`)}
        </div>
        <p class="hint" style="margin-top:10px">Best results: daylight, phone at chest height, body visible down to the knees.</p>`
      : html`<p class="hint">Add a photo of yourself to begin. Stand straight, face the camera in good light, and show your body down to the knees.</p>`}`);
    $("you").querySelectorAll("[data-person]").forEach((b) => b.addEventListener("click", () => {
      st.personId = b.dataset.person; remember(); renderYou(); renderGo(); renderStage();
    }));
    const upload = $("you").querySelector("[data-upload]");
    if (upload) upload.addEventListener("click", async () => {
      const f = await pickFile();
      if (f) addPerson(f, f.name);
    });
    const camera = $("you").querySelector("[data-camera]");
    if (camera) camera.addEventListener("click", async () => {
      const blob = await takePhoto();
      if (blob) addPerson(blob, "camera.jpg");
    });
  }
  async function addPerson(blob, filename) {
    st.busy = true; renderYou();
    try {
      const p = await api.addPerson(blob, "", filename);
      st.people.unshift(p); st.personId = p.id; remember();
      toast("Photo saved");
    } catch (e) { showError(e); }
    st.busy = false; renderYou(); renderGo(); renderStage();
  }

  // ---------- 2. clothing ----------
  const CHIPS = [["", "All"], ["tops", "Tops"], ["bottoms", "Bottoms"], ["one-pieces", "Full sets"]];
  function renderGarment() {
    const g = st.garment;
    render($("garment"), html`
      <div class="step-head"><span class="step-num">2</span><h2 id="garment-h">Clothing</h2>
        <div class="step-tools"><button type="button" class="btn sm" data-oneoff>${icon("upload")} Use a photo</button></div></div>
      ${st.items.length ? html`
        <div class="picker-tools">
          <div class="chips" role="group" aria-label="Filter by type">${CHIPS.map(([v, l]) =>
            html`<button type="button" class="chip" aria-pressed="${String(st.filter.cat === v)}" data-cat="${v}">${l}</button>`)}</div>
          <input class="input" type="search" placeholder="Search" aria-label="Search the catalogue" value="${st.filter.q}" data-q>
        </div>
        <div id="garment-grid"></div>`
      : html`<p class="hint">Your catalogue is empty. Add the shop's clothes in <a href="#/catalogue">Catalogue</a>, or use a photo of any piece of clothing.</p>`}
      ${g && g.kind === "file" ? html`
        <div class="oneoff">
          <img src="${g.url}" alt="Your clothing photo">
          <div class="field-row">
            <label class="field"><span>What is it?</span>
              <select class="select" data-oneoff-cat>${Object.entries(CATEGORY_LABEL).map(([v, l]) =>
                html`<option value="${v}" ${g.category === v ? "selected" : ""}>${l}</option>`)}</select></label>
            <label class="field"><span>The photo shows</span>
              <select class="select" data-oneoff-type>${Object.entries(PHOTO_TYPE_LABEL).map(([v, l]) =>
                html`<option value="${v}" ${g.photoType === v ? "selected" : ""}>${l}</option>`)}</select></label>
            <button type="button" class="text-link" data-oneoff-remove style="justify-self:start">Remove this photo</button>
          </div>
        </div>` : ""}`);
    renderGarmentGrid();
    const sec = $("garment");
    sec.querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => {
      st.filter.cat = b.dataset.cat;
      sec.querySelectorAll("[data-cat]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      renderGarmentGrid();
    }));
    const q = sec.querySelector("[data-q]");
    if (q) q.addEventListener("input", debounce(() => { st.filter.q = q.value.trim().toLowerCase(); renderGarmentGrid(); }, 150));
    sec.querySelector("[data-oneoff]").addEventListener("click", async () => {
      const f = await pickFile();
      if (!f) return;
      if (!f.type.startsWith("image/")) { toast("That file isn't an image. Use a JPG, PNG or WEBP photo.", "error"); return; }
      const url = URL.createObjectURL(f); urls.push(url);
      st.garment = { kind: "file", file: f, url, category: "tops", photoType: "model" };
      remember(); renderGarment(); renderGo(); renderStage();
    });
    const cat = sec.querySelector("[data-oneoff-cat]");
    if (cat) cat.addEventListener("change", () => { st.garment.category = cat.value; renderGo(); });
    const typ = sec.querySelector("[data-oneoff-type]");
    if (typ) typ.addEventListener("change", () => { st.garment.photoType = typ.value; });
    const rm = sec.querySelector("[data-oneoff-remove]");
    if (rm) rm.addEventListener("click", () => { st.garment = null; remember(); renderGarment(); renderGo(); renderStage(); });
  }
  function renderGarmentGrid() {
    const grid = view.querySelector("#garment-grid");
    if (!grid) return;
    const list = st.items.filter((i) => (!st.filter.cat || i.category === st.filter.cat) &&
      (!st.filter.q || `${i.name} ${i.description}`.toLowerCase().includes(st.filter.q)));
    const selected = st.garment && st.garment.kind === "item" ? st.garment.id : null;
    render(grid, list.length ? html`<div class="picker picker-scroll" role="group" aria-label="Catalogue">${list.map((i) => html`
        <button type="button" class="pick garment" aria-pressed="${String(i.id === selected)}" data-item="${i.id}" aria-label="${i.name}">
          <img src="${i.thumb_url}" alt="" loading="lazy"><span class="pick-label">${i.name}</span></button>`)}</div>`
      : html`<p class="hint">Nothing matches. Try another type or search.</p>`);
    grid.querySelectorAll("[data-item]").forEach((b) => b.addEventListener("click", () => {
      st.garment = { kind: "item", id: b.dataset.item }; remember();
      renderGarment(); renderGo(); renderStage();
    }));
  }

  // ---------- 3. settings ----------
  function renderOptions() {
    const o = st.options;
    const per = perVersionSeconds();
    const gemini = !!state.health && state.health.provider === "gemini";      // it has none of FASHN's settings
    render($("options"), html`
      <div class="step-head"><span class="step-num">3</span><h2 id="options-h">Settings</h2></div>
      <div class="option-row">
        <div><b>Versions</b><small>${gemini ? "Each one is a paid picture." : `Each takes ${estimate(per)}. Pick the best one.`}</small></div>
        <div class="seg" role="radiogroup" aria-label="Number of versions">${[1, 2, 3, 4].map((n) => html`
          <label><input type="radio" name="versions" value="${n}" ${o.versions === n ? "checked" : ""}><span>${n}</span></label>`)}</div>
      </div>
      ${gemini ? "" : html`${[["color_fix", "Match the product colours", "Shifts the garment to the colours in the clothing photo."],
         ["face_restore", "Keep my real face", "Puts your own face back after the clothes are drawn."],
         ["upscale", "Sharper result", "Doubles the size and sharpens the details."]].map(([k, t, d]) => html`
        <label class="switch"><input type="checkbox" data-opt="${k}" ${o[k] ? "checked" : ""}><span class="track"></span>
          <span class="txt"><b>${t}</b><small>${d}</small></span></label>`)}
      <details class="more"><summary>More quality settings</summary>
        <div class="more-grid">
          <label class="field"><span>Follow the garment</span>
            <select class="select" data-opt="guidance">${[["1.5", "Normal"], ["2.0", "Closer"], ["2.5", "Closest"]].map(([v, l]) =>
              html`<option value="${v}" ${o.guidance === v ? "selected" : ""}>${l}</option>`)}</select></label>
          <label class="field"><span>Detail steps</span>
            <select class="select" data-opt="steps">${[["30", "30, standard"], ["40", "40, slower"], ["50", "50, slowest"]].map(([v, l]) =>
              html`<option value="${v}" ${o.steps === v ? "selected" : ""}>${l}</option>`)}</select></label>
          <label class="field"><span>Seed</span>
            <input class="input" inputmode="numeric" placeholder="Random" value="${o.seed}" data-opt="seed"></label>
          <div class="field"><span>Removing old clothes</span>
            <label class="switch" style="padding:2px 0"><input type="checkbox" data-opt="masked_mode" ${o.masked_mode ? "checked" : ""}><span class="track"></span>
              <span class="txt"><b>Masked mode</b><small>Try it if bits of your old outfit show through.</small></span></label></div>
        </div>
        <p class="hint" style="margin-top:10px">The seed decides the random starting point. The same seed with the same photos gives the same result.</p>
      </details>`}`);
    const sec = $("options");
    sec.querySelectorAll('input[name="versions"]').forEach((r) => r.addEventListener("change", () => {
      o.versions = Number(r.value); saveOptions(o); renderGo();
    }));
    sec.querySelectorAll("[data-opt]").forEach((el) => el.addEventListener("change", () => {
      const k = el.dataset.opt;
      o[k] = el.type === "checkbox" ? el.checked : el.value.trim();
      saveOptions(o);
    }));
  }

  // ---------- try it on ----------
  function missing() {
    if (!st.personId) return "Choose or add a photo of yourself";
    if (!st.garment) return "Choose a piece of clothing";
    return null;
  }
  function renderGo() {
    const need = missing();
    const person = st.people.find((p) => p.id === st.personId);
    const item = st.garment && st.garment.kind === "item" ? st.items.find((i) => i.id === st.garment.id) : null;
    const running = st.job && (st.job.status === "queued" || st.job.status === "running");
    const total = perVersionSeconds() * st.options.versions + 15;
    let summary = need;
    if (!need) {
      const what = item ? item.name : `your ${CATEGORY_LABEL[st.garment.category].toLowerCase()} photo`;
      summary = `${person && person.name ? person.name : "Your photo"} in ${what}, ${st.options.versions} version${st.options.versions > 1 ? "s" : ""}`;
      if (running) summary += ". It will start after the one in progress.";
    }
    render($("go"), html`<p class="summary">${summary}</p>
      <button type="button" class="btn cta" data-go ${need || st.submitting ? "disabled" : ""}>
        ${st.submitting ? html`<span class="spinner"></span> Starting` : html`Try it on <span class="cta-note">${estimate(total)}</span>`}
      </button>`);
    $("go").querySelector("[data-go]").addEventListener("click", submit);
  }
  async function submit() {
    if (missing() || st.submitting) return;
    const o = st.options;
    if (o.seed && !/^\d+$/.test(o.seed)) { toast("The seed must be a whole number, or empty for random.", "error"); return; }
    const form = new FormData();
    form.append("person_id", st.personId);
    if (st.garment.kind === "item") form.append("item_id", st.garment.id);
    else {
      form.append("garment", st.garment.file, st.garment.file.name || "garment.jpg");
      form.append("category", st.garment.category);
      form.append("photo_type", st.garment.photoType);
    }
    form.append("versions", String(o.versions));
    form.append("guidance", o.guidance);
    form.append("steps", o.steps);
    form.append("seed", o.seed || "");
    for (const k of ["color_fix", "face_restore", "upscale", "masked_mode"]) form.append(k, String(!!o[k]));
    st.submitting = true; renderGo();
    try {
      setJob(await api.startTryOn(form));
      refreshHealth();
      if (window.matchMedia("(max-width: 920px)").matches) $("stage").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) { showError(e); }
    st.submitting = false; renderGo();
  }

  // ---------- the mirror ----------
  function setJob(job) {
    const changed = !st.job || st.job.id !== job.id;
    st.job = job;
    if (changed) { st.vs = newViewState(); st.polled = false; }
    remember(); renderStage(); renderGo(); schedule();
  }
  function schedule() {
    clearTimeout(timer);
    if (st.job && (st.job.status === "queued" || st.job.status === "running")) timer = setTimeout(poll, st.polled ? 1500 : 500);
  }
  async function poll() {
    if (!st.job) return;
    st.polled = true;
    try {
      const before = st.job.status;
      const job = await api.job(st.job.id);
      if (!isCurrent()) return;
      st.job = job;
      if (before !== job.status && job.status === "done") { toast("Your try-on is ready"); refreshHealth(); renderOptions(); }
      if (before !== job.status && job.status === "error") refreshHealth();
      renderStage(); renderGo();
    } catch (e) {
      if (e.status === 404) { st.job = null; remember(); renderStage(); renderGo(); return; }
    }
    schedule();
  }
  function renderStage() {
    const stage = $("stage");
    if (st.job) {
      render(stage, stageHTML(st.job, st.vs, { perVersion: perVersionSeconds(), showOpenLink: true }));
      bindStage(stage, st.job, st.vs, {
        rerender: renderStage,
        onAgain: async (btn) => {
          btn.disabled = true;
          try {
            setJob(await api.again(st.job.id, { versions: st.job.options.versions }));
            toast("Making new versions");
          } catch (e) { showError(e); btn.disabled = false; }
        },
        onFavorite: async () => {
          try { st.job = await api.favorite(st.job.id, !st.job.favorite); renderStage(); } catch (e) { showError(e); }
        },
      });
      return;
    }
    const person = st.people.find((p) => p.id === st.personId);
    const item = st.garment && st.garment.kind === "item" ? st.items.find((i) => i.id === st.garment.id) : null;
    const gUrl = item ? item.thumb_url : st.garment && st.garment.kind === "file" ? st.garment.url : null;
    render(stage, html`<div class="mirror"><div class="mirror-glass">
      ${person ? html`<img src="${person.image_url}" alt="Your photo">` : html`<div class="mirror-empty">
        <p class="display">Your fitting mirror</p><p>Your try-on appears here.</p></div>`}
      ${gUrl ? html`<div class="garment-chip"><img src="${gUrl}" alt="The clothing you chose"></div>` : ""}
    </div></div>`);
  }

  renderYou(); renderGarment(); renderOptions(); renderGo(); renderStage(); schedule();
  remember();
  return () => { clearTimeout(timer); urls.forEach((u) => URL.revokeObjectURL(u)); };
}
