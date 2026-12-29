// History: every try-on, newest first.
import { api } from "../api.js";
import { html, render, icon, timeAgo } from "../ui.js";
import { refreshHealth } from "../store.js";

const PAGE = 24;
const FILTERS = [["all", "All"], ["favorite", "Saved"], ["error", "Didn't work"]];
let lastFilter = "all";

export async function mount(view, { isCurrent }) {
  const st = { filter: lastFilter, items: [], total: 0 };
  let timer = null;

  const params = () => ({
    limit: Math.max(PAGE, st.items.length || PAGE), offset: 0,
    favorite: st.filter === "favorite" ? "true" : "", status: st.filter === "error" ? "error" : "",
  });
  async function load() {
    const res = await api.history(params());
    st.items = res.items; st.total = res.total;
  }
  await load();
  if (!isCurrent()) return;

  render(view, html`
    <div class="page-head"><div><h1 class="display">History</h1>
      <p class="lede">Try-ons made here in the studio. Open one to see all its versions and settings.</p></div></div>
    <div id="insights"></div>
    <div class="toolbar-row"><div class="chips" role="group" aria-label="Show">${FILTERS.map(([v, l]) =>
      html`<button type="button" class="chip" aria-pressed="${String(st.filter === v)}" data-f="${v}">${l}</button>`)}</div>
      <span class="muted small" id="count"></span></div>
    <div id="hist"></div>`);
  view.querySelectorAll("[data-f]").forEach((b) => b.addEventListener("click", async () => {
    st.filter = lastFilter = b.dataset.f;
    view.querySelectorAll("[data-f]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    st.items = [];
    await load();
    paint();
  }));

  api.insights().then((n) => {
    if (!isCurrent()) return;
    render(view.querySelector("#insights"), html`<div class="insights"><div><span class="big">${n.tryons}</span><b>try-on${n.tryons === 1 ? "" : "s"} by shoppers</b> in the last ${n.days} days</div>
      ${n.top.length ? html`<ol aria-label="Tried on the most">${n.top.map((t) => html`<li>${t.name} <b>${t.tryons}</b></li>`)}</ol>` : html`<span class="muted">Their photos stay private. Only the numbers show up here.</span>`}</div>`);
  }).catch(() => { /* the page works without it */ });

  function card(j) {
    const done = j.status === "done";
    const img = done ? j.thumb_url : j.person.thumb_url;
    const tag = j.status === "error" ? html`<span class="status-tag error">Didn't work</span>`
      : j.status === "running" ? html`<span class="status-tag running">In progress</span>`
      : j.status === "queued" ? html`<span class="status-tag">Waiting</span>` : "";
    const n = (j.results || []).length || (j.options && j.options.versions) || 1;
    return html`<article class="tile">
      <a class="tile-img cover" href="#/tryon/${j.id}" aria-label="Open try-on of ${j.garment.item_name || "your clothing photo"}">
        <img src="${img}" alt="" loading="lazy">${tag}
        ${j.favorite ? html`<span class="fav-mark" title="Saved">${icon("starFill")}</span>` : ""}</a>
      <div class="tile-body"><div style="min-width:0">
        <h3 title="${j.garment.item_name || "Your clothing photo"}">${j.garment.item_name || "Your clothing photo"}</h3>
        <p>${timeAgo(j.created_at)}, ${n} version${n > 1 ? "s" : ""}</p></div></div>
    </article>`;
  }

  function paint() {
    const box = view.querySelector("#hist");
    view.querySelector("#count").textContent = st.total ? `${st.total} try-on${st.total > 1 ? "s" : ""}` : "";
    if (!st.items.length) {
      const msg = st.filter === "favorite" ? ["Nothing saved yet", "Press Save on a result you like and it appears here."]
        : st.filter === "error" ? ["No failed try-ons", "Every try-on so far has worked."]
        : ["No try-ons yet", "Head to the studio, choose a photo and a piece of clothing, and press Try it on."];
      render(box, html`<div class="empty"><p class="display">${msg[0]}</p><p>${msg[1]}</p>
        ${st.filter === "all" ? html`<a class="btn primary" href="#/studio">Go to the studio</a>` : ""}</div>`);
    } else {
      render(box, html`<div class="grid">${st.items.map(card)}</div>
        ${st.items.length < st.total ? html`<div class="more-row"><button type="button" class="btn" data-more>Show more</button></div>` : ""}`);
      const more = box.querySelector("[data-more]");
      if (more) more.addEventListener("click", async () => {
        more.disabled = true;
        const res = await api.history({ ...params(), limit: PAGE, offset: st.items.length });
        st.items = st.items.concat(res.items); st.total = res.total;
        paint();
      });
    }
    schedule();
  }

  // Keep cards up to date while something is still running
  function schedule() {
    clearTimeout(timer);
    if (st.items.some((j) => j.status === "queued" || j.status === "running")) {
      timer = setTimeout(async () => {
        try {
          await load();
          if (!isCurrent()) return;
          if (!st.items.some((j) => j.status === "queued" || j.status === "running")) refreshHealth();
          paint();
        } catch { schedule(); }
      }, 3000);
    }
  }

  paint();
  return () => clearTimeout(timer);
}
