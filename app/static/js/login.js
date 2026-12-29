// The studio's front door: choose a password the first time, then log in.
import { html, render, icon } from "./ui.js";

const view = document.getElementById("view");
const send = async (method, path, body) => {
  const r = await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) })
    .catch(() => { throw new Error("Can't reach the app. Is start.bat still running?"); });
  const j = await r.json().catch(() => null);
  if (!r.ok) throw new Error(j && typeof j.detail === "string" ? j.detail : "Something went wrong. Please try again.");
  return j;
};

function form({ intro, fields, button, submit }) {
  render(view, html`<p style="margin-top:14px">${intro}</p><form novalidate>
    ${fields.map(([name, label, auto]) => html`<label class="field"><span>${label}</span><input class="input" type="password" name="${name}" autocomplete="${auto}" required></label>`)}
    <div class="alert" role="alert" hidden>${icon("alert")}<div data-err></div></div>
    <button class="btn primary">${button}</button></form>`);
  const f = view.querySelector("form"), box = f.querySelector(".alert"), btn = f.querySelector("button");
  f.querySelector("input").focus();
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    box.hidden = true; btn.disabled = true;
    try {
      await submit(Object.fromEntries(new FormData(f)));
      location.reload();
    } catch (err) {
      box.hidden = false; box.querySelector("[data-err]").textContent = err.message; btn.disabled = false;
    }
  });
}

try {
  const s = await send("GET", "/api/login");
  if (s.logged_in) location.reload();
  else if (s.password_set) form({ intro: "Log in to manage the shop's clothes and settings.", button: "Log in",
    fields: [["password", "Password", "current-password"]], submit: (v) => send("POST", "/api/login", v) });
  else if (s.can_create) form({ intro: "Choose a password for the studio. You'll need it each time you log in, so write it down.", button: "Save and open the studio",
    fields: [["password", "New password, at least 8 characters", "new-password"], ["again", "The same password again", "new-password"]],
    submit: (v) => {
      if (v.password !== v.again) throw new Error("The two passwords aren't the same.");
      return send("POST", "/api/login/create", { password: v.password });
    } });
  else render(view, html`<div class="box"><p><b>The studio has no password yet.</b></p>
    <p>Open this page on the computer that runs Darzi-AI to choose one, or set STUDIO_PASSWORD in its .env file and restart it.</p></div>`);
} catch (e) {
  render(view, html`<div class="box"><p>${e.message}</p></div>`);
}
