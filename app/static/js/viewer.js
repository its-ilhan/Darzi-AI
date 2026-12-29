// The mirror: shows a try-on while it runs, its results when done, or what went wrong.
import { html, icon, duration, estimate, CATEGORY_LABEL } from "./ui.js";

const STAGES = [
  ["uploading", "Sending"],
  ["waiting", "In line"],
  ["generating", "Dressing you"],
  ["downloading", "Finishing"],
];
const STAGE_INDEX = { queued: -1, starting: 0, uploading: 0, waiting: 1, generating: 2, downloading: 3, done: 4 };

export function newViewState() {
  return { version: 0, colorFix: true, compare: false, pos: 50 };
}

function seconds(fromIso) {
  return fromIso ? (Date.now() - new Date(fromIso).getTime()) / 1000 : 0;
}

export function progressHTML(job, perVersion) {
  const startingNow = job.status === "queued" && !job.queue_position;
  const idx = startingNow ? 0 : (STAGE_INDEX[job.stage] ?? 0);
  const versions = (job.options && job.options.versions) || 1;
  const total = perVersion ? perVersion * versions + 15 : null;
  const elapsed = seconds(job.started_at || job.created_at);
  let timing = duration(elapsed);
  if (job.status === "queued" && job.queue_position) {
    timing = `${job.queue_position} ahead of it`;
  } else if (total) {
    const left = total - elapsed;
    timing = left > 20 ? `${duration(elapsed)} so far, ${estimate(left)} left` : `${duration(elapsed)} so far, almost done`;
  }
  const title = startingNow ? "Starting" : job.status === "queued" ? "Waiting for its turn" : (job.message || "Working");
  return html`<div class="progress" aria-live="polite">
    <div class="progress-title"><b>${title}</b><span>${timing}</span></div>
    <div class="stitches">${STAGES.map(([, label], i) =>
      html`<div class="stitch ${i < idx ? "done" : i === idx ? "active" : ""}"><i></i><small>${label}</small></div>`)}</div>
    <p class="hint">You can keep browsing. The try-on carries on and also appears in History.</p>
  </div>`;
}

function mirror(inner, { dim = false } = {}) {
  return html`<div class="mirror"><div class="mirror-glass ${dim ? "dim" : ""}">${inner}</div></div>`;
}

export function stageHTML(job, vs, { perVersion = null, showOpenLink = false } = {}) {
  if (job.status === "queued" || job.status === "running") {
    return html`${mirror(html`<img src="${job.person.image_url}" alt="Your photo">
        <div class="garment-chip"><img src="${job.garment.thumb_url}" alt="The clothing"></div>`, { dim: true })}
      ${progressHTML(job, perVersion)}`;
  }
  if (job.status === "error") {
    return html`${mirror(html`<img src="${job.person.image_url}" alt="Your photo">
        <div class="garment-chip"><img src="${job.garment.thumb_url}" alt="The clothing"></div>`, { dim: true })}
      <div class="stage-panel"><div class="alert">${icon("alert")}<div>
        <b>This try-on didn't work</b>${job.error || "Something went wrong."}
        <div class="actions">
          <button class="btn sm primary" data-act="again">${icon("refresh")} Try again</button>
          ${/key|link|reach|Settings/i.test(job.error || "") ? html`<a class="btn sm" href="#/settings">Check settings</a>` : ""}
        </div></div></div></div>`;
  }

  const results = job.results || [];
  const v = Math.min(vs.version, results.length - 1);
  const r = results[v];
  const usePlain = !vs.colorFix && r.plain_url;
  const src = usePlain ? r.plain_url : r.image_url;
  const label = `${job.garment.item_name || "Your clothing"}, version ${v + 1}`;
  const inner = vs.compare
    ? html`<div class="compare" style="--pos:${vs.pos}%">
        <img class="after" src="${src}" alt="${label}">
        <img class="before" src="${job.person.image_url}" alt="Your original photo">
        <div class="handle"></div>
        <span class="compare-tag l">Before</span><span class="compare-tag r">After</span>
        <input type="range" min="0" max="100" value="${vs.pos}" aria-label="Slide to compare before and after" data-act="slide">
      </div>`
    : html`<img src="${src}" alt="${label}">`;
  const fileName = `tryon-${(job.garment.item_name || "clothing").replace(/[^a-z0-9]+/gi, "-").toLowerCase()}-v${v + 1}.jpg`;
  return html`${mirror(inner)}
    <div class="stage-panel">
      ${results.length > 1 ? html`<div class="versions" role="group" aria-label="Versions">${results.map((x, i) =>
        html`<button type="button" aria-pressed="${String(i === v)}" data-act="version" data-i="${i}" aria-label="Version ${i + 1}">
          <img src="${x.image_url}" alt=""></button>`)}</div>` : ""}
      <div class="toolbar">
        <button type="button" class="btn sm ${vs.compare ? "is-on" : ""}" data-act="compare" aria-pressed="${String(vs.compare)}">${icon("compare")} Before and after</button>
        ${r.plain_url ? html`<button type="button" class="btn sm ${vs.colorFix ? "is-on" : ""}" data-act="colour" aria-pressed="${String(vs.colorFix)}"
            title="Shifts the garment to the product photo's colours">${icon("palette")} Colour match ${vs.colorFix ? "on" : "off"}</button>` : ""}
        <a class="btn sm" href="${src}" download="${fileName}">${icon("download")} Download</a>
        <button type="button" class="btn sm ${job.favorite ? "is-on" : ""}" data-act="favorite" aria-pressed="${String(!!job.favorite)}">
          ${icon(job.favorite ? "starFill" : "star")} ${job.favorite ? "Saved" : "Save"}</button>
        <button type="button" class="btn sm" data-act="again">${icon("refresh")} Make more versions</button>
        ${showOpenLink ? html`<a class="btn sm ghost" href="#/tryon/${job.id}">${icon("open")} Details</a>` : ""}
      </div>
      <p class="meta-line">${CATEGORY_LABEL[job.category] || job.category}, ${results.length} version${results.length > 1 ? "s" : ""}${job.gen_seconds ? html`, made in ${duration(job.gen_seconds)}` : ""}</p>
      ${job.notes && job.notes.length ? html`<p class="notes">${job.notes.join(". ")}</p>` : ""}
    </div>`;
}

// Wire up the buttons inside a rendered stage.
export function bindStage(root, job, vs, { rerender, onAgain, onFavorite }) {
  root.querySelectorAll("[data-act]").forEach((el) => {
    const act = el.dataset.act;
    if (act === "slide") {
      el.addEventListener("input", () => {
        vs.pos = Number(el.value);
        el.closest(".compare").style.setProperty("--pos", `${vs.pos}%`);
      });
      return;
    }
    el.addEventListener("click", () => {
      if (act === "version") { vs.version = Number(el.dataset.i); rerender(); }
      else if (act === "compare") { vs.compare = !vs.compare; rerender(); }
      else if (act === "colour") { vs.colorFix = !vs.colorFix; rerender(); }
      else if (act === "favorite") onFavorite && onFavorite(el);
      else if (act === "again") onAgain && onAgain(el);
    });
  });
}
