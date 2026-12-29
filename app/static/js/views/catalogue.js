// Catalogue: the shop's clothes.
import { api } from "../api.js";
import {
  html, render, icon, toast, showError, openDialog, confirmDialog, dropzone, debounce, price,
  CATEGORY_LABEL, PHOTO_TYPE_LABEL,
} from "../ui.js";

const CHIPS = [["", "All"], ["tops", "Tops"], ["bottoms", "Bottoms"], ["one-pieces", "Full sets"]];

// "S 36 30, M 38 32" <-> {S: {chest: 36, waist: 30}, M: {chest: 38, waist: 32}}
const chartText = (c) => Object.entries(c || {}).map(([s, r]) => [s, r.chest, r.waist].filter((x) => x !== undefined).join(" ")).join(", ");
function readChart(text) {
  if (!text) return null;
  const chart = {};
  for (const part of text.split(",").map((p) => p.trim()).filter(Boolean)) {
    const m = part.match(/^(\S+)\s+([\d.]+)(?:[\s/]+([\d.]+))?$/);
    if (!m) throw new Error(`Write each size like "M 38 32": name, chest, waist. This part didn't work: ${part}`);
    chart[m[1]] = m[3] ? { chest: Number(m[2]), waist: Number(m[3]) } : { chest: Number(m[2]) };
  }
  return chart;
}

export async function mount(view, { isCurrent }) {
  const [items, garments] = await Promise.all([api.catalogue(), api.garments()]);
  const st = { items, cat: "", q: "" };
  if (!isCurrent()) return;

  render(view, html`
    <div class="page-head">
      <div><h1 class="display">Catalogue</h1>
        <p class="lede">The clothes customers can try on. Clear photos on a plain background work best.</p></div>
      <button type="button" class="btn primary" data-add>${icon("plus")} Add clothes</button>
    </div>
    <div id="cat-body"></div>`);
  view.querySelector("[data-add]").addEventListener("click", () => editItem(null));

  function renderBody() {
    const body = view.querySelector("#cat-body");
    if (!st.items.length) {
      render(body, html`<div class="empty">
        <p class="display">Start your catalogue</p>
        <p>Add a photo of each piece of clothing with its name and type. Customers then pick from these in the studio.</p>
        <button type="button" class="btn primary" data-add2>${icon("plus")} Add clothes</button>
        <p class="hint">Adding a whole folder at once? Run <code>import_catalogue.py</code>, explained in the README.</p>
      </div>`);
      body.querySelector("[data-add2]").addEventListener("click", () => editItem(null));
      return;
    }
    render(body, html`
      <div class="toolbar-row">
        <div class="chips" role="group" aria-label="Filter by type">${CHIPS.map(([v, l]) =>
          html`<button type="button" class="chip" aria-pressed="${String(st.cat === v)}" data-cat="${v}">${l}</button>`)}</div>
        <input class="input" type="search" placeholder="Search names and notes" aria-label="Search the catalogue" value="${st.q}" data-q>
        <span class="muted small" id="count"></span>
      </div>
      <div id="cat-grid"></div>`);
    body.querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => {
      st.cat = b.dataset.cat;
      body.querySelectorAll("[data-cat]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      renderGrid();
    }));
    const q = body.querySelector("[data-q]");
    q.addEventListener("input", debounce(() => { st.q = q.value.trim().toLowerCase(); renderGrid(); }, 150));
    renderGrid();
  }

  function renderGrid() {
    const grid = view.querySelector("#cat-grid");
    const list = st.items.filter((i) => (!st.cat || i.category === st.cat) &&
      (!st.q || `${i.name} ${i.description}`.toLowerCase().includes(st.q)));
    view.querySelector("#count").textContent = `${list.length} of ${st.items.length}`;
    render(grid, list.length ? html`<div class="grid">${list.map((i) => html`
      <article class="tile">
        <a class="tile-img" href="#/studio?item=${i.id}" aria-label="Try on ${i.name}"><img src="${i.thumb_url}" alt="" loading="lazy"></a>
        <div class="tile-body">
          <div style="min-width:0"><h3 title="${i.name}">${i.name}</h3>
            <p>${CATEGORY_LABEL[i.category]}${i.price !== null ? html` <span class="price">${price(i.price)}</span>` : ""}</p></div>
          <div class="tile-actions">
            <button type="button" class="btn ghost icon sm" data-edit="${i.id}" aria-label="Edit ${i.name}">${icon("edit")}</button>
            <button type="button" class="btn ghost icon sm danger" data-del="${i.id}" aria-label="Delete ${i.name}">${icon("trash")}</button>
          </div>
        </div>
      </article>`)}</div>` : html`<p class="hint">Nothing matches. Try another type or search.</p>`);
    grid.querySelectorAll("[data-edit]").forEach((b) => b.addEventListener("click", () =>
      editItem(st.items.find((i) => i.id === b.dataset.edit))));
    grid.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", () =>
      removeItem(st.items.find((i) => i.id === b.dataset.del))));
  }

  async function removeItem(item) {
    const { ok } = await confirmDialog({
      title: "Delete this item?",
      message: `"${item.name}" will be removed from the catalogue. Past try-ons with it stay in History.`,
      confirm: "Delete item",
    });
    if (!ok) return;
    try {
      await api.deleteItem(item.id);
      st.items = st.items.filter((i) => i.id !== item.id);
      toast("Item deleted");
      renderBody();
    } catch (e) { showError(e); }
  }

  async function editItem(item) {
    const isNew = !item;
    let zone = null;
    await openDialog({
      title: isNew ? "Add clothes" : "Edit item",
      body: html`
        ${isNew ? html`<div class="dropzone" data-zone></div>`
          : html`<div style="display:flex;gap:14px;align-items:center"><img src="${item.thumb_url}" alt="" style="width:72px;aspect-ratio:3/4;object-fit:contain;background:#fff;border-radius:4px">
             <p class="hint">To change the photo, delete this item and add it again.</p></div>`}
        <label class="field"><span>Name</span><input class="input" name="name" required maxlength="200" value="${item ? item.name : ""}" placeholder="Blue cotton Punjabi"></label>
        <div class="field-row">
          <label class="field"><span>Type</span><select class="select" name="category">${Object.entries(CATEGORY_LABEL).map(([v, l]) =>
            html`<option value="${v}" ${item && item.category === v ? "selected" : ""}>${l}</option>`)}</select></label>
          <label class="field"><span>The photo shows</span><select class="select" name="photo_type">${Object.entries(PHOTO_TYPE_LABEL).map(([v, l]) =>
            html`<option value="${v}" ${item && item.photo_type === v ? "selected" : ""}>${l}</option>`)}</select></label>
        </div>
        <p class="hint">Type: Top for shirts, hoodies and a Punjabi on its own. Full set or long for salwar kameez, a Punjabi with pajama, dresses and saris.</p>
        <div class="field-row">
          <label class="field"><span>Price in taka (optional)</span><input class="input" name="price" inputmode="decimal" value="${item && item.price !== null ? item.price : ""}" placeholder="1450"></label>
          <label class="field"><span>Shop section (optional)</span><input class="input" name="collection" maxlength="60" value="${item ? item.collection : ""}" placeholder="Panjabi"></label>
        </div>
        <label class="field"><span>Fabric and cut, for size advice (optional)</span><select class="select" name="garment_type"><option value="">Not in the list</option>${garments.map((g) =>
          html`<option value="${g.id}" ${item && item.garment_type === g.id ? "selected" : ""}>${g.name}</option>`)}</select></label>
        <label class="field"><span>Your own sizes in inches (optional)</span><input class="input" name="size_chart" value="${item ? chartText(item.size_chart) : ""}" placeholder="S 36 30, M 38 32, L 40 34"></label>
        <p class="hint">Size, then the chest and waist it's made for. Leave empty to use the standard chart for the fabric and cut.</p>
        <label class="field"><span>Notes (optional)</span><textarea class="textarea" name="description" maxlength="2000" placeholder="Fabric, sizes, collection">${item ? item.description : ""}</textarea></label>
        <p class="hint" data-err hidden style="color:var(--kantha)"></p>`,
      footer: html`<button type="button" class="btn" data-close>Cancel</button>
        <button type="button" class="btn primary" data-save>${isNew ? "Add to catalogue" : "Save changes"}</button>`,
      onMount: (dlg, close) => {
        if (isNew) zone = dropzone(dlg.querySelector("[data-zone]"));
        const err = dlg.querySelector("[data-err]");
        const fail = (msg) => { err.hidden = false; err.textContent = msg; };
        const save = dlg.querySelector("[data-save]");
        save.addEventListener("click", async () => {
          const f = Object.fromEntries(["name", "category", "photo_type", "price", "description", "collection", "garment_type", "size_chart"].map((k) =>
            [k, dlg.querySelector(`[name="${k}"]`).value.trim()]));
          if (isNew && !zone.file) return fail("Add a photo of the clothing.");
          if (!f.name) return fail("Give the item a name.");
          if (f.price && !(Number(f.price) >= 0)) return fail("The price must be a number, like 1450.");
          let chart;
          try { chart = readChart(f.size_chart); } catch (e) { return fail(e.message); }
          f.size_chart = chart ? JSON.stringify(chart) : "";
          save.disabled = true;
          try {
            if (isNew) {
              const form = new FormData();
              form.append("image", zone.file, zone.file.name || "clothing.jpg");
              for (const [k, v] of Object.entries(f)) if (v !== "") form.append(k, v);
              st.items.unshift(await api.addItem(form));
              toast("Added to catalogue");
            } else {
              const updated = await api.updateItem(item.id, {
                name: f.name, category: f.category, photo_type: f.photo_type,
                price: f.price === "" ? null : Number(f.price), description: f.description,
                collection: f.collection, garment_type: f.garment_type || null, size_chart: chart,
              });
              st.items = st.items.map((i) => (i.id === item.id ? updated : i));
              toast("Changes saved");
            }
            close(true);
            renderBody();
          } catch (e) { fail(e.message); save.disabled = false; }
        });
        dlg.querySelector('[name="name"]').focus();
      },
    });
  }

  renderBody();
}
