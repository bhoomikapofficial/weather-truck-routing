const BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

export class ApiError extends Error {
  constructor({ message, code, fields, retryable }, status) {
    super(message);
    this.code = code;
    this.fields = fields || {};
    this.retryable = Boolean(retryable);
    this.status = status;
  }
}

async function request(path, { method = "GET", body, signal } = {}) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      signal,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(
      { message: "We couldn't reach the server. Check your connection and try again.", code: "network_error", retryable: true },
      0
    );
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* non-JSON error page */
  }
  if (!res.ok) {
    const e = data?.error;
    throw new ApiError(
      e || { message: `The server returned an error (${res.status}).`, code: "server_error", retryable: res.status >= 500 },
      res.status
    );
  }
  return data;
}

export const analyzeTrip = (payload, signal) => request("/trips/analyze/", { method: "POST", body: payload, signal });
export const suggestLocations = (q, signal) => request(`/locations/suggest/?q=${encodeURIComponent(q)}`, { signal });
