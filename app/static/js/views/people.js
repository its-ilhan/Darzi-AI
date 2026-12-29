// People: saved photos of the people trying clothes on.
import { api } from "../api.js";
import { html, render, icon, toast, showError, confirmDialog, pickFile, takePhoto, cameraAvailable, timeAgo } from "../ui.js";
import { refreshHealth } from "../store.js";

export async function mount(view, { isCurrent }) {
  let people = await api.people();
  if (!isCurrent()) return;
  let busy = false;

  function paint() {
    const cam = cameraAvailable();
    render(view, html`
      <div class="page-head">
        <div><h1 class="display">People</h1>
          <p class="lede">Your own photos for trying clothes on here. Photos that shoppers add in the shop stay private and don't appear in the studio.</p></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          ${cam ? html`<button type="button" class="btn" data-camera ${busy ? "disabled" : ""}>${icon("camera")} Take a photo</button>` : ""}
          <button type="button" class="btn primary" data-upload ${busy ? "disabled" : ""}>${icon("upload")} Upload a photo</button>
        </div>
      </div>
      ${people.length ? html`<div class="grid">${people.map((p) => html`
        <article class="tile person-tile">
          <a class="tile-img cover" href="#/studio?person=${p.id}" aria-label="Use this photo in the studio"><img src="${p.thumb_url}" alt="" loading="lazy"></a>
          <div class="tile-body"><div style="min-width:0"><h3>${p.name || "Saved photo"}</h3><p>Added ${timeAgo(p.created_at)}</p></div>
            <div class="tile-actions">
              <a class="btn ghost sm" href="#/studio?person=${p.id}">Use</a>
              <button type="button" class="btn ghost icon sm danger" data-del="${p.id}" aria-label="Delete this photo">${icon("trash")}</button>
            </div></div>
        </article>`)}</div>`
      : html`<div class="empty"><p class="display">No photos yet</p>
          <p>Add a photo of yourself, or of a customer, to try clothes on. Stand straight, facing the camera, in good light, with the body visible down to the knees.</p></div>`}`);
    const up = view.querySelector("[data-upload]");
    up.addEventListener("click", async () => { const f = await pickFile(); if (f) add(f, f.name); });
    const cb = view.querySelector("[data-camera]");
    if (cb) cb.addEventListener("click", async () => { const b = await takePhoto(); if (b) add(b, "camera.jpg"); });
    view.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", () => remove(b.dataset.del)));
  }

  async function add(blob, filename) {
    busy = true; paint();
    try {
      people.unshift(await api.addPerson(blob, "", filename));
      toast("Photo saved");
    } catch (e) { showError(e); }
    busy = false; paint();
  }

  async function remove(id) {
    const { ok, checked } = await confirmDialog({
      title: "Delete this photo?",
      message: "The photo is removed from this laptop. Past try-ons keep their own copy unless you delete them too.",
      confirm: "Delete photo",
      checkbox: "Also delete this person's try-ons",
    });
    if (!ok) return;
    try {
      const res = await api.deletePerson(id, checked);
      people = people.filter((p) => p.id !== id);
      toast(res.tryons_deleted ? `Photo and ${res.tryons_deleted} try-on${res.tryons_deleted > 1 ? "s" : ""} deleted` : "Photo deleted");
      refreshHealth();
      paint();
    } catch (e) { showError(e); }
  }

  paint();
}
