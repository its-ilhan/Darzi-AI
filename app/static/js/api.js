// Talks to the backend. Every function returns parsed JSON or throws ApiError with a readable message.

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function readable(detail, status) {
  if (!detail) return `The app's server answered with an error (${status}).`;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc: [..., "versions"], msg: "..."}]
    return detail.map((d) => {
      const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : "";
      return field ? `${field}: ${d.msg}` : d.msg;
    }).join(". ");
  }
  return String(detail);
}

async function request(method, path, { json, form, signal } = {}) {
  const init = { method, signal, headers: {} };
  if (json !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(json);
  } else if (form) {
    init.body = form;
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new ApiError(0, "Can't reach the app's server. Is run.py (or start.bat) still running?");
  }
  if (res.status === 401) { location.reload(); throw new ApiError(401, "You've been logged out."); }      // shows the login page
  if (res.status === 204) return null;
  let body = null;
  try { body = await res.json(); } catch { body = null; }
  if (!res.ok) throw new ApiError(res.status, readable(body && body.detail, res.status));
  return body;
}

const qs = (params = {}) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, v);
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  health: (signal) => request("GET", "/api/health", { signal }),
  settings: () => request("GET", "/api/settings"),
  insights: () => request("GET", "/api/insights"),
  loginStatus: () => request("GET", "/api/login"),
  changePassword: (body) => request("PUT", "/api/login", { json: body }),
  logOut: () => request("DELETE", "/api/login"),
  chatStatus: () => request("GET", "/api/chat/status"),
  saveSettings: (body) => request("PUT", "/api/settings", { json: body }),

  catalogue: (params) => request("GET", `/api/catalogue${qs(params)}`),
  garments: () => request("GET", "/api/garments"),
  addItem: (form) => request("POST", "/api/catalogue", { form }),
  updateItem: (id, body) => request("PATCH", `/api/catalogue/${id}`, { json: body }),
  deleteItem: (id) => request("DELETE", `/api/catalogue/${id}`),

  people: () => request("GET", "/api/people"),
  addPerson: (blob, name = "", filename = "photo.jpg") => {
    const form = new FormData();
    form.append("image", blob, filename);
    form.append("name", name);
    return request("POST", "/api/people", { form });
  },
  deletePerson: (id, deleteHistory) => request("DELETE", `/api/people/${id}${qs({ delete_history: deleteHistory ? "true" : "" })}`),

  startTryOn: (form) => request("POST", "/api/tryon", { form }),
  job: (id, signal) => request("GET", `/api/tryon/${id}`, { signal }),
  history: (params) => request("GET", `/api/tryon${qs(params)}`),
  favorite: (id, favorite) => request("PATCH", `/api/tryon/${id}`, { json: { favorite } }),
  deleteJob: (id) => request("DELETE", `/api/tryon/${id}`),
  again: (id, body = {}) => request("POST", `/api/tryon/${id}/again`, { json: body }),
};
