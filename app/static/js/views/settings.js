// Settings: which model to use, and the Kaggle link and key.
import { api } from "../api.js";
import { html, render, icon, toast, showError, duration } from "../ui.js";
import { refreshHealth, state } from "../store.js";

export async function mount(view, { isCurrent }) {
  let [s, chat, login] = await Promise.all([api.settings(), api.chatStatus(), api.loginStatus()]);
  if (!isCurrent()) return;
  let saving = false;
  const draft = { url: null, key: "", gemini: "" };   // what's typed, kept across re-renders

  function connection(m, provider) {
    if (provider === "mock") {
      return html`<div class="conn"><div class="head"><span class="dot test"></span> Test model is on</div>
        <p class="hint">Try-ons paste the clothing photo onto yours, without AI. Switch to the real model for proper results.</p></div>`;
    }
    if (provider === "gemini") {
      return html`${m.reachable ? html`<div class="conn"><div class="head"><span class="dot ok"></span> Gemini is on</div>
          <dl class="kv"><dt>Model</dt><dd>${m.model}</dd><dt>Paid pictures today</dt><dd>${s.paid_today} of ${s.paid_limit}</dd></dl>
          <p class="hint">If billing isn't on at Google yet, the first try-on will say so.</p></div>`
        : html`<div class="alert">${icon("alert")}<div><b>Gemini isn't ready</b>${s.gemini_key_set ? m.error : "Add your Gemini key under Tailor chat below. Both use the same key."}</div></div>`}`;
    }
    if (m.reachable && m.key_ok !== false) {
      const avg = state.health && state.health.avg_seconds_per_version;
      return html`<div class="conn"><div class="head"><span class="dot ok"></span> Connected to the model</div>
        <dl class="kv">
          ${m.model ? html`<dt>Model</dt><dd>${m.model}</dd>` : ""}
          ${m.gpu ? html`<dt>GPU</dt><dd>${m.gpu}</dd>` : ""}
          ${m.precision ? html`<dt>Precision</dt><dd>${m.precision}</dd>` : ""}
          ${m.upscaler ? html`<dt>Upscaler</dt><dd>${m.upscaler}</dd>` : ""}
          ${avg ? html`<dt>Time per version</dt><dd>about ${duration(avg)}</dd>` : ""}
        </dl></div>`;
    }
    const why = m.reachable ? "The link works, but the key is wrong. Copy the latest API KEY from cell 7."
      : !s.model_server_url ? "Paste the link and key from the Kaggle notebook below."
      : "Nothing answered at that link. Check the notebook is still running and the link is the newest one from cell 7.";
    return html`<div class="alert">${icon("alert")}<div><b>${m.reachable ? "Wrong key" : "Not connected"}</b>${why}</div></div>`;
  }

  function paint() {
    render(view, html`
      <div class="page-head"><div><h1 class="display">Settings</h1>
        <p class="lede">Connect the try-on model and the AI behind the tailor chat.</p></div></div>
      <div class="settings">
        <div>
          <section class="section">
            <h2>Try-on model</h2>
            <p class="hint">What makes the try-on pictures, here and in the shop.</p>
            <div class="choice" role="radiogroup" aria-label="Model">
              <label><input type="radio" name="provider" value="kaggle" ${s.provider === "kaggle" ? "checked" : ""}>
                <b>FASHN</b><small>Free, on your Kaggle notebook</small></label>
              <label><input type="radio" name="provider" value="gemini" ${s.provider === "gemini" ? "checked" : ""}>
                <b>Gemini</b><small>Paid, always available</small></label>
              <label><input type="radio" name="provider" value="mock" ${s.provider === "mock" ? "checked" : ""}>
                <b>Test model</b><small>No AI, only for trying the app</small></label>
            </div>
            <div class="stack" data-kaggle ${s.provider !== "kaggle" ? "hidden" : ""}>
              <label class="field"><span>Public URL</span>
                <input class="input" name="url" type="url" placeholder="https://something.trycloudflare.com" value="${draft.url ?? s.model_server_url}" autocomplete="off" spellcheck="false"></label>
              <label class="field"><span>API key</span>
                <input class="input" name="key" type="password" autocomplete="off" spellcheck="false" value="${draft.key}"
                  placeholder="${s.model_server_key_set ? "Saved. Paste a new key to replace it" : "Paste the API key"}"></label>
            </div>
            <p class="hint" data-gemini ${s.provider !== "gemini" ? "hidden" : ""}>Google charges a few US cents for every picture, so your Google account needs a card. The app stops at ${s.paid_limit} pictures a day. Photos are sent to Google.</p>
            <div style="display:flex;gap:10px;margin-top:18px;flex-wrap:wrap">
              <button type="button" class="btn primary" data-save ${saving ? "disabled" : ""}>
                ${saving ? html`<span class="spinner"></span> Connecting` : "Save"}</button>
              <button type="button" class="btn" data-test ${saving ? "disabled" : ""}>${icon("refresh")} Check again</button>
            </div>
            ${connection(s.model_server || {}, s.provider)}
          </section>
          <section class="section" id="tailor">
            <h2>Tailor chat</h2>
            <p class="hint">With a free Gemini key the chat understands everything a shopper writes. Without one it gives simple replies. Messages go to Google, so the free plan isn't for private details.</p>
            <label class="field"><span>Gemini API key</span>
              <input class="input" name="gemini" type="password" autocomplete="off" spellcheck="false" value="${draft.gemini}"
                placeholder="${s.gemini_key_set ? "Saved. Paste a new key to replace it" : "Paste the key from Google AI Studio"}"></label>
            <div style="display:flex;gap:10px;margin-top:18px;flex-wrap:wrap">
              <button type="button" class="btn primary" data-save-chat ${saving ? "disabled" : ""}>Save key</button>
            </div>
            ${chat.mode === "basic" ? html`<div class="conn"><div class="head"><span class="dot test"></span> Simple replies are on</div><p class="hint">Add a key to turn on the AI.</p></div>`
              : chat.ok ? html`<div class="conn"><div class="head"><span class="dot ok"></span> The AI is connected</div><dl class="kv"><dt>Model</dt><dd>${chat.model}</dd></dl></div>`
              : html`<div class="alert" style="margin-top:16px">${icon("alert")}<div><b>The AI isn't working</b>${chat.error} The chat gives simple replies until then.</div></div>`}
          </section>
        </div>
        <div>
          <section class="section">
            <h2>Each time Kaggle restarts</h2>
            <p class="hint">The link and key change with every new Kaggle session.</p>
            <ol class="how">
              <li>Open your Phase 1 notebook on Kaggle and press Run All.</li>
              <li>Wait for cell 7 to print the PUBLIC URL and API KEY.</li>
              <li>Paste both here and press Save.</li>
            </ol>
          </section>
          <section class="section" id="password">
            <h2>Studio password</h2>
            ${login.fixed ? html`<p class="hint">It's set in the .env file (STUDIO_PASSWORD). Change it there and restart the app.</p>` : html`
            <p class="hint">Changing it logs out every other device.</p>
            <form class="stack" data-password><label class="field"><span>Current password</span><input class="input" type="password" name="current" autocomplete="current-password"></label>
              <label class="field"><span>New password, at least 8 characters</span><input class="input" type="password" name="new" autocomplete="new-password"></label>
              <div><button class="btn">Change password</button></div></form>`}
          </section>
          <section class="section">
            <h2>Good to know</h2>
            <p class="hint">Photos, the catalogue and history are stored on this computer in the app's data folder. Free Kaggle sessions stop after about 9 to 12 hours.</p>
          </section>
        </div>
      </div>`);

    view.querySelectorAll('input[name="provider"]').forEach((r) => r.addEventListener("change", () => {
      view.querySelector("[data-kaggle]").hidden = r.value !== "kaggle";
      view.querySelector("[data-gemini]").hidden = r.value !== "gemini";
    }));
    const pw = view.querySelector("[data-password]");
    if (pw) pw.addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await api.changePassword(Object.fromEntries(new FormData(pw))); pw.reset(); toast("Password changed"); } catch (err) { showError(err); }
    });
    view.querySelector("[data-save]").addEventListener("click", save);
    view.querySelector("[data-save-chat]").addEventListener("click", saveChat);
    view.querySelector('[name="gemini"]').addEventListener("input", (e) => { draft.gemini = e.target.value; });
    view.querySelector("[data-test]").addEventListener("click", async () => {
      try { [s, chat] = await Promise.all([api.settings(), api.chatStatus()]); await refreshHealth(); paint(); toast("Checked"); } catch (e) { showError(e); }
    });
  }

  async function saveChat() {
    const key = view.querySelector('[name="gemini"]').value.trim();
    if (!key) { toast("Paste the Gemini key first.", "error"); return; }
    draft.gemini = key; saving = true; paint();
    try {
      s = await api.saveSettings({ gemini_api_key: key });
      draft.gemini = "";
      chat = await api.chatStatus();
      await refreshHealth();
      toast(chat.ok ? "The AI is connected" : "Saved, but the AI isn't working", chat.ok ? "ok" : "error");
    } catch (e) { showError(e); }
    saving = false; paint();
  }

  async function save() {
    const provider = view.querySelector('input[name="provider"]:checked').value;
    const body = { provider };
    if (provider === "kaggle") {
      const url = view.querySelector('[name="url"]').value.trim();
      const key = view.querySelector('[name="key"]').value.trim();
      if (!url) { toast("Paste the PUBLIC URL from Kaggle cell 7.", "error"); return; }
      if (!key && !s.model_server_key_set) { toast("Paste the API KEY from Kaggle cell 7.", "error"); return; }
      body.model_server_url = url;
      if (key) body.model_server_key = key;
      draft.url = url; draft.key = key;
    }
    saving = true; paint();
    try {
      s = await api.saveSettings(body);
      draft.url = null; draft.key = "";
      await refreshHealth();
      const m = s.model_server || {};
      if (provider === "mock") toast("Test model is on");
      else if (provider === "gemini") toast(m.reachable ? "Gemini is on" : "Saved, but Gemini isn't ready", m.reachable ? "ok" : "error");
      else if (m.reachable && m.key_ok !== false) toast("Connected to the model");
      else toast(m.reachable ? "Saved, but the key is wrong" : "Saved, but the model didn't answer", "error");
    } catch (e) { showError(e); }
    saving = false; paint();
  }

  paint();
}
