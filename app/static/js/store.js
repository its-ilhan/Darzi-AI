// Shared app state: the latest health check (model status, time per version).
import { api } from "./api.js";
import { html, render } from "./ui.js";

export const state = { health: null };

export function paintStatus(h) {
  const statusEl = document.getElementById("model-status");
  const badge = document.getElementById("busy-badge");
  if (!statusEl || !badge) return;
  const m = (h && h.model_server) || {};
  let dot = "bad", title = "Model offline", sub = "Open Settings to connect";
  if (!h) { title = "App server stopped"; sub = "Start run.py or start.bat"; }
  else if (h.provider === "mock") { dot = "test"; title = "Test model"; sub = "No AI, for trying the app"; }
  else if (h.provider === "gemini") {
    dot = m.reachable ? "ok" : "bad"; title = m.reachable ? "Gemini is on" : "Gemini isn't working";
    sub = m.reachable ? "Paid for every picture" : "Open Settings to see why";
  }
  else if (m.reachable && m.key_ok !== false) {
    dot = "ok"; title = "Model ready";
    sub = [m.gpu, m.precision].filter(Boolean).join(", ") || "Connected";
  } else if (m.reachable) { title = "Wrong model key"; sub = "Paste the latest key in Settings"; }
  render(statusEl, html`<span class="dot ${dot}"></span><span class="txt">${title}<span class="sub">${sub}</span></span>`);
  statusEl.title = `${title}. ${sub}`;
  const waiting = h ? h.jobs_waiting : 0;
  badge.hidden = !waiting;
  badge.textContent = waiting ? String(waiting) : "";
}

export async function refreshHealth() {
  state.checkedAt = Date.now();
  try {
    state.health = await api.health();
  } catch {
    state.health = null;
  }
  paintStatus(state.health);
  return state.health;
}

// Seconds per version for time estimates: measured on this laptop's recent try-ons, or a sensible default.
export function perVersionSeconds() {
  const h = state.health;
  if (h && h.avg_seconds_per_version) return h.avg_seconds_per_version;
  if (h && h.provider === "mock") return 3;
  if (h && h.provider === "gemini") return 20;
  return 85;
}
