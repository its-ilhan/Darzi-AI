// App shell: navigation and switching between screens.
import { hydrateIcons, html, render } from "./ui.js";
import { api } from "./api.js";
import { refreshHealth, state } from "./store.js";
import * as studio from "./views/studio.js";
import * as catalogue from "./views/catalogue.js";
import * as history from "./views/history.js";
import * as detail from "./views/detail.js";
import * as people from "./views/people.js";
import * as settings from "./views/settings.js";

const ROUTES = { studio, catalogue, history, tryon: detail, people, settings };
const view = document.getElementById("view");
let cleanup = null;
let routeToken = 0;

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "") || "studio";
  const [path, query = ""] = raw.split("?");
  const [name, id] = path.split("/");
  return { name, id, params: Object.fromEntries(new URLSearchParams(query)) };
}

async function route() {
  const token = ++routeToken;
  if (Date.now() - (state.checkedAt || 0) > 4000) refreshHealth();   // keeps the badge and status current
  const { name, id, params } = parseHash();
  const mod = ROUTES[name] || studio;
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
  const navName = name === "tryon" ? "history" : (ROUTES[name] ? name : "studio");
  document.querySelectorAll("[data-nav]").forEach((a) => {
    if (a.dataset.nav === navName) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  render(view, html`<p class="loading"><span class="spinner"></span> Loading</p>`);
  window.scrollTo(0, 0);
  let result = null;
  try {
    result = await mod.mount(view, { id, params, isCurrent: () => token === routeToken });
  } catch (e) {
    if (token === routeToken) {
      render(view, html`<div class="alert"><svg data-icon="alert"></svg><div><b>This page couldn't load</b>${e.message || String(e)}</div></div>`);
    }
  }
  if (token !== routeToken) {           // the person already moved on to another page
    if (typeof result === "function") result();
    return;
  }
  cleanup = typeof result === "function" ? result : null;
  const h1 = view.querySelector("h1");
  document.title = h1 ? `${h1.textContent} | Darzi-AI Studio` : "Darzi-AI Studio";
}

document.getElementById("log-out").addEventListener("click", async () => {
  try { await api.logOut(); } finally { location.reload(); }
});
hydrateIcons(document);
window.addEventListener("hashchange", route);
refreshHealth();
setInterval(refreshHealth, 20000);
route();
