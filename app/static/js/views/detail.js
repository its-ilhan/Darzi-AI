// One try-on: all versions, what went in, the settings used.
import { api } from "../api.js";
import { html, render, icon, toast, showError, confirmDialog, duration, CATEGORY_LABEL, PHOTO_TYPE_LABEL } from "../ui.js";
import { stageHTML, bindStage, newViewState } from "../viewer.js";
import { refreshHealth, perVersionSeconds } from "../store.js";

const GUIDANCE = { 1.5: "Normal", 2: "Closer", 2.5: "Closest" };
const yesNo = (v) => (v ? "On" : "Off");

export async function mount(view, { id, isCurrent }) {
  let job;
  try {
    job = await api.job(id);
  } catch (e) {
    if (!isCurrent()) return;
    render(view, html`<a class="back" href="#/history">${icon("back")} History</a>
      <div class="empty"><p class="display">This try-on isn't here</p><p>It may have been deleted.</p>
      <a class="btn primary" href="#/history">Back to History</a></div>`);
    return;
  }
  if (!isCurrent()) return;
  const vs = newViewState();
  let timer = null;

  render(view, html`<a class="back" href="#/history">${icon("back")} History</a>
    <div class="page-head"><div><h1 class="display">${job.garment.item_name || "Your clothing photo"}</h1>
      <p class="lede" id="lede"></p></div></div>
    <div class="detail"><div class="stage" id="stage"></div><aside class="facts" id="facts"></aside></div>`);

  function paint() {
    const created = new Date(job.created_at);
    view.querySelector("#lede").textContent = `Made ${created.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`;
    const stage = view.querySelector("#stage");
    render(stage, stageHTML(job, vs, { perVersion: perVersionSeconds() }));
    bindStage(stage, job, vs, {
      rerender: paint,
      onAgain: async (btn) => {
        btn.disabled = true;
        try {
          const next = await api.again(job.id, { versions: job.options.versions });
          toast("Making new versions");
          refreshHealth();
          location.hash = `#/tryon/${next.id}`;
        } catch (e) { showError(e); btn.disabled = false; }
      },
      onFavorite: async () => {
        try { job = await api.favorite(job.id, !job.favorite); paint(); } catch (e) { showError(e); }
      },
    });

    const o = job.options || {};
    const busy = job.status === "queued" || job.status === "running";
    render(view.querySelector("#facts"), html`
      <div><h2 style="margin-bottom:12px">What went in</h2>
        <div class="inputs-pair">
          <figure><a class="tile-img cover" href="${job.person.image_url}" target="_blank" rel="noopener"><img src="${job.person.thumb_url}" alt="Your photo"></a>
            <figcaption>Your photo</figcaption></figure>
          <figure><a class="tile-img" href="${job.garment.image_url}" target="_blank" rel="noopener"><img src="${job.garment.thumb_url}" alt="The clothing"></a>
            <figcaption>${job.garment.item_name || "Clothing photo"}</figcaption></figure>
        </div></div>
      <div><h2 style="margin-bottom:12px">Settings</h2>
        <dl class="kv">
          <dt>Type</dt><dd>${CATEGORY_LABEL[job.category] || job.category}</dd>
          <dt>Photo shows</dt><dd>${PHOTO_TYPE_LABEL[job.photo_type] || job.photo_type}</dd>
          <dt>Versions</dt><dd>${o.versions}</dd>
          ${job.provider === "gemini" ? "" : html`<dt>Colour match</dt><dd>${yesNo(o.color_fix)}</dd>
          <dt>Real face</dt><dd>${yesNo(o.face_restore)}</dd>
          <dt>Sharper result</dt><dd>${yesNo(o.upscale)}</dd>
          <dt>Follow the garment</dt><dd>${GUIDANCE[o.guidance] || o.guidance}</dd>
          <dt>Detail steps</dt><dd>${o.steps}</dd>
          <dt>Masked mode</dt><dd>${yesNo(o.masked_mode)}</dd>
          <dt>Seed</dt><dd>${job.seed ?? o.seed ?? "Random"}</dd>`}
        </dl></div>
      ${job.status === "done" ? html`<div><h2 style="margin-bottom:12px">Run</h2><dl class="kv">
          <dt>Model</dt><dd>${job.model || ""}</dd>
          ${job.precision && job.precision !== "none" ? html`<dt>Precision</dt><dd>${job.precision}</dd>` : ""}
          <dt>Generating</dt><dd>${duration(job.gen_seconds)}</dd>
          <dt>Total</dt><dd>${duration(job.total_seconds)}</dd>
        </dl></div>` : ""}
      <div><button type="button" class="btn danger" data-delete ${busy && job.status === "running" ? "disabled" : ""}>
        ${icon("trash")} ${job.status === "queued" ? "Cancel this try-on" : "Delete this try-on"}</button>
        ${job.status === "running" ? html`<p class="hint" style="margin-top:8px">It can be deleted once it finishes.</p>` : ""}</div>`);
    const del = view.querySelector("[data-delete]");
    del.addEventListener("click", async () => {
      const cancel = job.status === "queued";
      const { ok } = await confirmDialog({
        title: cancel ? "Cancel this try-on?" : "Delete this try-on?",
        message: cancel ? "It hasn't started yet, so nothing is lost." : "Its results and the copies of its photos will be deleted.",
        confirm: cancel ? "Cancel try-on" : "Delete try-on",
      });
      if (!ok) return;
      try {
        await api.deleteJob(job.id);
        toast(cancel ? "Try-on cancelled" : "Try-on deleted");
        refreshHealth();
        location.hash = "#/history";
      } catch (e) { showError(e); }
    });
    schedule();
  }

  function schedule() {
    clearTimeout(timer);
    if (job.status === "queued" || job.status === "running") {
      timer = setTimeout(async () => {
        try {
          const before = job.status;
          job = await api.job(job.id);
          if (!isCurrent()) return;
          if (before !== job.status && job.status === "done") { toast("Your try-on is ready"); refreshHealth(); }
          paint();
        } catch { schedule(); }
      }, 1500);
    }
  }

  paint();
  return () => clearTimeout(timer);
}
