// The demo shop: product list, product page, a pretend bag. Darzi-AI itself lives in /static/widget/darzi.js.
const view = document.getElementById("view");
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const taka = (n) => (n === null || n === undefined ? "" : "৳" + Number(n).toLocaleString("en-IN"));
const bag = [];
let items = [], garments = {}, query = "";

const card = (i) => `<article class="card">
  <a class="pic" href="#/p/${i.id}" aria-label="${esc(i.name)}"><img src="${i.thumb_url}" alt="" loading="lazy"></a>
  <h3><a href="#/p/${i.id}">${esc(i.name)}</a></h3><p class="price">${taka(i.price)}</p>
  <button type="button" class="btn try" data-darzi-try="${i.id}">Try it on</button></article>`;

// "red shirt" finds red shirts: every word must appear somewhere in the product
export function find(q) {
  const words = q.toLowerCase().split(/[^a-z0-9\u0980-\u09ff]+/).filter(Boolean)
    .map((w) => ({ punjabi: "panjabi", saree: "sharee", sari: "sharee", tshirt: "t-shirt" }[w] || w.replace(/s$/, "")));
  return items.filter((i) => {
    const text = `${i.name} ${i.collection}`.toLowerCase().split(/[^a-z0-9-]+/);
    return words.every((w) => text.some((t) => t === w || t === w + "s" || (w.length > 3 && t.startsWith(w))));
  });
}

function sections(current) {
  const all = [...new Set(items.map((i) => i.collection).filter(Boolean))];
  document.getElementById("sections").innerHTML = [["", "All clothes"], ...all.map((c) => [c, c])].map(([c, l]) =>
    `<a href="#/${c ? "c/" + encodeURIComponent(c) : ""}" ${c === current ? 'aria-current="page"' : ""}>${esc(l)}</a>`).join("");
}

function list(collection) {
  const shown = query ? find(query) : items.filter((i) => !collection || i.collection === collection);
  const pics = ["Maroon Silk Panjabi", "Red and Gold Sharee"].map((n) => items.find((i) => i.name === n)).filter(Boolean);
  const hero = !query && !collection && pics.length === 2 ? `<section class="hero"><div class="hero-text">
      <h1>See it on you before you buy it</h1>
      <p>Open anything you like and press Try it on. Add a photo of yourself and you'll see how it looks on you.</p>
      <button type="button" class="btn try" data-darzi-try="${pics[0].id}">Try on this Panjabi</button></div>
      <div class="hero-pics">${pics.map((p) => `<a href="#/p/${p.id}" aria-label="${esc(p.name)}"><img src="${p.image_url}" alt=""></a>`).join("")}</div></section>` : "";
  view.innerHTML = `${hero}<div class="list-head"><h2>${query ? `Results for "${esc(query)}"` : esc(collection || "All clothes")}</h2>
    <span>${shown.length} ${shown.length === 1 ? "item" : "items"}</span></div>
    ${shown.length ? `<div class="grid">${shown.map(card).join("")}</div>` : `<p class="none">${items.length ? "Nothing matches that. Try a colour or a type, like navy or kurti." : "The shop is empty. Add clothes in the studio."}</p>`}`;
  document.title = collection ? `${collection} | Shutar Haat` : "Shutar Haat";
}

function product(id) {
  const i = items.find((x) => x.id === id);
  if (!i) { view.innerHTML = `<p class="none">That item isn't in the shop any more. <a href="#/">See all clothes</a></p>`; return; }
  const g = garments[i.garment_type];
  const like = items.filter((x) => x.id !== id && x.collection === i.collection).slice(0, 4);
  view.innerHTML = `<a class="crumb" href="#/c/${encodeURIComponent(i.collection)}">${esc(i.collection || "All clothes")}</a>
    <div class="product"><div class="photo"><img src="${i.image_url}" alt="${esc(i.name)}"></div>
      <div class="info"><div><h1>${esc(i.name)}</h1><p class="price">${taka(i.price)}</p></div>
        <p class="desc">${esc(i.description)}</p>
        ${i.sizes.length ? `<div><div class="size-head"><b>Size</b><button type="button" class="link" data-darzi-size="${i.id}">Find my size</button></div>
          <div class="sizes" role="group" aria-label="Size">${i.sizes.map((s) => `<button type="button" aria-pressed="false" data-size="${esc(s)}">${esc(s)}</button>`).join("")}</div></div>` : ""}
        <div class="actions"><button type="button" class="btn try" data-darzi-try="${i.id}">Try it on</button>
          <button type="button" class="btn dark" data-add>Add to bag</button></div>
        ${g ? `<dl><dt>Fabric</dt><dd>${esc(g.fabric)}</dd><dt>Stretch</dt><dd>${g.stretch_percent ? `About ${g.stretch_percent}%` : "None"}</dd></dl>` : ""}
      </div></div>
    ${like.length ? `<section class="more"><div class="list-head"><h2>More from ${esc(i.collection)}</h2></div><div class="grid">${like.map(card).join("")}</div></section>` : ""}`;
  const pick = (s) => view.querySelectorAll("[data-size]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.size === s)));
  view.querySelectorAll("[data-size]").forEach((b) => b.addEventListener("click", () => pick(b.dataset.size)));
  view.onsize = (e) => { if (e.detail.itemId === id) pick(e.detail.size); };
  view.querySelector("[data-add]").addEventListener("click", () => {
    const size = view.querySelector('[data-size][aria-pressed="true"]');
    if (i.sizes.length && !size) { view.querySelector(".size-head b").textContent = "Choose a size first"; return; }
    bag.push({ item: i, size: size ? size.dataset.size : "" });
    openBag();
  });
  document.title = `${i.name} | Shutar Haat`;
}
// Darzi tells the page which size it recommended, so the shop can select it
window.addEventListener("darzi:size", (e) => view.onsize && view.onsize(e));
// A product tapped in the chat opens its page here
window.addEventListener("darzi:product", (e) => { e.preventDefault(); location.hash = `#/p/${e.detail.itemId}`; });

function credits() {
  const seen = new Map();
  for (const i of items) if (i.credit) { const k = i.credit.link; seen.set(k, { ...i.credit, names: [...(seen.get(k)?.names || []), i.name] }); }
  view.innerHTML = `<div class="credits"><h1>Photo credits</h1>
    <p>These photos are free to reuse under the licences below. Backgrounds were removed and pictures cropped. The CC BY-SA pictures stay under the same licence.</p>
    <ul>${[...seen.values()].map((c) => `<li><b>${c.names.map(esc).join(", ")}</b><br>"${esc(c.source)}" by ${esc(c.author)}, <a href="${esc(c.link)}" target="_blank" rel="noopener">${esc(c.license)}</a></li>`).join("")}</ul></div>`;
  document.title = "Photo credits | Shutar Haat";
}

function openBag() {
  const d = document.getElementById("bag-dlg");
  document.getElementById("bag-n").textContent = bag.length;
  d.innerHTML = `<h2>Your bag</h2>${bag.length ? `<ul>${bag.map((b, n) => `<li><img src="${b.item.thumb_url}" alt=""><div>${esc(b.item.name)}<br>${b.size ? `Size ${esc(b.size)}, ` : ""}${taka(b.item.price)}</div>
      <button type="button" class="link" data-rm="${n}" aria-label="Remove ${esc(b.item.name)}">Remove</button></li>`).join("")}</ul>
      <div class="row"><span>Total</span><span>${taka(bag.reduce((t, b) => t + (b.item.price || 0), 0))}</span></div>
      <p class="note">Checkout is switched off in this demo shop.</p>` : `<p class="note">Nothing here yet.</p>`}
    <button type="button" class="btn dark" data-close>Keep shopping</button>`;
  d.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => { bag.splice(Number(b.dataset.rm), 1); openBag(); }));
  d.querySelector("[data-close]").addEventListener("click", () => d.close());
  if (!d.open) d.showModal();
}

function route() {
  const [name, arg = ""] = location.hash.replace(/^#\/?/, "").split("/");
  const c = name === "c" ? decodeURIComponent(arg) : "";
  view.onsize = null;
  if (window.Darzi) window.Darzi.item = name === "p" ? arg : null;      // so the chat knows what they're looking at
  sections(name === "p" || name === "credits" || query ? null : c);
  if (name === "p") product(arg); else if (name === "credits") credits(); else list(c);
}
window.addEventListener("hashchange", () => { query = ""; document.getElementById("q").value = ""; route(); window.scrollTo(0, 0); });
document.getElementById("q").addEventListener("input", (e) => {
  query = e.target.value.trim();
  if (/^#\/(p|c|credits)/.test(location.hash)) history.replaceState(null, "", "#/");
  route();
});
document.querySelector(".search").addEventListener("submit", (e) => e.preventDefault());
document.getElementById("bag").addEventListener("click", openBag);

try {
  const get = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(); return r.json(); });
  const [a, b] = await Promise.all([get("/api/shop/items"), get("/api/shop/garments")]);
  items = a; garments = Object.fromEntries(b.map((g) => [g.id, g]));
  route();
} catch {
  view.innerHTML = `<p class="none">The shop couldn't load. Check that start.bat is still running, then refresh the page.</p>`;
}
